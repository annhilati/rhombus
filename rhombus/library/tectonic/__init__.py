"""### [Tectonic](https://modrinth.com/datapack/tectonic) by Apollo

Exposes custom density functions and configuration nodes utilized by the Tectonic world generation mod.
This allows for seamless integration and modification of Tectonic's distinctive terrain features.
"""

from rhombus.library.tectonic.functions import *
from rhombus.library.tectonic import types

from rhombus.core.environment import ModExtension as _ModExtension
from rhombus.core.data.density_function import DensityFunction as _DensityFunction

__extension__ = _ModExtension(
    namespace="tectonic",
    version=(3, 0, 19),
    on_apply=lambda _env: [
        _DensityFunction.register_type(cls)
        for cls in types.__dict__.values()
        if isinstance(cls, type) and issubclass(cls, _DensityFunction) and hasattr(cls, "id")
    ],
)
