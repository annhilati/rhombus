__all__ = [
    "Deferred",
    "LazyDispatcher",
    "register_implementation",
    "has_implementation_registrations",
]

from typing import Any, Optional, Self, Callable, Hashable, get_type_hints, get_args
from contextvars import ContextVar
from types import EllipsisType
from weakref import ref
import inspect
import functools
import copy

from rhombus.core.environment import (
    DatapackVersion,
    RhombusEnvironment,
    VersionString,
    VersionTuple,
    get_module_extension_namespace,
    parse_version_specifier,
)
from rhombus.core.models import DatapackNode
from rhombus.core.utils import make_hashable


class Deferred[T]:
    """The **`Deferred`** type is a wrapper for producing values in a lazy manner.
    """
    _value: T | EllipsisType = ... # we use this for some cases where the result is effectively known to ensure proper comparability
    
    def __init__(
        self,
        dispatcher: "LazyDispatcher" | Callable[..., T],
        args: tuple[Any, ...] = (),
        kwargs: dict[str, Any] | None = None,
        repr: Callable[[Self], str] | None = None,
    ):
        self.dispatcher = dispatcher
        self.args = args
        self.kwargs = {} if kwargs is None else kwargs
        self.repr_func = repr

        self._cached: tuple[Hashable, T] | None = None

    @classmethod
    def fabricate[T](
        cls,
        fabric: Callable[[], T],
        repr: Optional[Callable[[Self], str]] = None,
    ) -> "Deferred[T]":
        """Creates a `Deferred` that lazily produces a value from a factory."""

        target_cls = cls
        if getattr(cls, "__parameters__", None):
            return_type = None
            try:
                hints = get_type_hints(fabric)
                return_type = hints.get("return")
            except Exception:
                return_type = getattr(fabric, "__annotations__", {}).get("return")
                if return_type is None:
                    try:
                        sig = inspect.signature(fabric)
                        if sig.return_annotation is not inspect.Signature.empty:
                            return_type = sig.return_annotation
                    except Exception:
                        pass

            if return_type is not None and return_type is not Any:
                try:
                    target_cls = cls[return_type]
                except Exception:
                    pass

        return target_cls(fabric, repr=repr)


    @classmethod
    def value[T](cls, val: T) -> "Deferred[T]":
        """Creates a `Deferred` that simply contains a value while no lazy execution is needed."""

        def identity():
            return val

        repr: Callable[[Deferred], str] = (
            lambda n: val.__repr__()
        )
        node = cls.fabricate(identity, repr=repr)
        node._value = val
        return node

    @property
    def return_type(self) -> type[T]:
        orig = getattr(self, "__orig_class__", None)
        if orig is not None:
            args = get_args(orig)
            if args:
                return args[0]
        try:
            hints = get_type_hints(self.dispatcher)
            ret = hints.get("return")
            if ret is not None and ret is not Any:
                return ret
        except Exception:
            ret = getattr(self.dispatcher, "__annotations__", {}).get("return")
            if ret is not None and ret is not Any:
                return ret

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, Deferred):
            return False
        if self._value is not ... and other._value is not ...:
            return self._value == other._value
        return (
            self.dispatcher == other.dispatcher
            and self.args == other.args
            and self.kwargs == other.kwargs
        )

    def __hash__(self) -> int:
        if self._value is not ...:
            return hash(make_hashable(self._value))
        return hash((
            self.dispatcher,
            make_hashable(self.args),
            make_hashable(self.kwargs),
        ))

    def __repr__(self) -> str:
        if self.repr_func is not None:
            return self.repr_func(self)
        parts = [repr(arg) for arg in self.args]
        parts.extend(f"{k}={repr(v)}" for k, v in self.kwargs.items())
        name = getattr(self.dispatcher, "__name__", getattr(type(self.dispatcher), "__name__", "lazy"))
        return f"{name}({', '.join(parts)})"

    def build(self, cache_key: Hashable | None = None, *, env: RhombusEnvironment | None = None) -> T:
        if env is not None:
            # Nested macros can call build() without passing the outer environment.
            from rhombus.runtime import rho
            if env is not rho and rho._ctxvar.get() is not env:
                with rho._ctxvar.set(env):
                    return self.build(cache_key, env=env)

        effective_key = cache_key
        if effective_key is None and hasattr(self.dispatcher, "cache_key"):
            effective_key = self.dispatcher.cache_key(env)

        # Publish and read the pair together, even when two builds share this node.
        cached = self._cached
        if effective_key is not None and cached is not None and cached[0] == effective_key:
            return cached[1]

        if isinstance(self.dispatcher, LazyDispatcher):
            result = self.dispatcher._execute_for_version(env, *self.args, **self.kwargs) # type: ignore
        else:
            result = self.dispatcher(*self.args, **self.kwargs)

        memo: dict[int, Any] = {}

        def _deep_build(node: Any) -> Any:
            node_id = id(node)
            if node_id in memo:
                return memo[node_id]

            if isinstance(node, Deferred):
                res = node.build(cache_key=cache_key, env=env)
                memo[node_id] = res
                return res
            
            if isinstance(node, DatapackNode):
                changes = {}
                for field_name, child_value in node.fields.items():
                    new_child_value = _deep_build(child_value)
                    if new_child_value is not child_value:
                        changes[field_name] = new_child_value

                if changes:
                    new_node = copy.copy(node)
                    object.__setattr__(new_node, "_rhombus_frozen", False)
                    for k, v in changes.items():
                        object.__setattr__(new_node, k, v)
                    object.__setattr__(new_node, "_rhombus_frozen", True)
                    node = new_node
                memo[node_id] = node
                return node
                
            if isinstance(node, list):
                new_list = [_deep_build(item) for item in node]
                res = new_list if new_list != node else node
                memo[node_id] = res
                return res
            if isinstance(node, tuple):
                new_tuple = tuple(_deep_build(item) for item in node)
                res = new_tuple if new_tuple != node else node
                memo[node_id] = res
                return res
            if isinstance(node, dict):
                new_dict = {_deep_build(k): _deep_build(v) for k, v in node.items()}
                res = new_dict if new_dict != node else node
                memo[node_id] = res
                return res
            if isinstance(node, set):
                new_set = {_deep_build(item) for item in node}
                res = new_set if new_set != node else node
                memo[node_id] = res
                return res
            if isinstance(node, frozenset):
                new_frozenset = frozenset(_deep_build(item) for item in node)
                res = new_frozenset if new_frozenset != node else node
                memo[node_id] = res
                return res

            memo[node_id] = node
            return node

        result = _deep_build(result)

        if effective_key is not None:
            self._cached = (effective_key, result)
        return result



class LazyDispatcher:
    def __init__(self, func: Callable, repr_func: Callable | None = None):
        self.func = func
        self.repr_func = repr_func
        self.default_ns = get_module_extension_namespace(func.__module__) or "datapack"
        functools.update_wrapper(self, func)
        self.__signature__ = inspect.signature(func)

    def __get__(self, instance: Any, owner: Any = None) -> Any:
        if instance is None:
            return self
        return functools.partial(self, instance)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        self.__signature__.bind(*args, **kwargs)
        return Deferred(
            dispatcher=self,
            args=args,
            kwargs=kwargs,
            repr=self.repr_func
        )

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, LazyDispatcher):
            return self.func == other.func
        return False

    def __hash__(self) -> int:
        return hash(self.func)

    def cache_key(self, env: RhombusEnvironment | None = None) -> tuple[Any, ...] | None:
        from rhombus.runtime import rho
        if env is None or env is rho:
            env = rho._get_instance()
        # A Beet pack can change in place without a corresponding version change.
        if env.datapack is not None:
            return None
        return (ref(env), frozenset(env.versions.items()), env.deserialize_references_inline, env.human_readable_names)

    def _execute_for_version(self, env: RhombusEnvironment | None, *args: Any, **kwargs: Any) -> Any:
        if env is None:
            from rhombus import runtime
            env = runtime.rho

        # Each invocation owns its registrations. Restore the parent even on failure.
        with _implementation_registrations.set(()):
            result = self.func(*args, **kwargs)
            impls = _implementation_registrations.get()

        if not impls:
            return result

        parsed_impls = []
        default_impl = None

        def _parse_impl_spec(v: Any) -> tuple[str, VersionTuple] | None:
            if v is None:
                return None
            if isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], (str, int, float, tuple)):
                ns, ver = v[0], v[1]
            else:
                ns, ver = self.default_ns, v
            is_dp = (ns == "datapack")
            return (ns, parse_version_specifier(ver, is_game_version=is_dp))

        for since_v, until_v, impl_func in impls:
            p_since = _parse_impl_spec(since_v)
            p_until = _parse_impl_spec(until_v)
            
            if p_since is None and p_until is None:
                if default_impl is not None:
                    raise ValueError(
                        f"Multiple default implementations found in macro '{self.__name__}'"
                    )
                default_impl = impl_func
            else:
                parsed_impls.append((p_since, p_until, impl_func))

        def _invoke(impl_f: Callable) -> Any:
            # An implementation is no longer collecting declarations. In a nested
            # build it must not register functions in the caller's scope either.
            with _implementation_registrations.set(None):
                if not inspect.signature(impl_f).parameters:
                    return impl_f()
                return impl_f(*args, **kwargs)

        def _check(req_tuple: tuple[str, VersionTuple]) -> bool | None:
            ns, req_v = req_tuple
            return env._check_version(req_v, namespace=ns)

        valid_impls = []
        for p_since, p_until, impl_func in parsed_impls:
            if p_since is not None and _check(p_since) is not True:
                continue
            if p_until is not None and _check(p_until) is not False:
                continue
            valid_impls.append(impl_func)
            
        if len(valid_impls) > 1:
            raise ValueError(
                f"Multiple matching implementations for macro '{self.__name__}' "
                f"with versions {env.versions}. Check for overlapping ranges."
            )
        if valid_impls:
            return _invoke(valid_impls[0])

        if default_impl is not None:
            return _invoke(default_impl)

        raise NotImplementedError(
            f"No implementation found for macro '{self.__name__}' for versions: {env.versions}."
        )


type _Implementation = tuple[
    DatapackVersion | VersionString | VersionTuple | None,
    DatapackVersion | VersionString | VersionTuple | None,
    Callable,
]
_implementation_registrations: ContextVar[tuple[_Implementation, ...] | None] = ContextVar(
    "rhombus_implementations", default=None
)


def register_implementation(
    func: Callable, 
    *, 
    since: DatapackVersion | VersionString | VersionTuple | None = None,
    until: DatapackVersion | VersionString | VersionTuple | None = None
) -> None:
    registrations = _implementation_registrations.get()
    if registrations is None:
        raise RuntimeError("Implementations must be declared inside a macro.")
    _implementation_registrations.set((*registrations, (since, until, func)))


def has_implementation_registrations() -> bool:
    return bool(_implementation_registrations.get())
