from typing import Self
import dataclasses

from rhombus.core.utils import JSONDict
from rhombus.std.builtin.rhombus_object import RhombusObject

from .models import MaterialRule, block, BlockState


@dataclasses.dataclass(frozen=False)
class Material(RhombusObject):

    AST: MaterialRule

    def __init__(self, v: Material | MaterialRule | str):
        if isinstance(v, Material):
            self.AST = v.AST
        elif isinstance(v, MaterialRule):
            self.AST = v
        elif isinstance(v, str):
            self.AST = self.block(v).AST
        else:
            raise TypeError


    def build(self) -> MaterialRule:
        return self.AST

    
    @classmethod
    def block(cls, identifier: str, properties: JSONDict = {}) -> Self:
        identifier = "minecraft:" + identifier if not ":" in identifier else identifier
        return cls(block(BlockState(id=identifier, properties=properties or None)))
