from rhombus import Density
from rhombus.library.vanilla import density_function_types
from rhombus.runtime import rho
from rhombus import engine

import beet
import beet.contrib.worldgen as worldgen


def test_partitioning():

    assert Density.partitioned(1.0).build() == (
        density_function_types.Reference(
            engine.IDENTIFIER_PREAMBLE + "d0ff5974b6aa52cf562bea5921840c03",
            definition=density_function_types.constant(value=1.0),
        )
    )

    assert (Density(1.0).named("test")).build() == (
        density_function_types.Reference("minecraft:test", definition=density_function_types.constant(value=1.0))
    )

    with beet.DataPack(path="test_pack_hfcbsjfi4") as dp:
        old_dp = rho.datapack
        rho.datapack = dp

        dp.clear()

        (Density(3.14).named("a:config")).implement(dp, "main:function")
        assert dp[worldgen.WorldgenDensityFunction][
            "a:config"
        ] == worldgen.WorldgenDensityFunction(3.14)

        rho.datapack = old_dp


def test_unify_values():

    # int
    assert Density(1).AST == Density(density_function_types.constant(1.0)).AST

    # float
    assert Density(4.5).AST == Density(density_function_types.constant(4.5)).AST

    # str
    assert Density("test:reference").AST == Density(density_function_types.Reference("test:reference")).AST

    # DensityFunction
    assert Density(density_function_types.constant(1.0)).AST == Density(density_function_types.constant(1.0)).AST


def test_named_repr():
    assert repr(Density(5).named("value")) == 'Density(5.0).named("minecraft:value")'
    assert repr(Density("in").named("value")) == 'Density("minecraft:in").named("minecraft:value")'
    assert repr((Density(5) + 3).named("sum")) == '(5.0 + 3.0).named("minecraft:sum")'
    assert repr(Density(5).named("value") + "other") == '(Density(5.0).named("minecraft:value") + "minecraft:other")'
    assert repr(Density("in").named("value") - "other") == '(Density("minecraft:in").named("minecraft:value") - "minecraft:other")'


def test_rounding_multiple_and_decimals():
    import pytest
    from rhombus import math, vanilla
    from rhombus.library.vanilla import density_function_types as dft

    prev_versions = dict(rho.versions)
    try:
        rho.require({vanilla: 125.1})
        x = Density("in")

        assert math.round(x, decimals=2).build() == dft.round(x.build(), dft.constant(10**-2))
        assert math.round(x, multiple=0.25).build() == dft.round(x.build(), dft.constant(0.25))
        assert math.floor(x, multiple=4).build() == dft.floor(x.build(), dft.constant(4.0))
        assert math.ceil(x, multiple=x).build() == dft.ceil(x.build(), x.build())
        assert math.truncate(x, multiple=0.5).build() == dft.truncate(x.build(), dft.constant(0.5))

        with pytest.raises(ValueError, match="Cannot specify both"):
            math.round(x, decimals=2, multiple=0.5).build()

        rho.require({vanilla: 80})
        legacy_round = math.round(x, multiple=0.25).build()
        assert isinstance(legacy_round, dft.mul)
        assert legacy_round.right == dft.constant(0.25)
    finally:
        rho.versions = prev_versions
