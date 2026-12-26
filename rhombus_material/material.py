from typing import Self
import dataclasses

from rhombus.core.utils import JSONDict
from rhombus.std.builtin.rhombus_object import RhombusObject

from .models import MaterialRule, block, sequence, BlockState


@dataclasses.dataclass(frozen=False)
class Material(RhombusObject):

    AST: MaterialRule

    def __init__(self, v: Material | MaterialRule | str | None = None):
        if v is None:
            self.AST = sequence([])
        elif isinstance(v, Material):
            self.AST = v.AST
        elif isinstance(v, MaterialRule):
            self.AST = v
        elif isinstance(v, str):
            self.AST = self.block(v).build()
        else:
            raise TypeError(f"Expected a block name or material rule, got {type(v).__name__}")


    def build(self) -> MaterialRule:
        return self.AST

    
    @classmethod
    def block(cls, identifier: str, properties: JSONDict | None = None) -> Self:
        identifier = "minecraft:" + identifier if not ":" in identifier else identifier
        return cls(block(BlockState(id=identifier, properties=properties or None)))

    def append(self, material: Material) -> None:
        """Append a rule without mutating a previously built sequence."""
        rules = self.AST.sequence if isinstance(self.AST, sequence) else (self.AST,)
        self.AST = sequence([*rules, material.build()])
