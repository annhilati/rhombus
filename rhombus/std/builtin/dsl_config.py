__all__ = ["DSLConfig", "field"]


from dataclasses import dataclass, field
from typing import Any, dataclass_transform

_ = field()

@dataclass_transform()
class _DSLConfigMeta(type):
    def __new__(mcls, name: str, bases: tuple[type, ...], ns: dict[str, Any]) -> type:
        cls = super().__new__(mcls, name, bases, ns)
        return dataclass(cls, eq=True)


# TODO: hashable
class DSLConfig(metaclass=_DSLConfigMeta):
    """The **`DSLConfig`** base class is a helper class for data models.
    
    """
    # This class was introduced to allow datapack resources to have density function fields,
    # while users can use the Density type instead of DensityFunction.
    
    def build(self) -> Any:
        raise NotImplementedError