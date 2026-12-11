from typing import Callable, Any
import ast
import inspect
import textwrap

# TODO: Check whether we can parse on file-level
# TODO: Check whether we can implement a common abstraction for this kind of stuff

def _dsl_is_nan(val: Any) -> Any:
    import math
    if isinstance(val, (int, float)):
        return math.isnan(val)
    from rhombus.std.conditional.fluent import when
    return when(val).is_nan()

def _dsl_if_helper(cond: Any, true_func: Callable[[], Any], false_func: Callable[[], Any]) -> Any:
    # Resolve condition class dynamically to avoid circular imports
    from rhombus.std.conditional.fluent import Condition, Causality 
    if isinstance(cond, Condition):
        # We know it returns a Causality if we call .then()
        return cond.then(true_func()).otherwise(false_func())
    elif isinstance(cond, Causality):
        raise TypeError("Causality cannot be used as a condition")
    else:
        return true_func() if cond else false_func()

def _dsl_if_block_helper(cond: Any, true_fn: Callable[..., Any], false_fn: Callable[..., Any], *args):
    from rhombus.std.conditional.fluent import Condition, Causality
    if isinstance(cond, Condition):
        t_vals, t_has_ret, t_ret = true_fn(*args)
        f_vals, f_has_ret, f_ret = false_fn(*args)
        if t_has_ret and f_has_ret:
            # Both branches return, so we merge the return values
            return t_vals, True, cond.then(t_ret).otherwise(f_ret)
        elif t_has_ret or f_has_ret:
            # One branch returns but the other doesn't.
            # Since we evaluate both branches, we cannot magically skip the rest of the function.
            raise TypeError(
                "Inside of macros, early returns inside Density-dependent if-statements are not supported unless all branches including the 'else' branch return a value. "
                "Please structure your code so that either all branches return, or no do (and return at the end of the macro instead)."
            )

        merged_vars = []
        for t, f in zip(t_vals, f_vals):
            if t is f:
                merged_vars.append(t)
            else:
                merged_vars.append(cond.then(t).otherwise(f))
        merged_vars = tuple(merged_vars)
        
        return merged_vars, False, None
    elif isinstance(cond, Causality):
        raise TypeError("Causality cannot be used as a condition")
    else:
        if cond:
            vals, has_ret, ret = true_fn(*args)
        else:
            vals, has_ret, ret = false_fn(*args)
        return vals, has_ret, ret

def _dsl_and(a, b_fn):
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        return a & b_fn()
    return a and b_fn()

def _dsl_or(a, b_fn):
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        return a | b_fn()
    return a or b_fn()

def _dsl_not(a_fn):
    a = a_fn()
    from rhombus.std.conditional.fluent import Condition
    if isinstance(a, Condition):
        return ~a
    return not a

def _dsl_with_block_helper(context_manager, body_fn, *args):
    if hasattr(context_manager, "wrap_density"):
        # DSL mode
        vals, has_ret, ret = body_fn(*args)
        wrapped_vars = tuple(context_manager.wrap_density(v) if v is not None else None for v in vals)
        wrapped_ret = context_manager.wrap_density(ret) if has_ret else None
        return wrapped_vars, has_ret, wrapped_ret
    else:
        # Standard context manager (fallback for normal Python)
        with context_manager:
            return body_fn(*args)

class ConditionalTransformer(ast.NodeTransformer):
    def __init__(self):
        self.counter = 0
        self.root_visited = False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
        if not self.root_visited:
            self.root_visited = True
            node.decorator_list = []
        self.generic_visit(node)
        return node

    def visit_IfExp(self, node: ast.IfExp) -> Any:
        self.generic_visit(node)
        
        true_lambda = ast.Lambda(
            args=ast.arguments(posonlyargs=[], args=[], vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]),
            body=node.body
        )
        false_lambda = ast.Lambda(
            args=ast.arguments(posonlyargs=[], args=[], vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]),
            body=node.orelse
        )
        
        helper_call = ast.Call(
            func=ast.Name(id='_dsl_if_helper', ctx=ast.Load()),
            args=[node.test, true_lambda, false_lambda],
            keywords=[]
        )
        
        return ast.copy_location(helper_call, node)

    def visit_BoolOp(self, node: ast.BoolOp) -> Any:
        self.generic_visit(node)
        
        if isinstance(node.op, ast.And):
            helper_name = '_dsl_and'
        elif isinstance(node.op, ast.Or):
            helper_name = '_dsl_or'
        else:
            return node
            
        def make_lambda(expr):
            return ast.Lambda(
                args=ast.arguments(posonlyargs=[], args=[], vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]),
                body=expr
            )
            
        result = make_lambda(node.values[-1])
        for val in reversed(node.values[1:-1]):
            call = ast.Call(
                func=ast.Name(id=helper_name, ctx=ast.Load()),
                args=[val, result],
                keywords=[]
            )
            result = make_lambda(call)
            
        first_call = ast.Call(
            func=ast.Name(id=helper_name, ctx=ast.Load()),
            args=[node.values[0], result],
            keywords=[]
        )
        return ast.copy_location(first_call, node)
        
    def visit_Compare(self, node: ast.Compare) -> Any:
        self.generic_visit(node)
        
        if len(node.ops) == 1 and isinstance(node.comparators[0], ast.Name) and node.comparators[0].id == 'NaN':
            op = node.ops[0]
            if isinstance(op, (ast.Eq, ast.NotEq)):
                import warnings
                warnings.warn("Comparison with 'NaN' using '==' or '!=' is unreliable. Use 'is NaN' or 'is not NaN' instead to generate a valid condition.", SyntaxWarning, stacklevel=2)
            elif isinstance(op, (ast.Is, ast.IsNot)):
                call = ast.Call(
                    func=ast.Name(id='_dsl_is_nan', ctx=ast.Load()),
                    args=[node.left],
                    keywords=[]
                )
                if isinstance(op, ast.IsNot):
                    call = ast.UnaryOp(op=ast.Invert(), operand=call)
                return ast.copy_location(call, node)

        if len(node.ops) <= 1:
            return node
            
        boolop_values = []
        left = node.left
        for op, right in zip(node.ops, node.comparators):
            comp = ast.Compare(left=left, ops=[op], comparators=[right])
            comp = ast.copy_location(comp, node)
            boolop_values.append(comp)
            left = right
            
        new_node = ast.BoolOp(op=ast.And(), values=boolop_values)
        new_node = ast.copy_location(new_node, node)
        # Process the newly created BoolOp
        return self.visit_BoolOp(new_node)
        
    def visit_UnaryOp(self, node: ast.UnaryOp) -> Any:
        self.generic_visit(node)
        
        if not isinstance(node.op, ast.Not):
            return node
            
        operand_lambda = ast.Lambda(
            args=ast.arguments(posonlyargs=[], args=[], vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]),
            body=node.operand
        )
        
        call = ast.Call(
            func=ast.Name(id='_dsl_not', ctx=ast.Load()),
            args=[operand_lambda],
            keywords=[]
        )
        return ast.copy_location(call, node)

    def visit_If(self, node: ast.If):
        self.generic_visit(node)
        
        class AssignFinder(ast.NodeVisitor):
            def __init__(self):
                self.names = set()
                self.has_return = False
            def visit_Name(self, n):
                if isinstance(n.ctx, ast.Store) and not n.id.startswith('_dsl_'):
                    self.names.add(n.id)
            def visit_NamedExpr(self, n):
                if isinstance(n.target, ast.Name) and not n.target.id.startswith('_dsl_'):
                    self.names.add(n.target.id)
                self.generic_visit(n)
            def visit_Return(self, n):
                self.has_return = True
            def visit_FunctionDef(self, n): pass
            def visit_ClassDef(self, n): pass
            
        finder = AssignFinder()
        finder.visit(node.test)
        for stmt in node.body + node.orelse:
            finder.visit(stmt)
            
        assigned_names = sorted(list(finder.names))
        
        if not assigned_names and not finder.has_return:
            return node
            
        fn_true_name = "if_branch"
        fn_false_name = "else_branch"
        
        class ReturnRewriter(ast.NodeTransformer):
            def visit_Return(self, n: ast.Return):
                ret_val = n.value if n.value else ast.Constant(value=None)
                return ast.Return(
                    value=ast.Tuple(
                        elts=[
                            ast.Tuple(elts=[ast.Name(id=name, ctx=ast.Load()) for name in assigned_names], ctx=ast.Load()),
                            ast.Constant(value=True),
                            ret_val
                        ],
                        ctx=ast.Load()
                    )
                )
            def visit_FunctionDef(self, n): return n
            def visit_ClassDef(self, n): return n
            
        def make_inner_func(name, statements):
            args = ast.arguments(
                posonlyargs=[],
                args=[ast.arg(arg=f"_{n}") for n in assigned_names],
                kwonlyargs=[],
                kw_defaults=[],
                defaults=[]
            )
            
            init_assigns = [
                ast.Assign(
                    targets=[ast.Name(id=n, ctx=ast.Store())],
                    value=ast.Name(id=f"_{n}", ctx=ast.Load())
                ) for n in assigned_names
            ]
            
            rewriter = ReturnRewriter()
            rewritten_stmts = [rewriter.visit(s) for s in statements]
            
            ret_stmt = ast.Return(
                value=ast.Tuple(
                    elts=[
                        ast.Tuple(elts=[ast.Name(id=n, ctx=ast.Load()) for n in assigned_names], ctx=ast.Load()),
                        ast.Constant(value=False),
                        ast.Constant(value=None)
                    ],
                    ctx=ast.Load()
                )
            )
            
            return ast.FunctionDef(
                name=name,
                args=args,
                body=init_assigns + rewritten_stmts + [ret_stmt],
                decorator_list=[],
                returns=None
            )
            
        true_fn = make_inner_func(fn_true_name, node.body)
        false_fn = make_inner_func(fn_false_name, node.orelse)
        
        call_args = [
            node.test,
            ast.Name(id=fn_true_name, ctx=ast.Load()),
            ast.Name(id=fn_false_name, ctx=ast.Load())
        ]
        for n in assigned_names:
            get_call = ast.Call(
                func=ast.Attribute(
                    value=ast.Call(func=ast.Name(id='locals', ctx=ast.Load()), args=[], keywords=[]),
                    attr='get',
                    ctx=ast.Load()
                ),
                args=[ast.Constant(value=n)],
                keywords=[]
            )
            call_args.append(get_call)
            
        helper_call = ast.Call(
            func=ast.Name(id='_dsl_if_block_helper', ctx=ast.Load()),
            args=call_args,
            keywords=[]
        )
        
        assign_helper = ast.Assign(
            targets=[ast.Tuple(elts=[
                ast.Name(id='_dsl_vars', ctx=ast.Store()),
                ast.Name(id='_dsl_has_ret', ctx=ast.Store()),
                ast.Name(id='_dsl_ret', ctx=ast.Store())
            ], ctx=ast.Store())],
            value=helper_call
        )
        
        nodes_to_return = [true_fn, false_fn, assign_helper]
        
        if assigned_names:
            assign_vars = ast.Assign(
                targets=[ast.Tuple(elts=[ast.Name(id=n, ctx=ast.Store()) for n in assigned_names], ctx=ast.Store())],
                value=ast.Name(id='_dsl_vars', ctx=ast.Load())
            )
            nodes_to_return.append(assign_vars)
            
        if_ret = ast.If(
            test=ast.Name(id='_dsl_has_ret', ctx=ast.Load()),
            body=[ast.Return(value=ast.Name(id='_dsl_ret', ctx=ast.Load()))],
            orelse=[]
        )
        nodes_to_return.append(if_ret)
        
        return nodes_to_return

    def visit_With(self, node: ast.With):
        self.generic_visit(node)
        
        if len(node.items) != 1:
            return node
        with_item = node.items[0]
        if with_item.optional_vars is not None:
            # Simple 'as' binding is not fully supported for DSL mode wrapper out-of-the-box
            return node
            
        class AssignFinder(ast.NodeVisitor):
            def __init__(self):
                self.names = set()
                self.has_return = False
            def visit_Name(self, n):
                if isinstance(n.ctx, ast.Store) and not n.id.startswith('_dsl_'):
                    self.names.add(n.id)
            def visit_Return(self, n):
                self.has_return = True
            def visit_FunctionDef(self, n): pass
            def visit_ClassDef(self, n): pass
            
        finder = AssignFinder()
        for stmt in node.body:
            finder.visit(stmt)
            
        assigned_names = sorted(list(finder.names))
        if not assigned_names and not finder.has_return:
            return node
            
        fn_name = "with_block"
        
        class ReturnRewriter(ast.NodeTransformer):
            def visit_Return(self, n: ast.Return):
                ret_val = n.value if n.value else ast.Constant(value=None)
                return ast.Return(
                    value=ast.Tuple(
                        elts=[
                            ast.Tuple(elts=[ast.Name(id=name, ctx=ast.Load()) for name in assigned_names], ctx=ast.Load()),
                            ast.Constant(value=True),
                            ret_val
                        ],
                        ctx=ast.Load()
                    )
                )
            def visit_FunctionDef(self, n): return n
            def visit_ClassDef(self, n): return n
            
        def make_inner_func(name, statements):
            args = ast.arguments(
                posonlyargs=[],
                args=[ast.arg(arg=f"_{n}") for n in assigned_names],
                kwonlyargs=[],
                kw_defaults=[],
                defaults=[]
            )
            init_assigns = [
                ast.Assign(
                    targets=[ast.Name(id=n, ctx=ast.Store())],
                    value=ast.Name(id=f"_{n}", ctx=ast.Load())
                ) for n in assigned_names
            ]
            rewriter = ReturnRewriter()
            rewritten_stmts = [rewriter.visit(s) for s in statements]
            ret_stmt = ast.Return(
                value=ast.Tuple(
                    elts=[
                        ast.Tuple(elts=[ast.Name(id=n, ctx=ast.Load()) for n in assigned_names], ctx=ast.Load()),
                        ast.Constant(value=False),
                        ast.Constant(value=None)
                    ],
                    ctx=ast.Load()
                )
            )
            return ast.FunctionDef(
                name=name,
                args=args,
                body=init_assigns + rewritten_stmts + [ret_stmt],
                decorator_list=[],
                returns=None
            )
            
        body_fn = make_inner_func(fn_name, node.body)
        
        call_args = [
            with_item.context_expr,
            ast.Name(id=fn_name, ctx=ast.Load())
        ]
        for n in assigned_names:
            get_call = ast.Call(
                func=ast.Attribute(
                    value=ast.Call(func=ast.Name(id='locals', ctx=ast.Load()), args=[], keywords=[]),
                    attr='get',
                    ctx=ast.Load()
                ),
                args=[ast.Constant(value=n)],
                keywords=[]
            )
            call_args.append(get_call)
            
        helper_call = ast.Call(
            func=ast.Name(id='_dsl_with_block_helper', ctx=ast.Load()),
            args=call_args,
            keywords=[]
        )
        
        assign_helper = ast.Assign(
            targets=[ast.Tuple(elts=[
                ast.Name(id='_dsl_vars', ctx=ast.Store()),
                ast.Name(id='_dsl_has_ret', ctx=ast.Store()),
                ast.Name(id='_dsl_ret', ctx=ast.Store())
            ], ctx=ast.Store())],
            value=helper_call
        )
        
        nodes_to_return = [body_fn, assign_helper]
        
        if assigned_names:
            assign_vars = ast.Assign(
                targets=[ast.Tuple(elts=[ast.Name(id=n, ctx=ast.Store()) for n in assigned_names], ctx=ast.Store())],
                value=ast.Name(id='_dsl_vars', ctx=ast.Load())
            )
            nodes_to_return.append(assign_vars)
            
        if_ret = ast.If(
            test=ast.Name(id='_dsl_has_ret', ctx=ast.Load()),
            body=[ast.Return(value=ast.Name(id='_dsl_ret', ctx=ast.Load()))],
            orelse=[]
        )
        nodes_to_return.append(if_ret)
        
        return nodes_to_return

def transform_ast(func: Callable) -> Callable:
    try:
        lines, start_lineno = inspect.getsourcelines(func)
        source = "".join(lines)
    except (TypeError, OSError):
        return func
        
    source = textwrap.dedent(source)
    
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return func

    if not tree.body or not isinstance(tree.body[0], ast.FunctionDef):
        return func

    transformer = ConditionalTransformer()
    new_tree = transformer.visit(tree)
    ast.increment_lineno(new_tree, n=start_lineno - 1)
    ast.fix_missing_locations(new_tree)

    func_globals = func.__globals__.copy()
    func_globals['_dsl_is_nan'] = _dsl_is_nan
    func_globals['_dsl_if_helper'] = _dsl_if_helper
    func_globals['_dsl_if_block_helper'] = _dsl_if_block_helper
    func_globals['_dsl_with_block_helper'] = _dsl_with_block_helper
    func_globals['_dsl_and'] = _dsl_and
    func_globals['_dsl_or'] = _dsl_or
    func_globals['_dsl_not'] = _dsl_not

    code = compile(new_tree, filename=func.__code__.co_filename, mode='exec')
    local_ns = {}
    exec(code, func_globals, local_ns)
    
    if func.__name__ in local_ns:
        return local_ns[func.__name__]
    return func
