"""Macro and implementation decorators for `Material` rules."""

# TODO: Looks like we need a common architecture for macros across types. Maybe we can pass an Any~ type somewhere and it finds the type in that TypeAlias which can resolves Any~s

__all__ = ["macro", "implementation"]

from typing import (
    Annotated,
    Any,
    Callable,
    Union,
    get_args,
    get_origin,
    get_type_hints,
    overload,
)
import functools
import inspect
import sys
import types

from rhombus.core.deferred import (
    Deferred,
    LazyDispatcher,
    has_implementation_registrations,
    register_implementation,
)
from rhombus.core.environment import DatapackVersion, VersionString, VersionTuple
from rhombus.core.utils import Annotation, Decorator
from rhombus.material.builtin.material import AnyMaterial, Material


def _create_argument_processor[**P, R](
    func: Callable[P, R],
) -> tuple[
    Callable[..., tuple[tuple[Any, ...], dict[str, Any]]],
    Callable[P, R],
    inspect.Signature,
]:
    """Sets up argument resolution for `AnyMaterial` arguments to `Material` objects."""
    sig = inspect.signature(func)
    module = sys.modules.get(func.__module__)
    globalns = module.__dict__ if module is not None else None

    try:
        hints = get_type_hints(
            func,
            globalns=globalns,
            include_extras=True,
        )
    except Exception:
        hints = getattr(func, "__annotations__", {})

    def hints_AnyMaterial(hint: Annotation) -> bool:
        if hint is AnyMaterial:
            return True

        origin = get_origin(hint)
        if origin is Annotated:
            return hints_AnyMaterial(get_args(hint)[0])
        if origin is Union or isinstance(hint, types.UnionType):
            return any(hints_AnyMaterial(arg) for arg in get_args(hint))
        return False

    def resolve_value(val: Any, hint: Annotation) -> Any:
        if val is None or val is Ellipsis:
            return val

        if (
            hints_AnyMaterial(hint)
            or hint is Material
            or str(hint) == "Material"
            or str(hint) == "~Material"
        ):
            if isinstance(val, Material):
                return val
            return Material(val)

        origin = get_origin(hint)
        args = get_args(hint)

        if origin is Union or isinstance(hint, types.UnionType):
            first_exception: Exception | None = None
            for arg in args:
                try:
                    return resolve_value(val, arg)
                except Exception as exc:
                    if first_exception is None:
                        first_exception = exc
            if first_exception is not None:
                raise first_exception
            return val

        try:
            if origin is list and args:
                return [resolve_value(v, args[0]) for v in val]
            if origin is set and args:
                return {resolve_value(v, args[0]) for v in val}
            if origin is tuple and args:
                if len(args) == 2 and args[1] is Ellipsis:
                    return tuple(resolve_value(v, args[0]) for v in val)
                return tuple(resolve_value(v, a) for v, a in zip(val, args))
            if origin is dict and args:
                k_hint, v_hint = args
                return {
                    resolve_value(k, k_hint): resolve_value(v, v_hint)
                    for k, v in val.items()
                }
        except TypeError:
            return val

        return val

    def _resolve_bound(bound: inspect.BoundArguments) -> None:
        for name, value in bound.arguments.items():
            hint = hints.get(name)
            if hint is not None:
                param = sig.parameters[name]
                if param.kind == inspect.Parameter.VAR_POSITIONAL:
                    bound.arguments[name] = tuple(resolve_value(v, hint) for v in value)
                elif param.kind == inspect.Parameter.VAR_KEYWORD:
                    bound.arguments[name] = {
                        k: resolve_value(v, hint) for k, v in value.items()
                    }
                else:
                    bound.arguments[name] = resolve_value(value, hint)

    def process_args(*args: Any, **kwargs: Any) -> tuple[tuple[Any, ...], dict[str, Any]]:
        bound = sig.bind(*args, **kwargs)
        _resolve_bound(bound)
        return bound.args, bound.kwargs

    @functools.wraps(func)
    def resolved_func(*args: Any, **kwargs: Any) -> Any:
        bound = sig.bind(*args, **kwargs)
        bound.apply_defaults()
        _resolve_bound(bound)
        return func(*bound.args, **bound.kwargs)

    resolved_func.__signature__ = sig
    return process_args, resolved_func, sig


def _create_argument_resolver[**P, R](func: Callable[P, R]) -> Callable[P, R]:
    """Wraps a function to automatically resolve `AnyMaterial` arguments to `Material` objects."""
    return _create_argument_processor(func)[1]


def _coerce_node(res: Material | AnyMaterial):
    if not isinstance(res, Material):
        try:
            res = Material(res)
        except Exception as e:
            raise TypeError(
                f"Macro returned {type(res)}, which could not be converted to a Material object."
            ) from e
    return res.AST


@overload
def macro[**P](
    func: Callable[P, Any],
    *,
    repr: Callable[[Deferred], str] | None = None,
) -> Callable[P, Material]: ...
@overload
def macro[**P](
    *,
    repr: Callable[[Deferred], str] | None = None,
) -> Callable[[Callable[P, Any]], Callable[P, Material]]: ...
def macro(
    func: Callable | None = None,
    *,
    repr: Callable[[Deferred], str] | None = None,
) -> Callable:
    """Macro decorator for `Material` functions.

    - Coerces parameters annotated with `AnyMaterial` to `Material`.
    - Supports version-dependent `@implementation` inner functions via `LazyDispatcher`.
    - Rewrites symbolic control flow unless the defining module was already rewritten.
    """

    def decorator(f: Callable) -> Callable:
        mod = sys.modules.get(getattr(f, "__module__", ""))
        if mod is not None and mod.__dict__.get("__rhombus_rewritten__"):
            f_transformed = f
        else:
            from rhombus.core.syntax import transform_ast

            f_transformed = transform_ast(f)
        process_args, f_resolved, sig = _create_argument_processor(f_transformed)

        @functools.wraps(f)
        def base_wrapper(*args: Any, **kwargs: Any) -> Any:
            res = f_resolved(*args, **kwargs)
            if has_implementation_registrations():
                return res
            return _coerce_node(res)

        base_wrapper.__signature__ = sig

        core_dispatcher = LazyDispatcher(base_wrapper, repr_func=repr)

        @functools.wraps(f)
        def wrapper(*args: Any, **kwargs: Any) -> Material:
            resolved_args, resolved_kwargs = process_args(*args, **kwargs)
            ast_node = core_dispatcher(*resolved_args, **resolved_kwargs)
            return Material(ast_node)

        wrapper.__signature__ = sig
        return wrapper

    if func is not None:
        return decorator(func)
    return decorator


@overload
def implementation[**P, R](
    func: Callable[P, R],
    *,
    since: DatapackVersion | VersionString | VersionTuple = None,
    until: DatapackVersion | VersionString | VersionTuple = None,
) -> Callable[P, R]: ...
@overload
def implementation[**P, R](
    *,
    since: DatapackVersion | VersionString | VersionTuple = None,
    until: DatapackVersion | VersionString | VersionTuple = None,
) -> Decorator[P, R]: ...
def implementation(
    func: Callable | None = None,
    *,
    since: DatapackVersion | VersionString | VersionTuple = None,
    until: DatapackVersion | VersionString | VersionTuple = None,
):
    """Decorator for inner functions inside a `Material` macro to register versioned implementations."""

    def decorator(f: Callable):
        f_resolved = _create_argument_resolver(f)

        @functools.wraps(f)
        def wrapper(*args: Any, **kwargs: Any):
            return _coerce_node(f_resolved(*args, **kwargs))

        wrapper.__signature__ = inspect.signature(f_resolved)
        register_implementation(wrapper, since=since, until=until)
        return wrapper

    if func is not None:
        return decorator(func)
    return decorator
