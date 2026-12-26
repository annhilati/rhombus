# Enabling special behaviour for if/elif/else and with statements as Python wouldn't
# allow it on its own is maintained by Annhilati with the help of a Google Gemini language model. 
# We plan to proofread the code and add comprehensive explanations to it in the future.
# Shame on us as long as that hasn't happened yet


from typing import Callable, Any
from collections.abc import Callable, Mapping
import ast
import functools
import importlib.abc
import importlib.machinery
import importlib.util
import inspect
import marshal
import os
import sys
import textwrap
import types
import warnings


# TODO: There are many hardcoded and not standardized symbol names here
# TODO: Also allow early returns, like using return inside of if and without an else, but yet with anothr return outside


class ConditionalTransformer(ast.NodeTransformer):
    def __init__(self, *, strip_root_decorator: bool = True):
        self.counter = 0
        self.root_visited = False
        self.strip_root_decorator = strip_root_decorator

    def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
        if not self.root_visited:
            self.root_visited = True
            if self.strip_root_decorator:
                node.decorator_list = []
        self.generic_visit(node)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        # A synchronous helper cannot execute await, async for or async with.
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

        if len(node.ops) == 1:
            return self._comparison(node, node.left, node.ops[0], node.comparators[0])

        # A thunk would move an assignment or yield into the wrong scope.
        if any(isinstance(n, (ast.NamedExpr, ast.Yield, ast.YieldFrom)) for n in ast.walk(node)):
            return node

        # Delay each right operand until the previous comparison succeeds.
        # Keep the operand and the comparison separate so the middle value can
        # be reused without introducing temporary names into the user's scope.
        steps = []
        for op, right in zip(node.ops, node.comparators):
            comparison = self._comparison(
                node, ast.Name(id="left", ctx=ast.Load()), op, ast.Name(id="right", ctx=ast.Load()),
                nan=isinstance(right, ast.Name) and right.id == "NaN",
            )
            operand = ast.Lambda(args=ast.arguments(), body=right)
            compare = ast.Lambda(
                args=ast.arguments(args=[ast.arg(arg="left"), ast.arg(arg="right")]),
                body=comparison,
            )
            steps.append(ast.Tuple(elts=[operand, compare], ctx=ast.Load()))

        call = ast.Call(func=ast.Name(id="_dsl_chain", ctx=ast.Load()), args=[node.left, *steps])
        return ast.copy_location(call, node)

    @staticmethod
    def _comparison(node, left, op, right, *, nan=False):
        if nan or (isinstance(right, ast.Name) and right.id == "NaN"):
            if isinstance(op, (ast.Eq, ast.NotEq)):
                warnings.warn("Comparison with 'NaN' using '==' or '!=' is unreliable. Use 'is NaN' or 'is not NaN' instead to generate a valid condition.", SyntaxWarning, stacklevel=2)
            elif isinstance(op, (ast.Is, ast.IsNot)):
                call = ast.Call(
                    func=ast.Name(id='_dsl_is_nan', ctx=ast.Load()),
                    args=[left],
                    keywords=[]
                )
                if isinstance(op, ast.IsNot):
                    call = ast.Call(func=ast.Name(id="_dsl_not", ctx=ast.Load()), args=[call])
                return ast.copy_location(call, node)

        return ast.copy_location(ast.Compare(left=left, ops=[op], comparators=[right]), node)
        
    def visit_UnaryOp(self, node: ast.UnaryOp) -> Any:
        self.generic_visit(node)
        
        if not isinstance(node.op, ast.Not):
            return node
            
        call = ast.Call(
            func=ast.Name(id='_dsl_not', ctx=ast.Load()),
            args=[node.operand],
            keywords=[]
        )
        return ast.copy_location(call, node)

    def visit_If(self, node: ast.If):
        self.generic_visit(node)
        
        class AssignFinder(ast.NodeVisitor):
            def __init__(self):
                self.names = set()
                self.has_return = False
                self.has_break = False
                self.has_continue = False
                self.has_mutation = False
                self._loop_depth = 0
            def visit_Name(self, n):
                if isinstance(n.ctx, ast.Store) and not n.id.startswith('_dsl_'):
                    self.names.add(n.id)
            def visit_NamedExpr(self, n):
                if isinstance(n.target, ast.Name) and not n.target.id.startswith('_dsl_'):
                    self.names.add(n.target.id)
                self.generic_visit(n)
            def visit_Attribute(self, n):
                if isinstance(n.ctx, (ast.Store, ast.Del)):
                    self.has_mutation = True
                self.generic_visit(n)
            def visit_Subscript(self, n):
                if isinstance(n.ctx, (ast.Store, ast.Del)):
                    self.has_mutation = True
                self.generic_visit(n)
            def visit_Return(self, n):
                self.has_return = True
            def visit_Break(self, n):
                if self._loop_depth == 0:
                    self.has_break = True
            def visit_Continue(self, n):
                if self._loop_depth == 0:
                    self.has_continue = True
            def visit_For(self, n):
                self._loop_depth += 1
                self.generic_visit(n)
                self._loop_depth -= 1
            def visit_AsyncFor(self, n):
                self._loop_depth += 1
                self.generic_visit(n)
                self._loop_depth -= 1
            def visit_While(self, n):
                self._loop_depth += 1
                self.generic_visit(n)
                self._loop_depth -= 1
            def visit_Nonlocal(self, n):
                raise SyntaxError("'nonlocal' inside transformed 'if' blocks is not supported; declare it before the block instead.")
            def visit_Global(self, n):
                raise SyntaxError("'global' inside transformed 'if' blocks is not supported; declare it before the block instead.")
            def visit_FunctionDef(self, n):
                if not n.name.startswith('_dsl_'):
                    self.names.add(n.name)
            def visit_AsyncFunctionDef(self, n):
                if not n.name.startswith('_dsl_'):
                    self.names.add(n.name)
            def visit_ClassDef(self, n):
                if not n.name.startswith('_dsl_'):
                    self.names.add(n.name)
            def visit_Import(self, n):
                for alias in n.names:
                    self.names.add(alias.asname or alias.name.split(".")[0])
            def visit_ImportFrom(self, n):
                for alias in n.names:
                    if alias.name != "*":
                        self.names.add(alias.asname or alias.name)
            
        finder = AssignFinder()
        finder.visit(node.test)
        for stmt in node.body + node.orelse:
            finder.visit(stmt)
            
        assigned_names = sorted(list(finder.names))
        
        if not assigned_names and not finder.has_return and not finder.has_break and not finder.has_continue and not finder.has_mutation:
            return node
            
        idx = self.counter
        self.counter += 1
        fn_true_name = f"_dsl_if_branch_{idx}"
        fn_false_name = f"_dsl_else_branch_{idx}"
        
        class ControlFlowRewriter(ast.NodeTransformer):
            def __init__(self):
                self._loop_depth = 0

            def _make_flow_return(self, flow: str | None, value: ast.expr | None = None):
                return ast.Return(
                    value=ast.Tuple(
                        elts=[
                            ast.Tuple(elts=[ast.Name(id=name, ctx=ast.Load()) for name in assigned_names], ctx=ast.Load()),
                            ast.Constant(value=flow),
                            value if value is not None else ast.Constant(value=None)
                        ],
                        ctx=ast.Load()
                    )
                )

            def visit_Return(self, n: ast.Return):
                return self._make_flow_return("return", n.value)

            def visit_Break(self, n: ast.Break):
                return self._make_flow_return("break") if self._loop_depth == 0 else n

            def visit_Continue(self, n: ast.Continue):
                return self._make_flow_return("continue") if self._loop_depth == 0 else n

            def visit_For(self, n: ast.For):
                self._loop_depth += 1
                res = self.generic_visit(n)
                self._loop_depth -= 1
                return res

            def visit_AsyncFor(self, n: ast.AsyncFor):
                self._loop_depth += 1
                res = self.generic_visit(n)
                self._loop_depth -= 1
                return res

            def visit_While(self, n: ast.While):
                self._loop_depth += 1
                res = self.generic_visit(n)
                self._loop_depth -= 1
                return res

            def visit_FunctionDef(self, n): return n
            def visit_AsyncFunctionDef(self, n): return n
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
            
            rewriter = ControlFlowRewriter()
            rewritten_stmts = [rewriter.visit(s) for s in statements]
            
            ret_stmt = ast.Return(
                value=ast.Tuple(
                    elts=[
                        ast.Tuple(elts=[ast.Name(id=n, ctx=ast.Load()) for n in assigned_names], ctx=ast.Load()),
                        ast.Constant(value=None),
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
            
        keywords = [ast.keyword(arg="_dsl_has_mutation", value=ast.Constant(value=True))] if finder.has_mutation else []
        helper_call = ast.Call(
            func=ast.Name(id='_dsl_if_block_helper', ctx=ast.Load()),
            args=call_args,
            keywords=keywords
        )
        
        assign_helper = ast.Assign(
            targets=[ast.Tuple(elts=[
                ast.Name(id='_dsl_vars', ctx=ast.Store()),
                ast.Name(id='_dsl_flow', ctx=ast.Store()),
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

        del_branch_vars = ast.Delete(
            targets=[
                ast.Name(id=fn_true_name, ctx=ast.Del()),
                ast.Name(id=fn_false_name, ctx=ast.Del()),
                ast.Name(id='_dsl_vars', ctx=ast.Del()),
            ]
        )
        nodes_to_return.append(del_branch_vars)

        if finder.has_return:
            nodes_to_return.append(ast.If(
                test=ast.Compare(left=ast.Name(id='_dsl_flow', ctx=ast.Load()), ops=[ast.Eq()], comparators=[ast.Constant(value="return")]),
                body=[ast.Return(value=ast.Name(id='_dsl_ret', ctx=ast.Load()))],
                orelse=[]
            ))
        if finder.has_break:
            nodes_to_return.append(ast.If(
                test=ast.Compare(left=ast.Name(id='_dsl_flow', ctx=ast.Load()), ops=[ast.Eq()], comparators=[ast.Constant(value="break")]),
                body=[ast.Break()],
                orelse=[]
            ))
        if finder.has_continue:
            nodes_to_return.append(ast.If(
                test=ast.Compare(left=ast.Name(id='_dsl_flow', ctx=ast.Load()), ops=[ast.Eq()], comparators=[ast.Constant(value="continue")]),
                body=[ast.Continue()],
                orelse=[]
            ))

        del_ret_vars = ast.Delete(
            targets=[
                ast.Name(id='_dsl_flow', ctx=ast.Del()),
                ast.Name(id='_dsl_ret', ctx=ast.Del()),
            ]
        )
        nodes_to_return.append(del_ret_vars)
        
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
            def visit_FunctionDef(self, n):
                if not n.name.startswith('_dsl_'):
                    self.names.add(n.name)
            def visit_AsyncFunctionDef(self, n):
                if not n.name.startswith('_dsl_'):
                    self.names.add(n.name)
            def visit_ClassDef(self, n):
                if not n.name.startswith('_dsl_'):
                    self.names.add(n.name)
            def visit_Import(self, n):
                for alias in n.names:
                    self.names.add(alias.asname or alias.name.split(".")[0])
            def visit_ImportFrom(self, n):
                for alias in n.names:
                    if alias.name != "*":
                        self.names.add(alias.asname or alias.name)
            
        finder = AssignFinder()
        for stmt in node.body:
            finder.visit(stmt)
            
        assigned_names = sorted(list(finder.names))
        if not assigned_names and not finder.has_return:
            return node
            
        idx = self.counter
        self.counter += 1
        fn_name = f"_dsl_with_block_{idx}"
        
        class ReturnRewriter(ast.NodeTransformer):
            def visit_Return(self, n: ast.Return):
                ret_val = n.value if n.value else ast.Constant(value=None)
                return ast.Return(
                    value=ast.Tuple(
                        elts=[
                            ast.Tuple(elts=[ast.Name(id=name, ctx=ast.Load()) for name in assigned_names], ctx=ast.Load()),
                            ast.Constant(value="return"),
                            ret_val
                        ],
                        ctx=ast.Load()
                    )
                )
            def visit_FunctionDef(self, n): return n
            def visit_AsyncFunctionDef(self, n): return n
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
                        ast.Constant(value=None),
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

        del_block_vars = ast.Delete(
            targets=[
                ast.Name(id=fn_name, ctx=ast.Del()),
                ast.Name(id='_dsl_vars', ctx=ast.Del()),
            ]
        )
        nodes_to_return.append(del_block_vars)

        if finder.has_return:
            if_ret = ast.If(
                test=ast.Name(id='_dsl_has_ret', ctx=ast.Load()),
                body=[ast.Return(value=ast.Name(id='_dsl_ret', ctx=ast.Load()))],
                orelse=[]
            )
            nodes_to_return.append(if_ret)

        del_ret_vars = ast.Delete(
            targets=[
                ast.Name(id='_dsl_has_ret', ctx=ast.Del()),
                ast.Name(id='_dsl_ret', ctx=ast.Del()),
            ]
        )
        nodes_to_return.append(del_ret_vars)
        
        return nodes_to_return


def transform_ast(func: Callable, *, helpers: Mapping[str, Any] | None = None) -> Callable:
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

    # Compile inside a synthetic scope so references to enclosing variables
    # remain free variables. Helpers can then be bound without writing into
    # the user's module. Keep the original cells, including empty cells for
    # names that are assigned later in the enclosing function.
    cells = dict(zip(func.__code__.co_freevars, func.__closure__ or ()))
    for name, value in (helpers or {}).items():
        cells.setdefault(name, types.CellType(value))

    body = ConditionalTransformer().visit(tree.body[0])
    body.name = "_dsl_body"  # Avoid capturing recursive calls as a new local.
    body.type_params = []  # The original type parameters are already bound.
    scope = ast.FunctionDef(
        name="_dsl_scope",
        args=ast.arguments(args=[ast.arg(arg=name) for name in cells]),
        body=[body],
    )
    tree.body = [ast.copy_location(scope, body)]
    ast.increment_lineno(tree, n=start_lineno - 1)
    ast.fix_missing_locations(tree)

    # Extract the code without executing the definition a second time.
    # Re-evaluating defaults can run arbitrary side effects.
    def nested(code, name):
        return next(c for c in code.co_consts if isinstance(c, types.CodeType) and c.co_name == name)

    module = compile(tree, filename=func.__code__.co_filename, mode="exec")
    code = nested(nested(module, scope.name), body.name)
    code = code.replace(co_name=func.__code__.co_name, co_qualname=func.__code__.co_qualname)
    rewritten = types.FunctionType(
        code, func.__globals__, func.__name__, func.__defaults__,
        tuple(cells[name] for name in code.co_freevars),
    )
    rewritten.__kwdefaults__ = func.__kwdefaults__
    return functools.update_wrapper(rewritten, func)


_syntax_helpers: dict[str, Any] = {}
_hook_installed: bool = False
_RHOMBUS_ROOT = os.path.normcase(os.path.abspath(os.path.dirname(os.path.dirname(__file__))))
_STDLIB_ROOT = os.path.normcase(os.path.abspath(os.path.dirname(os.__file__)))


def register_syntax_helpers(helpers: Mapping[str, Any]) -> None:
    _syntax_helpers.update(helpers)


def get_syntax_helpers() -> dict[str, Any]:
    return dict(_syntax_helpers)


def _is_user_python_file(filename: str | None) -> bool:
    if not filename or not filename.endswith(".py"):
        return False
    norm = os.path.normcase(os.path.abspath(filename))
    if norm.startswith(_RHOMBUS_ROOT + os.sep) or norm.startswith(_STDLIB_ROOT + os.sep):
        return False
    if f"{os.sep}site-packages{os.sep}" in norm or f"{os.sep}dist-packages{os.sep}" in norm:
        return False
    return os.path.isfile(filename)


def _imports_rhombus(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == "rhombus" or alias.name.startswith("rhombus.") for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            if node.module and (node.module == "rhombus" or node.module.startswith("rhombus.")):
                return True
    return False


def _is_main_guard(node: ast.AST) -> bool:
    if not isinstance(node, ast.If):
        return False
    test = node.test
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
        left, right = test.left, test.comparators[0]
        return (
            isinstance(left, ast.Name)
            and left.id == "__name__"
            and isinstance(right, ast.Constant)
            and right.value == "__main__"
        )
    return False


def _has_syntax_candidates(tree: ast.Module, *, top_level_only: bool = False) -> bool:
    def _is_candidate(n: ast.AST) -> bool:
        if isinstance(n, (ast.If, ast.IfExp, ast.BoolOp, ast.With)):
            return True
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return True
        if isinstance(n, ast.Compare):
            if len(n.ops) > 1:
                return True
            if len(n.ops) == 1 and isinstance(n.comparators[0], ast.Name) and n.comparators[0].id == "NaN":
                return True
        return False

    if not top_level_only:
        for node in ast.walk(tree):
            if _is_main_guard(node):
                continue
            if _is_candidate(node):
                return True
        return False

    stack: list[ast.AST] = list(tree.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if _is_main_guard(node):
            continue
        if _is_candidate(node):
            return True
        stack.extend(ast.iter_child_nodes(node))
    return False


def compile_module_source(source: str, filename: str) -> types.CodeType | None:
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError:
        return None

    if not _imports_rhombus(tree) or not _has_syntax_candidates(tree, top_level_only=False):
        return None

    transformer = ConditionalTransformer(strip_root_decorator=False)
    new_tree = transformer.visit(tree)
    ast.fix_missing_locations(new_tree)
    return compile(new_tree, filename=filename, mode="exec")


_SYNTAX_CACHE_VERSION = 2


def _get_cache_path(filename: str) -> str:
    pyc_path = importlib.util.cache_from_source(filename)
    if pyc_path.endswith(".pyc"):
        return pyc_path[:-4] + ".rhombus.pyc"
    return pyc_path + ".rhombus.pyc"


def _load_cached_module_code(filename: str, st: os.stat_result) -> tuple[bool, types.CodeType | None]:
    cache_path = _get_cache_path(filename)
    try:
        with open(cache_path, "rb") as f:
            payload = marshal.loads(f.read())
        ver, py_ver, mtime_ns, size, code = payload
        if (
            ver == _SYNTAX_CACHE_VERSION
            and py_ver == sys.version_info[:2]
            and mtime_ns == st.st_mtime_ns
            and size == st.st_size
            and (code is None or isinstance(code, types.CodeType))
        ):
            return True, code
    except (OSError, ValueError, EOFError, TypeError):
        pass
    return False, None


def _save_cached_module_code(filename: str, st: os.stat_result, code: types.CodeType | None) -> None:
    if sys.dont_write_bytecode:
        return
    cache_path = _get_cache_path(filename)
    tmp_path = f"{cache_path}.tmp.{os.getpid()}"
    try:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        payload = marshal.dumps((
            _SYNTAX_CACHE_VERSION,
            sys.version_info[:2],
            st.st_mtime_ns,
            st.st_size,
            code,
        ))
        with open(tmp_path, "wb") as f:
            f.write(payload)
        os.replace(tmp_path, cache_path)
    except OSError:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass


class _RhombusSyntaxLoader(importlib.abc.Loader):
    def __init__(self, wrapped_loader: importlib.abc.Loader, code: types.CodeType):
        self.wrapped_loader = wrapped_loader
        self.code = code

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> types.ModuleType | None:
        if hasattr(self.wrapped_loader, "create_module"):
            return self.wrapped_loader.create_module(spec)
        return None

    def exec_module(self, module: types.ModuleType) -> None:
        module.__dict__.update(get_syntax_helpers())
        module.__dict__["__rhombus_rewritten__"] = True
        exec(self.code, module.__dict__)


class _RhombusSyntaxFinder(importlib.abc.MetaPathFinder):
    def __init__(self):
        self._in_progress: set[str] = set()

    def find_spec(self, fullname: str, path: Any, target: types.ModuleType | None = None):
        if fullname in self._in_progress:
            return None
        if fullname == "rhombus" or fullname.startswith("rhombus."):
            return None

        self._in_progress.add(fullname)
        try:
            spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
            if spec is None or spec.loader is None or not _is_user_python_file(spec.origin):
                return None

            try:
                st = os.stat(spec.origin)
            except OSError:
                return None

            # 1. Fast path: load pre-transformed bytecode (or negative cache) from __pycache__
            cache_hit, code = _load_cached_module_code(spec.origin, st)
            if not cache_hit:
                # 2. Cache miss: parse, transform if needed, and persist in cache
                try:
                    with open(spec.origin, "r", encoding="utf-8") as f:
                        source = f.read()
                except OSError:
                    return None

                code = compile_module_source(source, spec.origin)
                _save_cached_module_code(spec.origin, st, code)

            if code is None:
                return None

            spec.loader = _RhombusSyntaxLoader(spec.loader, code)
            return spec
        finally:
            self._in_progress.discard(fullname)


def install_syntax_hook() -> None:
    global _hook_installed
    if _hook_installed:
        return
    if not any(isinstance(f, _RhombusSyntaxFinder) for f in sys.meta_path):
        sys.meta_path.insert(0, _RhombusSyntaxFinder())
    _hook_installed = True


def rewrite_main_if_needed() -> None:
    # 1. Skip test runners, already-rewritten modules, and non-file entrypoints
    if any(m in sys.modules for m in ("pytest", "unittest")):
        return

    main_mod = sys.modules.get("__main__")
    if main_mod is None or main_mod.__dict__.get("__rhombus_rewritten__"):
        return

    filename = getattr(main_mod, "__file__", None)
    if not _is_user_python_file(filename):
        return

    # 2. Find the top-level <module> frame of __main__ to locate the exact import line
    main_frame = None
    for frame_info in inspect.stack():
        if (
            frame_info.frame.f_globals is main_mod.__dict__
            and frame_info.frame.f_code.co_name == "<module>"
        ):
            main_frame = frame_info
            break

    if main_frame is None:
        return

    import_lineno = main_frame.lineno

    # 3. Parse __main__ source and locate the top-level import statement
    try:
        with open(filename, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source, filename=filename)
    except (OSError, SyntaxError):
        return

    import_idx = None
    for idx, stmt in enumerate(tree.body):
        end_lineno = stmt.end_lineno or stmt.lineno
        if stmt.lineno <= import_lineno <= end_lineno:
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                import_idx = idx
            break

    if import_idx is None:
        # Import was nested (e.g. inside try/if); avoid re-execing to prevent catching SystemExit or duplicating side effects
        if _has_syntax_candidates(tree, top_level_only=True):
            warnings.warn(
                "File-level conditional syntax in '__main__' requires 'import rhombus' at top-level.",
                SyntaxWarning,
                stacklevel=2,
            )
        return

    # 4. Slice the AST from the import statement onwards so code above it never runs twice
    sliced_tree = ast.Module(body=tree.body[import_idx:], type_ignores=tree.type_ignores)
    if not _has_syntax_candidates(sliced_tree, top_level_only=True):
        return

    transformer = ConditionalTransformer(strip_root_decorator=False)
    new_tree = transformer.visit(sliced_tree)
    ast.fix_missing_locations(new_tree)
    code = compile(new_tree, filename=filename, mode="exec")

    # 5. Execute the remaining statements directly in __main__'s namespace and exit cleanly
    main_mod.__dict__["__rhombus_rewritten__"] = True
    main_mod.__dict__.update(get_syntax_helpers())
    exec(code, main_mod.__dict__)
    sys.exit(0)


def warn_if_unrewritten_beet_plugin() -> None:
    if "beet" not in sys.modules or any(m in sys.modules for m in ("pytest", "unittest")):
        return

    # Check if the module importing rhombus was loaded by Beet before the syntax hook was installed
    for frame_info in inspect.stack():
        f_globals = frame_info.frame.f_globals
        mod_name = f_globals.get("__name__", "")
        if mod_name == "__main__" or mod_name == "rhombus" or mod_name.startswith("rhombus."):
            continue
        if f_globals.get("__rhombus_rewritten__"):
            continue

        filename = f_globals.get("__file__")
        if not _is_user_python_file(filename):
            continue

        try:
            with open(filename, "r", encoding="utf-8") as f:
                source = f.read()
            tree = ast.parse(source, filename=filename)
        except (OSError, SyntaxError):
            continue

        if _has_syntax_candidates(tree, top_level_only=False):
            warnings.warn(
                f"Module '{mod_name}' was loaded by Beet before 'rhombus' was initialized, so file-level conditional syntax is disabled in this file. "
                "Add 'require: [rhombus]' to your beet.yaml to enable it.",
                SyntaxWarning,
                stacklevel=2,
            )
        break
