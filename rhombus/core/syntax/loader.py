"""Import hook, bytecode cache, and `__main__` rewriting for file-level symbolic syntax."""

__all__ = [
    "compile_module_source",
    "install_syntax_hook",
    "rewrite_main_if_needed",
    "warn_if_unrewritten_beet_plugin",
]

from typing import Any
import ast
import importlib.abc
import importlib.machinery
import importlib.util
import inspect
import marshal
import os
import sys
import types
import warnings

from rhombus.core.syntax.runtime import DEFAULT_RUNTIME, RUNTIME_SYMBOL
from rhombus.core.syntax.transformer import ConditionalTransformer

_hook_installed: bool = False
_RHOMBUS_ROOT = os.path.normcase(os.path.abspath(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))) # TODO: Decouple from Rhombus module?
_STDLIB_ROOT = os.path.normcase(os.path.abspath(os.path.dirname(os.__file__)))
_SYNTAX_CACHE_VERSION = 2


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
        module.__dict__[RUNTIME_SYMBOL] = DEFAULT_RUNTIME
        module.__dict__["__rhombus_rewritten__"] = True
        exec(self.code, module.__dict__)


class _RhombusSyntaxFinder(importlib.abc.MetaPathFinder):
    def __init__(self) -> None:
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

            cache_hit, code = _load_cached_module_code(spec.origin, st)
            if not cache_hit:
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
    if any(m in sys.modules for m in ("pytest", "unittest")):
        return

    main_mod = sys.modules.get("__main__")
    if main_mod is None or main_mod.__dict__.get("__rhombus_rewritten__"):
        return

    filename = getattr(main_mod, "__file__", None)
    if not _is_user_python_file(filename):
        return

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
        if _has_syntax_candidates(tree, top_level_only=True):
            warnings.warn(
                "File-level conditional syntax in '__main__' requires 'import rhombus' at top-level.",
                SyntaxWarning,
                stacklevel=2,
            )
        return

    sliced_tree = ast.Module(body=tree.body[import_idx:], type_ignores=tree.type_ignores)
    if not _has_syntax_candidates(sliced_tree, top_level_only=True):
        return

    transformer = ConditionalTransformer(strip_root_decorator=False)
    new_tree = transformer.visit(sliced_tree)
    ast.fix_missing_locations(new_tree)
    code = compile(new_tree, filename=filename, mode="exec")

    main_mod.__dict__["__rhombus_rewritten__"] = True
    main_mod.__dict__[RUNTIME_SYMBOL] = DEFAULT_RUNTIME
    exec(code, main_mod.__dict__)
    sys.exit(0)


def warn_if_unrewritten_beet_plugin() -> None:
    if "beet" not in sys.modules or any(m in sys.modules for m in ("pytest", "unittest")):
        return

    stack = inspect.stack()
    if not any(
        (name := fi.frame.f_globals.get("__name__", "")) == "beet" or name.startswith("beet.")
        for fi in stack
    ):
        return

    for frame_info in stack:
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
