from rhombus.library.vanilla import density_function_types

from rhombus.core.environment import ModExtension as _ModExtension
from rhombus.core.data.density_function import DensityFunction as _DensityFunction

__extension__ = _ModExtension(
    namespace="datapack",
    version=(125, 1), # 26.3-snapshot-6
    density_functions=[
        cls
        for name, cls in {**density_function_types.__dict__}.items()
        if not name.startswith("_")
        and isinstance(cls, type)
        and issubclass(cls, _DensityFunction)
        and hasattr(cls, "id")
    ]
)
