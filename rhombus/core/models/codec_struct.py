__all__ = ["CodecStruct"]


from typing import ClassVar

from rhombus.core.node import DatapackNode


class CodecStruct(DatapackNode):
    """The **`CodecStruct`** base class implements functionality for nodes
    in the abstract syntax tree of Rhombus that simply represent a grouping
    of parameters. This is a concept very similar to Pythons `TypedDict` class.

    [Rhombus Documentation Reference](https://annhilati.github.io/rhombus/devs/abstraction/)
    """

    fileclass: ClassVar[None] = None
