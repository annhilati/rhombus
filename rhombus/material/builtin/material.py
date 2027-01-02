from typing import Callable, Self
from contextvars import ContextVar
import dataclasses

from rhombus.core.deferred import Deferred
from rhombus.std.builtin.rhombus_object import DeferredASTObject

from rhombus.library.vanilla.material_rule_types import MaterialRule, Reference, sequence


type AnyMaterial = Material | MaterialRule | Deferred[MaterialRule] | str
type _ScopedRule = tuple["Material", MaterialRule | Deferred[MaterialRule]]

_ACTIVE_SCOPES: ContextVar[tuple[list[_ScopedRule], ...]] = ContextVar(
    "rhombus_material_active_scopes",
    default=(),
)


@dataclasses.dataclass(frozen=False)
class Material(DeferredASTObject):

    AST: Deferred[MaterialRule]

    def __init__(self, v: AnyMaterial | None = None):
        if v is None:
            self.AST = Deferred.value(sequence([]))
        elif isinstance(v, Material):
            self.AST = v.AST
        elif isinstance(v, Deferred):
            self.AST = v
        elif isinstance(v, MaterialRule):
            self.AST = Deferred.value(v)
        elif isinstance(v, str):
            identifier = "minecraft:" + v if ":" not in v else v
            self.AST = Deferred.value(Reference(target=identifier))
        else:
            raise TypeError(f"Cannot resolve object of type {type(v).__name__} to a Material")

    def __repr__(self) -> str:
        return self.AST.__repr__()
    
    def named(self, identifier: str, /) -> Self:
        ...

    def build(self) -> MaterialRule:
        return self.AST.build()

    @classmethod
    def _emit_to_scope(cls, target: "Material", rule: MaterialRule | Deferred[MaterialRule]) -> bool:
        scopes = _ACTIVE_SCOPES.get()
        if not scopes:
            return False
        scopes[-1].append((target, rule))
        return True

    @classmethod
    def _capture_scope[T](cls, fn: Callable[[], T]) -> tuple[list[_ScopedRule], T]:
        captured: list[_ScopedRule] = []
        token = _ACTIVE_SCOPES.set((*_ACTIVE_SCOPES.get(), captured))
        try:
            res = fn()
        finally:
            _ACTIVE_SCOPES.reset(token)
        return captured, res

    def run(self, material: AnyMaterial) -> None:
        item = Material(material).AST
        item_raw = getattr(item, "_value", None)
        new_items = list(item_raw.sequence) if isinstance(item_raw, sequence) else [item]

        if _ACTIVE_SCOPES.get():
            for sub in new_items:
                self._emit_to_scope(self, sub)
            return

        raw = getattr(self.AST, "_value", None)
        if isinstance(raw, sequence):
            self.AST = Deferred.value(sequence([*raw.sequence, *new_items]))
        else:
            self.AST = Deferred.value(sequence([self.AST, *new_items]))

    def append(self, material: AnyMaterial) -> None:
        self.run(material)
