"""### [En-sityFunctions](https://modrinth.com/mod/en-sityfunction) by MikeStorm03

Provides specialized density function types for structuring the End dimension.
These functions facilitate the separation and shaping of distinct regions,
such as isolating the main central island from the surrounding outer islands.
"""

from .functions import *
from . import types

from rhombus.core.environment import ModExtension as _ModExtension
from rhombus.core.data.density_function import DensityFunction as _DensityFunction

__extension__ = _ModExtension(
    namespace="ensity",
    version=(0, 1, 2),
    on_apply=lambda _env: [
        _DensityFunction.register_type(cls)
        for cls in types.__dict__.values()
        if isinstance(cls, type) and issubclass(cls, _DensityFunction) and hasattr(cls, "id")
    ],
)
