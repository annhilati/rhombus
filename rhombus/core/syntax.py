from typing import Callable, Any
from collections.abc import Callable, Mapping
import ast
import importlib.abc
import importlib.machinery
import importlib.util
import inspect
import os
import sys
import textwrap
import types
import warnings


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
        elif not self.strip_root_decorator:
            # In module mode, leave @macro-decorated functions untouched so @macro transforms them once
            for dec in node.decorator_list:
                dec_name = dec.id if isinstance(dec, ast.Name) else (dec.attr if isinstance(dec, ast.Attribute) else None)
                if dec_name == "macro":
                    return node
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
            
        if finder.has_return:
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
            
        if finder.has_return:
            if_ret = ast.If(
                test=ast.Name(id='_dsl_has_ret', ctx=ast.Load()),
                body=[ast.Return(value=ast.Name(id='_dsl_ret', ctx=ast.Load()))],
                orelse=[]
            )
            nodes_to_return.append(if_ret)
        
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

    transformer = ConditionalTransformer()
    new_tree = transformer.visit(tree)
    ast.increment_lineno(new_tree, n=start_lineno - 1)
    ast.fix_missing_locations(new_tree)

    func_globals = func.__globals__.copy()
    if helpers:
        func_globals.update(helpers)

    code = compile(new_tree, filename=func.__code__.co_filename, mode='exec')
    local_ns = {}
    exec(code, func_globals, local_ns)
    
    if func.__name__ in local_ns:
        return local_ns[func.__name__]
    return func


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
        return any(_is_candidate(n) for n in ast.walk(tree))

    stack: list[ast.AST] = list(tree.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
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
                with open(spec.origin, "r", encoding="utf-8") as f:
                    source = f.read()
            except OSError:
                return None

            code = compile_module_source(source, spec.origin)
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
    if any(m in sys.modules for m in ("pytest", "unittest")):
        return

    main_mod = sys.modules.get("__main__")
    if main_mod is None or main_mod.__dict__.get("__rhombus_rewritten__"):
        return

    filename = getattr(main_mod, "__file__", None)
    if not _is_user_python_file(filename):
        return

    # Only re-exec if __main__ itself is currently executing this import at top level
    is_main_frame = any(
        frame_info.frame.f_globals is main_mod.__dict__
        for frame_info in inspect.stack()
    )
    if not is_main_frame:
        return

    try:
        with open(filename, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source, filename=filename)
    except (OSError, SyntaxError):
        return

    if not _imports_rhombus(tree) or not _has_syntax_candidates(tree, top_level_only=True):
        return

    transformer = ConditionalTransformer(strip_root_decorator=False)
    new_tree = transformer.visit(tree)
    ast.fix_missing_locations(new_tree)
    code = compile(new_tree, filename=filename, mode="exec")

    new_globals: dict[str, Any] = {
        "__name__": "__main__",
        "__file__": filename,
        "__package__": main_mod.__dict__.get("__package__"),
        "__spec__": main_mod.__dict__.get("__spec__"),
        "__builtins__": main_mod.__dict__.get("__builtins__", __builtins__),
        "__rhombus_rewritten__": True,
        **get_syntax_helpers(),
    }
    exec(code, new_globals)
    sys.exit(0)
