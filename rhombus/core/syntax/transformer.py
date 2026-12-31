"""AST transformer for symbolic conditionals, boolean operators, and `with` blocks."""

__all__ = ["ConditionalTransformer", "transform_ast"]

from typing import Any, Callable
import ast
import inspect
import textwrap
import warnings

from rhombus.core.syntax.runtime import DEFAULT_RUNTIME, RUNTIME_SYMBOL, SymbolicRuntime

_INTERNAL_PREFIX = "_sym_"


def _rt_attr(name: str) -> ast.Attribute:
    return ast.Attribute(
        value=ast.Name(id=RUNTIME_SYMBOL, ctx=ast.Load()),
        attr=name,
        ctx=ast.Load(),
    )


def _zero_arg_lambda(body: ast.expr) -> ast.Lambda:
    return ast.Lambda(
        args=ast.arguments(
            posonlyargs=[], args=[], vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]
        ),
        body=body,
    )


class _BlockAnalyzer(ast.NodeVisitor):
    """Collects assigned names and control-flow flags within an AST subtree."""

    def __init__(self) -> None:
        self.names: set[str] = set()
        self.has_return = False
        self.has_break = False
        self.has_continue = False
        self.has_mutation = False
        self._loop_depth = 0

    def visit_Name(self, n: ast.Name) -> None:
        if isinstance(n.ctx, ast.Store) and not n.id.startswith(_INTERNAL_PREFIX):
            self.names.add(n.id)

    def visit_NamedExpr(self, n: ast.NamedExpr) -> None:
        if isinstance(n.target, ast.Name) and not n.target.id.startswith(_INTERNAL_PREFIX):
            self.names.add(n.target.id)
        self.generic_visit(n)

    def visit_Attribute(self, n: ast.Attribute) -> None:
        if isinstance(n.ctx, (ast.Store, ast.Del)):
            self.has_mutation = True
        self.generic_visit(n)

    def visit_Subscript(self, n: ast.Subscript) -> None:
        if isinstance(n.ctx, (ast.Store, ast.Del)):
            self.has_mutation = True
        self.generic_visit(n)

    def visit_AugAssign(self, n: ast.AugAssign) -> None:
        if isinstance(n.target, (ast.Attribute, ast.Subscript)):
            self.has_mutation = True
        self.generic_visit(n)

    def visit_Return(self, n: ast.Return) -> None:
        self.has_return = True

    def visit_Break(self, n: ast.Break) -> None:
        if self._loop_depth == 0:
            self.has_break = True

    def visit_Continue(self, n: ast.Continue) -> None:
        if self._loop_depth == 0:
            self.has_continue = True

    def visit_For(self, n: ast.For) -> None:
        self._loop_depth += 1
        self.generic_visit(n)
        self._loop_depth -= 1

    def visit_AsyncFor(self, n: ast.AsyncFor) -> None:
        self._loop_depth += 1
        self.generic_visit(n)
        self._loop_depth -= 1

    def visit_While(self, n: ast.While) -> None:
        self._loop_depth += 1
        self.generic_visit(n)
        self._loop_depth -= 1

    def visit_FunctionDef(self, n: ast.FunctionDef) -> None:
        if not n.name.startswith(_INTERNAL_PREFIX):
            self.names.add(n.name)

    def visit_AsyncFunctionDef(self, n: ast.AsyncFunctionDef) -> None:
        if not n.name.startswith(_INTERNAL_PREFIX):
            self.names.add(n.name)

    def visit_ClassDef(self, n: ast.ClassDef) -> None:
        if not n.name.startswith(_INTERNAL_PREFIX):
            self.names.add(n.name)

    def visit_Import(self, n: ast.Import) -> None:
        for alias in n.names:
            self.names.add(alias.asname or alias.name.split(".")[0])

    def visit_ImportFrom(self, n: ast.ImportFrom) -> None:
        for alias in n.names:
            if alias.name != "*":
                self.names.add(alias.asname or alias.name)


class _ControlFlowRewriter(ast.NodeTransformer):
    """Rewrites `return`, `break`, and `continue` inside lifted block functions into `(vars, flow, ret)` tuples."""

    def __init__(self, assigned_names: list[str]) -> None:
        self.assigned_names = assigned_names
        self._loop_depth = 0

    def _make_flow_return(self, flow: str | None, value: ast.expr | None = None) -> ast.Return:
        return ast.Return(
            value=ast.Tuple(
                elts=[
                    ast.Tuple(
                        elts=[ast.Name(id=name, ctx=ast.Load()) for name in self.assigned_names],
                        ctx=ast.Load(),
                    ),
                    ast.Constant(value=flow),
                    value if value is not None else ast.Constant(value=None),
                ],
                ctx=ast.Load(),
            )
        )

    def visit_Return(self, n: ast.Return) -> ast.Return:
        return self._make_flow_return("return", n.value)

    def visit_Break(self, n: ast.Break) -> ast.AST:
        return self._make_flow_return("break") if self._loop_depth == 0 else n

    def visit_Continue(self, n: ast.Continue) -> ast.AST:
        return self._make_flow_return("continue") if self._loop_depth == 0 else n

    def visit_For(self, n: ast.For) -> ast.AST:
        self._loop_depth += 1
        res = self.generic_visit(n)
        self._loop_depth -= 1
        return res

    def visit_AsyncFor(self, n: ast.AsyncFor) -> ast.AST:
        self._loop_depth += 1
        res = self.generic_visit(n)
        self._loop_depth -= 1
        return res

    def visit_While(self, n: ast.While) -> ast.AST:
        self._loop_depth += 1
        res = self.generic_visit(n)
        self._loop_depth -= 1
        return res

    def visit_FunctionDef(self, n: ast.FunctionDef) -> ast.FunctionDef:
        return n

    def visit_AsyncFunctionDef(self, n: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        return n

    def visit_ClassDef(self, n: ast.ClassDef) -> ast.ClassDef:
        return n


class ConditionalTransformer(ast.NodeTransformer):
    def __init__(self, *, strip_root_decorator: bool = True) -> None:
        self.counter = 0
        self.root_visited = False
        self.strip_root_decorator = strip_root_decorator

    def _next_id(self) -> int:
        idx = self.counter
        self.counter += 1
        return idx

    def _rewrite_stmt_list(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for idx, stmt in enumerate(stmts):
            if isinstance(stmt, ast.If) and idx + 1 < len(stmts):
                probe = _BlockAnalyzer()
                probe.visit(stmt.test)
                for s in stmt.body + stmt.orelse:
                    probe.visit(s)
                if probe.has_return:
                    rest = stmts[idx + 1 :]
                    out.extend(self._transform_if(stmt, cont_stmts=rest))
                    break

            visited = self.visit(stmt)
            if isinstance(visited, list):
                out.extend(visited)
            elif visited is not None:
                out.append(visited)
        return out

    def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
        if not self.root_visited:
            self.root_visited = True
            if self.strip_root_decorator:
                node.decorator_list = []
        node.body = self._rewrite_stmt_list(node.body)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> Any:
        if not self.root_visited:
            self.root_visited = True
            if self.strip_root_decorator:
                node.decorator_list = []
        node.body = self._rewrite_stmt_list(node.body)
        return node

    def visit_IfExp(self, node: ast.IfExp) -> Any:
        self.generic_visit(node)
        helper_call = ast.Call(
            func=_rt_attr("if_expr"),
            args=[node.test, _zero_arg_lambda(node.body), _zero_arg_lambda(node.orelse)],
            keywords=[],
        )
        return ast.copy_location(helper_call, node)

    def visit_BoolOp(self, node: ast.BoolOp) -> Any:
        self.generic_visit(node)
        if isinstance(node.op, ast.And):
            helper_name = "bool_and"
        elif isinstance(node.op, ast.Or):
            helper_name = "bool_or"
        else:
            return node

        result = _zero_arg_lambda(node.values[-1])
        for val in reversed(node.values[1:-1]):
            call = ast.Call(func=_rt_attr(helper_name), args=[val, result], keywords=[])
            result = _zero_arg_lambda(call)

        first_call = ast.Call(func=_rt_attr(helper_name), args=[node.values[0], result], keywords=[])
        return ast.copy_location(first_call, node)

    def visit_Compare(self, node: ast.Compare) -> Any:
        self.generic_visit(node)
        if len(node.ops) == 1 and isinstance(node.comparators[0], ast.Name) and node.comparators[0].id == "NaN":
            op = node.ops[0]
            if isinstance(op, (ast.Eq, ast.NotEq)):
                warnings.warn(
                    "Comparison with 'NaN' using '==' or '!=' is unreliable. Use 'is NaN' or 'is not NaN' instead to generate a valid condition.",
                    SyntaxWarning,
                    stacklevel=2,
                )
            elif isinstance(op, (ast.Is, ast.IsNot)):
                call: ast.expr = ast.Call(func=_rt_attr("is_nan"), args=[node.left], keywords=[])
                if isinstance(op, ast.IsNot):
                    call = ast.UnaryOp(op=ast.Invert(), operand=call)
                return ast.copy_location(call, node)

        if len(node.ops) <= 1:
            return node

        boolop_values = []
        left = node.left
        for op, right in zip(node.ops, node.comparators):
            comp = ast.Compare(left=left, ops=[op], comparators=[right])
            boolop_values.append(ast.copy_location(comp, node))
            left = right

        new_node = ast.copy_location(ast.BoolOp(op=ast.And(), values=boolop_values), node)
        return self.visit_BoolOp(new_node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> Any:
        self.generic_visit(node)
        if not isinstance(node.op, ast.Not):
            return node
        call = ast.Call(func=_rt_attr("bool_not"), args=[_zero_arg_lambda(node.operand)], keywords=[])
        return ast.copy_location(call, node)

    def _transform_if(self, node: ast.If, cont_stmts: list[ast.stmt] | None = None) -> list[ast.stmt] | ast.If:
        node.test = self.visit(node.test)
        node.body = self._rewrite_stmt_list(node.body)
        node.orelse = self._rewrite_stmt_list(node.orelse)
        rewritten_cont = self._rewrite_stmt_list(cont_stmts) if cont_stmts else None

        finder = _BlockAnalyzer()
        finder.visit(node.test)
        for stmt in node.body + node.orelse:
            finder.visit(stmt)
        if rewritten_cont:
            for stmt in rewritten_cont:
                finder.visit(stmt)

        assigned_names = sorted(finder.names)
        if (
            isinstance(node.test, ast.Compare)
            and len(node.test.ops) == 1
            and isinstance(node.test.ops[0], ast.Eq)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "__name__"
            and isinstance(node.test.comparators[0], ast.Constant)
            and node.test.comparators[0].value == "__main__"
        ):
            return node

        idx = self._next_id()
        fn_true_name = f"{_INTERNAL_PREFIX}if_branch_{idx}"
        fn_false_name = f"{_INTERNAL_PREFIX}else_branch_{idx}"
        fn_cont_name = f"{_INTERNAL_PREFIX}cont_{idx}"
        vars_name = f"{_INTERNAL_PREFIX}vars_{idx}"
        flow_name = f"{_INTERNAL_PREFIX}flow_{idx}"
        ret_name = f"{_INTERNAL_PREFIX}ret_{idx}"

        def make_inner_func(name: str, statements: list[ast.stmt]) -> ast.FunctionDef:
            args = ast.arguments(
                posonlyargs=[],
                args=[ast.arg(arg=f"_{n}") for n in assigned_names],
                kwonlyargs=[],
                kw_defaults=[],
                defaults=[],
            )
            init_assigns = [
                ast.Assign(
                    targets=[ast.Name(id=n, ctx=ast.Store())],
                    value=ast.Name(id=f"_{n}", ctx=ast.Load()),
                )
                for n in assigned_names
            ]
            rewriter = _ControlFlowRewriter(assigned_names)
            rewritten_stmts = [rewriter.visit(s) for s in statements]
            ret_stmt = ast.Return(
                value=ast.Tuple(
                    elts=[
                        ast.Tuple(
                            elts=[ast.Name(id=n, ctx=ast.Load()) for n in assigned_names],
                            ctx=ast.Load(),
                        ),
                        ast.Constant(value=None),
                        ast.Constant(value=None),
                    ],
                    ctx=ast.Load(),
                )
            )
            return ast.FunctionDef(
                name=name,
                args=args,
                body=init_assigns + rewritten_stmts + [ret_stmt],
                decorator_list=[],
                returns=None,
            )

        true_fn = make_inner_func(fn_true_name, node.body)
        false_fn = make_inner_func(fn_false_name, node.orelse)
        nodes_to_return: list[ast.stmt] = [true_fn, false_fn]

        keywords: list[ast.keyword] = []
        if finder.has_mutation:
            keywords.append(ast.keyword(arg="has_mutation", value=ast.Constant(value=True)))
        if rewritten_cont is not None:
            cont_fn = make_inner_func(fn_cont_name, rewritten_cont)
            nodes_to_return.append(cont_fn)
            keywords.append(ast.keyword(arg="cont_fn", value=ast.Name(id=fn_cont_name, ctx=ast.Load())))

        call_args: list[ast.expr] = [
            node.test,
            ast.Name(id=fn_true_name, ctx=ast.Load()),
            ast.Name(id=fn_false_name, ctx=ast.Load()),
        ]
        for n in assigned_names:
            call_args.append(
                ast.Call(
                    func=ast.Attribute(
                        value=ast.Call(func=ast.Name(id="locals", ctx=ast.Load()), args=[], keywords=[]),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant(value=n)],
                    keywords=[],
                )
            )

        helper_call = ast.Call(func=_rt_attr("if_block"), args=call_args, keywords=keywords)
        assign_helper = ast.Assign(
            targets=[
                ast.Tuple(
                    elts=[
                        ast.Name(id=vars_name, ctx=ast.Store()),
                        ast.Name(id=flow_name, ctx=ast.Store()),
                        ast.Name(id=ret_name, ctx=ast.Store()),
                    ],
                    ctx=ast.Store(),
                )
            ],
            value=helper_call,
        )
        nodes_to_return.append(assign_helper)

        if assigned_names:
            nodes_to_return.append(
                ast.Assign(
                    targets=[
                        ast.Tuple(
                            elts=[ast.Name(id=n, ctx=ast.Store()) for n in assigned_names],
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Name(id=vars_name, ctx=ast.Load()),
                )
            )

        del_targets = [
            ast.Name(id=fn_true_name, ctx=ast.Del()),
            ast.Name(id=fn_false_name, ctx=ast.Del()),
            ast.Name(id=vars_name, ctx=ast.Del()),
        ]
        if rewritten_cont is not None:
            del_targets.append(ast.Name(id=fn_cont_name, ctx=ast.Del()))
        nodes_to_return.append(ast.Delete(targets=del_targets))

        if finder.has_return:
            nodes_to_return.append(
                ast.If(
                    test=ast.Compare(
                        left=ast.Name(id=flow_name, ctx=ast.Load()),
                        ops=[ast.Eq()],
                        comparators=[ast.Constant(value="return")],
                    ),
                    body=[ast.Return(value=ast.Name(id=ret_name, ctx=ast.Load()))],
                    orelse=[],
                )
            )
        if finder.has_break:
            nodes_to_return.append(
                ast.If(
                    test=ast.Compare(
                        left=ast.Name(id=flow_name, ctx=ast.Load()),
                        ops=[ast.Eq()],
                        comparators=[ast.Constant(value="break")],
                    ),
                    body=[ast.Break()],
                    orelse=[],
                )
            )
        if finder.has_continue:
            nodes_to_return.append(
                ast.If(
                    test=ast.Compare(
                        left=ast.Name(id=flow_name, ctx=ast.Load()),
                        ops=[ast.Eq()],
                        comparators=[ast.Constant(value="continue")],
                    ),
                    body=[ast.Continue()],
                    orelse=[],
                )
            )

        nodes_to_return.append(
            ast.Delete(
                targets=[
                    ast.Name(id=flow_name, ctx=ast.Del()),
                    ast.Name(id=ret_name, ctx=ast.Del()),
                ]
            )
        )
        return nodes_to_return

    def visit_If(self, node: ast.If) -> Any:
        return self._transform_if(node, cont_stmts=None)

    def visit_With(self, node: ast.With) -> Any:
        node.body = self._rewrite_stmt_list(node.body)
        for item in node.items:
            item.context_expr = self.visit(item.context_expr)

        if len(node.items) != 1:
            return node

        with_item = node.items[0]
        if with_item.optional_vars is not None:
            return node

        finder = _BlockAnalyzer()
        for stmt in node.body:
            finder.visit(stmt)

        assigned_names = sorted(finder.names)
        if not assigned_names and not finder.has_return:
            return node

        idx = self._next_id()
        fn_name = f"{_INTERNAL_PREFIX}with_block_{idx}"
        vars_name = f"{_INTERNAL_PREFIX}vars_{idx}"
        has_ret_name = f"{_INTERNAL_PREFIX}has_ret_{idx}"
        ret_name = f"{_INTERNAL_PREFIX}ret_{idx}"

        class _WithReturnRewriter(ast.NodeTransformer):
            def visit_Return(self, n: ast.Return) -> ast.Return:
                ret_val = n.value if n.value else ast.Constant(value=None)
                return ast.Return(
                    value=ast.Tuple(
                        elts=[
                            ast.Tuple(
                                elts=[ast.Name(id=name, ctx=ast.Load()) for name in assigned_names],
                                ctx=ast.Load(),
                            ),
                            ast.Constant(value=True),
                            ret_val,
                        ],
                        ctx=ast.Load(),
                    )
                )

            def visit_FunctionDef(self, n: ast.FunctionDef) -> ast.FunctionDef:
                return n

            def visit_AsyncFunctionDef(self, n: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
                return n

            def visit_ClassDef(self, n: ast.ClassDef) -> ast.ClassDef:
                return n

        args = ast.arguments(
            posonlyargs=[],
            args=[ast.arg(arg=f"_{n}") for n in assigned_names],
            kwonlyargs=[],
            kw_defaults=[],
            defaults=[],
        )
        init_assigns = [
            ast.Assign(
                targets=[ast.Name(id=n, ctx=ast.Store())],
                value=ast.Name(id=f"_{n}", ctx=ast.Load()),
            )
            for n in assigned_names
        ]
        rewriter = _WithReturnRewriter()
        rewritten_stmts = [rewriter.visit(s) for s in node.body]
        ret_stmt = ast.Return(
            value=ast.Tuple(
                elts=[
                    ast.Tuple(
                        elts=[ast.Name(id=n, ctx=ast.Load()) for n in assigned_names],
                        ctx=ast.Load(),
                    ),
                    ast.Constant(value=False),
                    ast.Constant(value=None),
                ],
                ctx=ast.Load(),
            )
        )
        body_fn = ast.FunctionDef(
            name=fn_name,
            args=args,
            body=init_assigns + rewritten_stmts + [ret_stmt],
            decorator_list=[],
            returns=None,
        )

        call_args: list[ast.expr] = [
            with_item.context_expr,
            ast.Name(id=fn_name, ctx=ast.Load()),
        ]
        for n in assigned_names:
            call_args.append(
                ast.Call(
                    func=ast.Attribute(
                        value=ast.Call(func=ast.Name(id="locals", ctx=ast.Load()), args=[], keywords=[]),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant(value=n)],
                    keywords=[],
                )
            )

        helper_call = ast.Call(func=_rt_attr("with_block"), args=call_args, keywords=[])
        assign_helper = ast.Assign(
            targets=[
                ast.Tuple(
                    elts=[
                        ast.Name(id=vars_name, ctx=ast.Store()),
                        ast.Name(id=has_ret_name, ctx=ast.Store()),
                        ast.Name(id=ret_name, ctx=ast.Store()),
                    ],
                    ctx=ast.Store(),
                )
            ],
            value=helper_call,
        )

        nodes_to_return: list[ast.stmt] = [body_fn, assign_helper]

        if assigned_names:
            nodes_to_return.append(
                ast.Assign(
                    targets=[
                        ast.Tuple(
                            elts=[ast.Name(id=n, ctx=ast.Store()) for n in assigned_names],
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Name(id=vars_name, ctx=ast.Load()),
                )
            )

        nodes_to_return.append(
            ast.Delete(
                targets=[
                    ast.Name(id=fn_name, ctx=ast.Del()),
                    ast.Name(id=vars_name, ctx=ast.Del()),
                ]
            )
        )

        if finder.has_return:
            nodes_to_return.append(
                ast.If(
                    test=ast.Name(id=has_ret_name, ctx=ast.Load()),
                    body=[ast.Return(value=ast.Name(id=ret_name, ctx=ast.Load()))],
                    orelse=[],
                )
            )

        nodes_to_return.append(
            ast.Delete(
                targets=[
                    ast.Name(id=has_ret_name, ctx=ast.Del()),
                    ast.Name(id=ret_name, ctx=ast.Del()),
                ]
            )
        )
        return nodes_to_return


def transform_ast(func: Callable, *, runtime: SymbolicRuntime = DEFAULT_RUNTIME) -> Callable:
    """Rewrites symbolic control-flow syntax inside a Python function."""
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

    if not tree.body or not isinstance(tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef)):
        return func

    transformer = ConditionalTransformer()
    new_tree = transformer.visit(tree)
    ast.increment_lineno(new_tree, n=start_lineno - 1)
    ast.fix_missing_locations(new_tree)

    func_globals = func.__globals__.copy()
    func_globals[RUNTIME_SYMBOL] = runtime

    code = compile(new_tree, filename=func.__code__.co_filename, mode="exec")
    local_ns: dict[str, Any] = {}
    exec(code, func_globals, local_ns)

    if func.__name__ in local_ns:
        return local_ns[func.__name__]
    return func
