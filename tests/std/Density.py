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
