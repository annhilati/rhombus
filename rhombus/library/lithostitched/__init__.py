"""### [Lithostitched](https://modrinth.com/mod/lithostitched) by Apollo

Offers a comprehensive suite of extended density functions and utilities for advanced world generation.

---
[Wiki](https://github.com/Apollounknowndev/lithostitched/wiki)
([Density Function Types](https://github.com/Apollounknowndev/lithostitched/wiki/Density-Function-Types), [Fast Noise Configs](https://github.com/Apollounknowndev/lithostitched/wiki/Fast-Noise-Configs))
"""

from rhombus.library.lithostitched.functions import *
from rhombus.library.lithostitched.fast_noise_config import *
from rhombus.library.lithostitched import types

from rhombus.core.environment import ModExtension as _ModExtension
from rhombus.core.data.density_function import DensityFunction as _DensityFunction

__extension__ = _ModExtension(
    namespace="lithostitched",
    version=(1, 6, 0),
    preview_beet_file_extensions={LithostitchedFastNoiseConfig},
    on_apply=lambda _env: [
        _DensityFunction.register_type(cls)
        for cls in types.__dict__.values()
        if isinstance(cls, type) and issubclass(cls, _DensityFunction) and hasattr(cls, "id")
    ],
)
