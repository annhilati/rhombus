__all__ = ["CodecStruct"]

from typing import ClassVar

from rhombus.core.data.node import DatapackNode


class CodecStruct(DatapackNode):
    """The **`CodecStruct`** base class implements functionality for nodes
    in the abstract syntax tree of Rhombus that simply represent a grouping
    of parameters. This is a concept very similar to Pythons `TypedDict` class.
    """

    fileclass: ClassVar[None] = None
