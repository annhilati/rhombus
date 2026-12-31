from rhombus.library.vanilla import density_function_types

from rhombus.core.environment import ModExtension as _ModExtension
from rhombus.core.data.density_function import DensityFunction as _DensityFunction


def _register_density_functions(_env) -> None:
    for name, cls in density_function_types.__dict__.items():
        if (
            not name.startswith("_")
            and isinstance(cls, type)
            and issubclass(cls, _DensityFunction)
            and hasattr(cls, "id")
        ):
            _DensityFunction.register_type(cls)


__extension__ = _ModExtension(
    namespace="datapack",
    version=(125, 1), # 26.3-snapshot-6
    on_apply=_register_density_functions,
)
