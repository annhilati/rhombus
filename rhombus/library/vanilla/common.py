from typing import Optional, Literal

from rhombus.core.data import CodecStruct, field
from rhombus.core.utils import JSONDict


class BlockState(CodecStruct):

    def __post_init__(self):
        self.id = "minecraft:" + self.id if ":" not in self.id else self.id

    id: str = field(legacy_keys={115: "Name"})
    properties: Optional[JSONDict] = field(None, legacy_keys={115: "Properties"})
    
    
class VerticalAnchor(CodecStruct):
    type: Literal["absolute", "above_bottom", "below_top", "relative_to_sea_level"]
    value: int = field(validate=lambda x: -2032 <= x <= 2031)

    @classmethod
    def Absolute(cls, height: int):
        return cls(type="absolute", value=height)

    @classmethod
    def Above_bottom(cls, height: int):
        return cls(type="above_bottom", value=height)

    @classmethod
    def Below_top(cls, depth: int):
        return cls(type="below_top", value=depth)

    @classmethod
    def Relative_to_sea_level(cls, height: int):
        return cls(type="relative_to_sea_level", value=height)

    def serialize_toplevel(self) -> JSONDict:
        return {
            self.type: self.value
        }

    @classmethod
    def deserialize_toplevel(cls, data: JSONDict):
        return cls(type=list(data.keys())[0], value=list(data.values())[0])