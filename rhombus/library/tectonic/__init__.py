"""### [Tectonic](https://modrinth.com/datapack/tectonic) by Apollo

Exposes custom density functions and configuration nodes utilized by the Tectonic world generation mod.
This allows for seamless integration and modification of Tectonic's distinctive terrain features.
"""

from rhombus.library.tectonic.functions import *
from rhombus.library.tectonic import types

from rhombus.core.environment import ModExtension as _ModExtension
from rhombus.core.models.density_function import DensityFunction as _DensityFunction

__extension__ = _ModExtension(
    namespace="tectonic",
    version=(3, 0, 19),
    density_functions={
        cls.id: cls
        for name, cls in types.__dict__.items()
        if isinstance(cls, type)
        and issubclass(cls, _DensityFunction)
        and hasattr(cls, "id")
    },
)
