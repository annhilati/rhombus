"""### [More Density Functions](https://modrinth.com/mod/more-density-functions) by Klinbee

Introduces advanced mathematical and utility density function types beyond the vanilla capabilities.
This module significantly expands the flexibility of terrain generation by adding complex operations and samplers.

---
[Wiki](https://github.com/klinbee/More-Density-Functions/wiki)
"""

from rhombus.library.moredfs.functions import *
from rhombus.library.moredfs.sub_parameters import (
    DerivativeComponent,
    DistanceMetric,
    ExtraOctaves,
    RandomSampler,
    JitterSampler,
)
from rhombus.library.moredfs import types

from rhombus.core.environment import ModExtension as _ModExtension
from rhombus.core.data.density_function import DensityFunction as _DensityFunction

__extension__ = _ModExtension(
    namespace="moredfs",
    version=(2, 2, 1),
    on_apply=lambda _env: [
        _DensityFunction.register_type(cls)
        for cls in types.__dict__.values()
        if isinstance(cls, type) and issubclass(cls, _DensityFunction) and hasattr(cls, "id")
    ],
)
