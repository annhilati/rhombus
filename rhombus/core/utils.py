__all__ = [
    "JSONValue",
    "JSONDict",
    "BeetFile",
    "Annotation",
    "Decorator",
    "Dataclass",
    "DataclassInstance",
    "JSON_hash",
    "make_hashable",
    "fields",
    "annotated_fields",
    "GlobalBinding",
    "get_Minecraft_datapack_version"
]

from typing import Any, Callable, get_type_hints
import typing
import types
import enum
import inspect
import hashlib
import os
import uuid
import json
import warnings
import dataclasses
import contextvars
import urllib.error
import urllib.request

import beet
import beet.library.base


# ======// Typing //==============================================================================//

type JSONValue = (
    dict[str, JSONValue]
    | list[JSONValue]
    | tuple[JSONValue]
    | str
    | int
    | float
    | bool
    | None
)
type JSONDict = dict[str, JSONValue]


class BeetFile(beet.library.base.NamespaceFile):
    """The **`BeetFile`** protocol is an extension of Beets `NamespaceFile`
    protocol to include attributes and methods that are important for encoding.
    Note that both are not runtime checkable.
    """

    data: JSONDict
    encoder: Callable[[JSONDict], str]
    decoder: Callable[[str], JSONDict]


type Annotation = type
type Decorator[**P, T] = Callable[[Callable[P, T]], Callable[P, T]]
type Dataclass = type
type DataclassInstance = object


def check_type(value: Any, annotation: Annotation) -> bool:
    if annotation is typing.Any:
        return True

    # allow unresolved nodes to remain so temporarily 
    from rhombus.core.deferred import Deferred
    if isinstance(value, Deferred):
        return True
        
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)

    if origin is typing.Annotated and args:
        return check_type(value, args[0])
    
    # Union types (e.g. A | B or Union[A, B])
    if origin is typing.Union or type(annotation) is types.UnionType:
        return any(check_type(value, arg) for arg in args)
        
    if origin is typing.Literal:
        return value in args
        
    if origin is list:
        if not isinstance(value, (list, tuple)):
            return False
        if not args:
            return True
        return all(check_type(v, args[0]) for v in value)
        
    if origin is dict:
        if not isinstance(value, dict):
            return False
        if not args:
            return True
        return all(check_type(k, args[0]) and check_type(v, args[1]) for k, v in value.items())

    if origin is tuple:
        if not isinstance(value, (list, tuple)):
            return False
        if not args:
            return True
        if len(args) == 2 and args[1] is ...:
            return all(check_type(v, args[0]) for v in value)
        if len(args) != len(value):
            return False
        return all(check_type(v, arg) for v, arg in zip(value, args))
        
    if isinstance(annotation, type):
        if annotation is float and isinstance(value, int):
            return True
        if annotation is int and isinstance(value, float) and value.is_integer():
            return True
        
        if issubclass(annotation, enum.Enum):
            return isinstance(value, annotation) or value in [e.value for e in annotation]
                        
        return isinstance(value, annotation)
        
    return True


# ======// Data //================================================================================//


def JSON_hash(data: JSONDict) -> str:
    """Creates a UUID-string without dashes based of a JSON dictionary."""
    encoded_str = json.dumps(
        data, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    ).encode("utf-8")
    hash_digest = hashlib.sha256(encoded_str).digest()
    return str(uuid.UUID(bytes=hash_digest[:16])).replace("-", "")


def make_hashable(value: Any) -> Any:
    """Recursively converts unhashable built-in containers (list, dict, set) into hashable equivalents."""
    if isinstance(value, (list, tuple)):
        return tuple(make_hashable(v) for v in value)
    if isinstance(value, set):
        return frozenset(make_hashable(v) for v in value)
    if isinstance(value, dict):
        return frozenset((make_hashable(k), make_hashable(v)) for k, v in value.items())
    return value


# ======// Dataclasses //=========================================================================//


def fields(o: DataclassInstance) -> dict[str, Any]:
    """Returns the fields of a dataclass instance, that are present in the init, with their values."""
    try:
        flds = dataclasses.fields(o)
    except TypeError:
        raise TypeError(f"must be called with a dataclass instance, not: {o}")
    return dict(
        sorted({f.name: getattr(o, f.name, None) for f in flds if f.init}.items())
    )


def annotated_fields(o: Dataclass) -> dict[str, Annotation]:
    "Returns the fields of a dataclass, that are present in the init, with their annotation."
    try:
        flds = dataclasses.fields(o)
    except TypeError:
        raise TypeError(f"must be called with a dataclass type or instance, not: {o}")
    try:
        hints = get_type_hints(o)
        return {f.name: hints[f.name] for f in flds if f.init and f.name in hints}
    except (NameError, TypeError):
        try:
            from rhombus.core.data.node import get_known_datapack_types
            hints = get_type_hints(o, localns=get_known_datapack_types())
            return {f.name: hints[f.name] for f in flds if f.init and f.name in hints}
        except Exception:
            pass
        hints = inspect.get_annotations(o if isinstance(o, type) else type(o), eval_str=False)
        return {f.name: hints.get(f.name, typing.Any) for f in flds if f.init}


# ======// Global Bindings //=====================================================================//


class GlobalBinding[T]:
    """Provide a directly usable global object for any class instance.

    The underlying instance is created lazily and stays bound to the current
    context. The proxy makes it feel like a plain global object while leaving
    the target class reusable in ordinary code.
    """

    def __init__(self, factory: Callable[[], T]) -> None:
        self._factory = factory
        self._ctxvar: contextvars.ContextVar[T | None] = contextvars.ContextVar(
            f"{factory.__name__}_binding", default=None
        )
        self._default_instance: T | None = None

    def _get_instance(self) -> T:
        instance = self._ctxvar.get()
        if instance is None:
            if self._default_instance is None:
                instance = self._factory()
                self._default_instance = instance
            else:
                instance = self._default_instance
            self._ctxvar.set(instance)
        return instance

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get_instance(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._get_instance(), name, value)

    def __getattribute__(self, name: str) -> Any:
        if name.startswith("__") and name.endswith("__"):
            return getattr(self._get_instance(), name)
        return object.__getattribute__(self, name)

    def __call__(self, *args: Any, **kwargs: Any) -> T:
        return self._get_instance()(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        _DELEGATED_METHODS = {
            "__call__",
            "__getitem__",
            "__setitem__",
            "__iter__",
            "__len__",
            "__contains__",
            "__bool__",
            "__eq__",
            "__lt__",
            "__le__",
            "__gt__",
            "__ge__",
            "__add__",
            "__sub__",
            "__mul__",
            "__truediv__",
            "__radd__",
            "__rsub__",
            "__rmul__",
            "__rtruediv__",
        }
        value = getattr(self._get_instance(), name)
        if name in _DELEGATED_METHODS:
            return lambda *args, **kwargs: getattr(self._get_instance(), name)(
                *args, **kwargs
            )
        return value


# ======// Minecraft Metadata //=================================================================//


_MISODE_VERSIONS_URL = "https://raw.githubusercontent.com/misode/mcmeta/summary/versions/data.json"
_SNAPSHOT_VERSIONS_PATH = os.path.join(os.path.dirname(__file__), "mc_versions.json")
_MISODE_VERSIONS_CACHE: list[dict] | None = None
_ONLINE_FETCH_ATTEMPTED: bool = False


def _load_snapshot_versions() -> list[dict]:
    try:
        with open(_SNAPSHOT_VERSIONS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _fetch_online_versions(timeout: float = 5.0) -> list[dict] | None:
    try:
        with urllib.request.urlopen(_MISODE_VERSIONS_URL, timeout=timeout) as url:
            data = json.load(url)
            return data if isinstance(data, list) else None
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        warnings.warn(
            f"Could not fetch Minecraft version metadata from misode/mcmeta ({exc}); falling back to bundled snapshot.",
            UserWarning,
            stacklevel=3,
        )
        return None


def _lookup_datapack_version(versions: list[dict], version: str) -> float | None:
    for v in versions:
        if v.get("id") == version:
            if "data_pack_version" in v:
                major = int(v["data_pack_version"])
                minor = int(v.get("data_pack_version_minor", 0))
                return float(f"{major}.{minor}")
            raise ValueError(f"Version '{version}' does not have a data_pack_version.")
    return None


def get_Minecraft_datapack_version(version: str, *, use_cache: bool = True) -> float:
    global _MISODE_VERSIONS_CACHE, _ONLINE_FETCH_ATTEMPTED

    # 1. Fast path: resolve from in-memory cache (seeded by the bundled snapshot)
    if use_cache:
        if _MISODE_VERSIONS_CACHE is None:
            _MISODE_VERSIONS_CACHE = _load_snapshot_versions()
        if (found := _lookup_datapack_version(_MISODE_VERSIONS_CACHE, version)) is not None:
            return found

    # 2. Online lookup for unknown versions (at most once per process when use_cache=True) or explicit cache bypass
    if not use_cache or not _ONLINE_FETCH_ATTEMPTED:
        _ONLINE_FETCH_ATTEMPTED = True
        online_data = _fetch_online_versions()
        if online_data is not None:
            _MISODE_VERSIONS_CACHE = online_data
            if (found := _lookup_datapack_version(online_data, version)) is not None:
                return found
            raise ValueError(f"Version '{version}' not found in the misode/mcmeta data.")

    # 3. Offline fallback: retry bundled snapshot if use_cache=False bypassed step 1
    if _MISODE_VERSIONS_CACHE is None or not use_cache:
        _MISODE_VERSIONS_CACHE = _load_snapshot_versions()
    if (found := _lookup_datapack_version(_MISODE_VERSIONS_CACHE, version)) is not None:
        return found

    raise ValueError(
        f"Version '{version}' not found in bundled snapshot and online lookup failed. "
        "Use 'rho.set_version(datapack=...)' instead."
    )
