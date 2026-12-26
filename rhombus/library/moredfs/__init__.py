"""### [More Density Functions](https://modrinth.com/mod/more-density-functions) by Klinbee

Introduces advanced mathematical and utility density function types beyond the vanilla capabilities.
This module significantly expands the flexibility of terrain generation by adding complex operations and samplers.

---
[Wiki](https://github.com/klinbee/More-Density-Functions/wiki)
"""

from rhombus.core.environment import ModExtension as _ModExtension
from rhombus.core.models.density_function import DensityFunction as _DensityFunction

# Node classes bind their version namespace when imported.
__extension__ = _ModExtension(namespace="moredfs", version=(2, 2, 1))

from rhombus.library.moredfs.functions import *
from rhombus.library.moredfs.sub_parameters import (
    DerivativeComponent,
    DistanceMetric,
    ExtraOctaves,
    RandomSampler,
    JitterSampler,
)
from rhombus.library.moredfs import types

__extension__.density_functions = {
    cls.id: cls
    for cls in vars(types).values()
    if isinstance(cls, type)
    and issubclass(cls, _DensityFunction)
    and hasattr(cls, "id")
}
