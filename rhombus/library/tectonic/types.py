from typing import ClassVar

from rhombus.core.data.density_function import MappedDensityFunction, DensityFunction
from rhombus.library.vanilla.density_function_types import NoiseDefinition


class invert(MappedDensityFunction):
    id: ClassVar[str] = "tectonic:invert"


class config_clamp(DensityFunction):
    id: ClassVar[str] = "tectonic:config_clamp"
    input: DensityFunction
    min: DensityFunction
    max: DensityFunction
    

class config_constant(DensityFunction):
    id: ClassVar[str] = "tectonic:config_constant"
    key: str


class config_noise(DensityFunction):
    id: ClassVar[str] = "tectonic:config_noise"
    noise: NoiseDefinition
    key: str
    shift_x: DensityFunction
    shift_z: DensityFunction
