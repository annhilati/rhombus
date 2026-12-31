import pytest

import beet
import beet.contrib.worldgen as worldgen

from rhombus.core import DensityFunction, constant, Reference, Unknown
from rhombus.library.vanilla import density_function_types as dft
from rhombus.std.noise import Noise

from rhombus import rho


def test_deserialize_dicts_with_type_key():

    assert DensityFunction.deserialize_toplevel(
        {"type": "minecraft:constant", "value": 3.14}
    ) == constant(3.14)


def test_deserialize_literals():

    # Constants
    assert DensityFunction.deserialize_inline(3.14) == constant(3.14)

    # References
    assert DensityFunction.deserialize_inline("some:reference") == Reference(
        "some:reference"
    )

    # References with available context
    with beet.DataPack(path="test_pack_hfcbsjfi4") as dp:
        old_dp = rho.datapack
        rho.datapack = dp

        dp.clear()

        dp["some:function"] = worldgen.WorldgenDensityFunction(
            {"type": "minecraft:constant", "value": 3.14}
        )

        assert DensityFunction.deserialize_inline("some:function") == Reference(
            "some:function", constant(3.14)
        )

        rho.datapack = old_dp


def test_serialize_literals():

    # Constants
    assert constant(3.14).serialize_inline() == 3.14

    # References
    assert Reference("some:reference").serialize_inline() == "some:reference"
    assert (
        Reference("some:reference", definition=constant(3.14)).serialize_inline()
        == "some:reference"
    )

    assert Reference("some:reference").serialize_toplevel() == {
        "type": "minecraft:add",
        "left": "some:reference",
        "right": 0.0,
    }
    # Be aware of the order of arguments


def test_Unknown_type():

    with pytest.warns(UserWarning, match="Could not deserialize density function with type 'this:does_not_exist'"):
        assert DensityFunction.deserialize_toplevel(
            {"type": "this:does_not_exist", "arg1": 1, "arg2": 2}
        ) == Unknown("this:does_not_exist", {"arg1": 1, "arg2": 2})


def test_deserialize_noise_types():

    df = DensityFunction.deserialize_toplevel(
        {"type": "minecraft:noise", "noise": "minecraft:cave_cheese", "xz_scale": 1.0, "y_scale": 2.0}
    )
    assert isinstance(df, dft.noise)
    assert df.noise == Noise.refer("minecraft:cave_cheese").build()
    assert df.xz_scale == 1.0
    assert df.y_scale == 2.0

    df_shift = DensityFunction.deserialize_toplevel(
        {"type": "minecraft:shift", "noise": "minecraft:cave_cheese"}
    )
    assert isinstance(df_shift, dft.shift)
    assert df_shift.noise == Noise.refer("minecraft:cave_cheese").build()
