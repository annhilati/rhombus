from typing import ClassVar, Literal, Optional

from beet.contrib.worldgen import WorldgenNoise

from rhombus.core.data import DatapackResource, field
from rhombus.core.utils import BeetFile
from rhombus import runtime


class NoiseDefinition(DatapackResource):
    fileclass: ClassVar[type[BeetFile]] = WorldgenNoise
    
    base_octave: int = field(legacy_keys={113: "firstOctave"}, validate=lambda x: True if runtime.rho.datapack_version < 113 or -32 <= x <= 32 else False)
        # If legacy_random_source in the noise settings is true, it must be an integer between -32 and 0 (inclusive).
    amplitude_modifiers: Optional[list[float]] = field(legacy_keys={113: "amplitudes"}, legacy_types={113: list[float]})
    base_amplitude: float = field(1.0, added_with=113)
    octave_count: int = field(1, added_with=113)
        # If legacy_random_source in the noise settings is true, octave_count + base_octave needs to be less than or equal to 1.
    normalize: bool | Literal["legacy"] = field(True, added_with=113)