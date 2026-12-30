__all__ = ["Density", "AnyDensity"]

from typing import Any, Self, Literal, overload, TYPE_CHECKING
import dataclasses
import re

import beet
import beet.contrib.worldgen as beet_worldgen

from rhombus.core.deferred import Deferred
from rhombus.core.data import DensityFunction, constant, Reference
from rhombus.core.utils import JSONDict
from rhombus.std.builtin.rhombus_object import RhombusObject
from rhombus import runtime


type AnyDensity = Density | Deferred[DensityFunction] | DensityFunction | float | int | str
"Type for denoting that any straightforward shorthand for a density function value can be used."

if TYPE_CHECKING:
    from rhombus.std.conditional.fluent import Condition


@dataclasses.dataclass(frozen=False)
class Density(RhombusObject):
    """The **`Density`** class is the central type that represents a density function.

    ## Creation
    Primitive density values can be constructed from various types:
    - literal numbers for constant values,
    - strings for references,
    - other `Density`, `DensityFunction` or `Deferred[DensityFunction]` objects.

    To create a `Density` object from a dictionary, use `~.from_dict()` instead
    of the constructor.

    ## Naming & Partitioning
    By default, file names are generated randomly (based on the content).
    Although an identifier can be assigned to a `Density` object to facilitate
    debugging or to provide configurable values or compatability with other packs:

        df = Density(5).named("minecraft:my_variable")

    Naming a density function partitiones it from the otherwise monolithic
    density function tree. To partition without naming use `Density.partitioned()`.
    """

    AST: Deferred[DensityFunction]
    "The abstract syntax tree of macros of the density."


    def __init__(self, v: AnyDensity):

        if isinstance(v, Density):
            self.AST = v.AST

        elif isinstance(v, Deferred):
            self.AST = v

        elif isinstance(v, DensityFunction):
            self.AST = Deferred.value(v)

        elif isinstance(v, (int, float)):
            self.AST = Deferred.value(constant(float(v)))
    
        elif isinstance(v, str):
            if ":" not in v:
                v = "minecraft:" + v

            self.AST = Deferred.value(Reference.deserialize_inline(v))
            # Reference deserialization automatically resolves the reference if possible
    
        else:
            raise ValueError(
                f"Cannot resolve object of type {type(v).__name__} to a density function"
            )

    def __repr__(self) -> str:
        return self.AST.__repr__()
    
    def __hash__(self) -> int:
            return hash(self.AST)


    # ======// Factories //======================================================================//

    def named(self, identifier: str, /) -> Self:
        """Specifies the resource identifier with which the density function will be compiled."""
        if not isinstance(identifier, str):
            raise TypeError("identifier has to be of string type")
        identifier = "minecraft:" + identifier if ":" not in identifier else identifier

        def build_reference() -> Reference:
            from rhombus import engine
            df_build = self.build()
            df_build = engine.unwrap_nested_references(df_build)
            return Reference(identifier, definition=df_build)

        def repr(node: Deferred[Reference]) -> str:
            val = getattr(self.AST, "_value", None)
            if isinstance(val, constant):
                return f"Density({val.value!r}).named(\"{identifier}\")"
            if isinstance(val, Reference):
                return f"Density(\"{val.identifier}\").named(\"{identifier}\")"

            s = f"{self!r}"
            try:
                f_val = float(s)
                return f"Density({f_val!r}).named(\"{identifier}\")"
            except (ValueError, TypeError):
                pass

            if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
                inner = s[1:-1]
                if re.fullmatch(r"[a-z0-9_.-]+:[a-z0-9_./-]+", inner):
                    return f"Density(\"{inner}\").named(\"{identifier}\")"

            return f"{self!r}.named(\"{identifier}\")"

        return Density(Deferred.fabricate(build_reference, repr=repr))


    # IDEA: Could lowkey become a property like Matrix.T
    @classmethod
    def partitioned(cls, value: AnyDensity) -> Density:
        """Creates a new `Density` object which value will be compiled to a separate file.
        This is mainly used to enable caching in older versions.
        """
        def build_partitioned() -> Reference:
            from rhombus import engine
            df_build = Density(value).build()
            df_build = engine.unwrap_nested_references(df_build)
            return Reference(engine.generate_identifier(df_build.serialize_toplevel()), definition=df_build)

        return Density(Deferred.fabricate(build_partitioned, repr=lambda n: value.__repr__()))
    
    
    # Experimental
    # @property
    # def partitioned(self) -> Density:
    #     """Creates a new `Density` object which value will be compiled to a separate file.
    #     This is mainly used to enable caching in older versions.
    #     """
    #     def build_partitioned() -> Reference:
    #         from rhombus import engine
    #         df_build = self.build()
    #         df_build = engine.unwrap_nested_references(df_build)
    #         return Reference(engine.generate_identifier(df_build.serialize_toplevel()), definition=df_build)

    #     return Density(Deferred.fabricate(build_partitioned, repr=lambda n: self.__repr__()))


    @classmethod
    def from_dict(cls, dict: JSONDict) -> Density:
        """Creates a `Density` object from a density function definition dictionary."""
        active_dp = runtime.rho.datapack

        @runtime.datapack_handler # TODO: This workaround is stupid
        def _deserialize(dp: beet.DataPack | None):
            return DensityFunction.deserialize_toplevel(dict)

        return Density(
            Deferred.fabricate(
                lambda: _deserialize(dp=active_dp if active_dp is not None else runtime.rho.datapack)
            )
        )


    @classmethod
    @runtime.datapack_handler
    def from_datapack(cls, dp: beet.DataPack, identifier: str) -> Self | None:
        """Creates a `Density` object from a density function in a Beet datapack.
        
        Parameters:
            dp (DataPack): A Beet datapack.
            identifier (str): Resource identifier of the density function.

        Returns:
            Density: The density function as a `Density` object if it is present in the datapack.
            None: otherwise. (won't raise if no density function is present)
        """

        identifier = "minecraft:" + identifier if ":" not in identifier else identifier

        file = dp[beet_worldgen.WorldgenDensityFunction].get(identifier)
        if file is None:
            return None

        return Density.from_dict(file.data)


    # Remove this from this scope?
    # This is basically just a helper for autocompletion
    type NoiseRouter = Literal[
        "barrier",
        "continents",
        "depth",
        "erosion",
        "final_density",
        "fluid_level_floodedness",
        "fluid_level_spread",
        "lava",
        "initial_density_without_jaggedness",
        "preliminary_surface_level",
        "chunk_surface_level",
        "ridges",
        "temperature",
        "vegetation",
        "vein_gap",
        "vein_ridged",
        "vein_toggle",
    ]

    @classmethod
    @runtime.datapack_handler
    def from_datapack_noise_settings(
        cls,
        dp: beet.DataPack,
        noise_settings: str,
        object: Literal["noise_router", "aquifers"],
        key: str | NoiseRouter
    ) -> Self | None:
        """Creates a `Density` object from a noise router entry from noise settings in a Beet datapack.
        
        Parameters:
            dp (DataPack): A Beet datapack.
            noise_settings (str): Resource identifier of the noise settings.
            noise_router (str): Noise router entry with a density function.

        Returns:
            Density: The noise router entry as a `Density` object if it is present in the datapack.
            None: otherwise. (won't raise if no noise router entry is present)
        """

        identifier = (
            "minecraft:" + noise_settings
            if ":" not in noise_settings
            else noise_settings
        )

        file = dp[beet_worldgen.WorldgenNoiseSettings].get(identifier)

        if (
            file is None
            or file.data.get(object) is None
            or file.data.get(object).get(key) is None
        ):
            return None

        return Density.from_dict(file.data[object][key])


    # ======// Processing //=====================================================================//

    def build(self) -> DensityFunction:
        """Builds the `DensityFunction` data model from the `Density` object."""
        return self.AST.build()


    # ======// Indev //===========================================================================//
    
    def info(self):
        """Build the density function model and Provides information about the number of nodes it contains."""
        from rhombus.engine import analyze_complexity
        return analyze_complexity(self.build())


    # =====// Safety //==========================================================================//

    @classmethod
    def is_any_density(cls, v: AnyDensity | Any) -> bool:
        try:
            cls(v)
            return True
        except:
            return False

    @overload
    def is_of_type(self) -> DensityFunction: ...
    @overload
    def is_of_type(self, t: DensityFunction) -> bool: ...
    def is_of_type(self, *args):
        if len(args) == 0:
            return type(self.build())
        return isinstance(self.build(), args[0])


    # ======// Arithmetic Magic //================================================================//

    def __add__(self, other) -> Density:
        from rhombus.std.math.general import add
        return add(self, other)

    def __radd__(self, other) -> Density:
        return self.__add__(other)

    def __sub__(self, other) -> Density:
        from rhombus.std.math.general import sub
        return sub(self, other)

    def __rsub__(self, other) -> Density:
        from rhombus.std.math.general import sub
        return sub(other, self)

    def __mul__(self, other) -> Density:
        from rhombus.std.math.general import mul
        return mul(self, other)  

    def __rmul__(self, other) -> Density:
        return self.__mul__(other)

    def __truediv__(self, other) -> Density:
        from rhombus.std.math.general import div
        return div(self, other)

    def __rtruediv__(self, other):
        from rhombus.std.math.general import div
        return div(other, self)

    def __floordiv__(self, other):
        from rhombus.std.math import floordiv
        return floordiv(self, other)

    def __rfloordiv__(self, other):
        from rhombus.std.math import floordiv
        return floordiv(other, self)

    def __mod__(self, other):
        from rhombus.std.math import mod
        return mod(self, other)

    def __rmod__(self, other):
        from rhombus.std.math import mod
        return mod(other, self)

    def __pow__(self, other):
        from rhombus.std.math import pow
        return pow(self, other)

    def __rpow__(self, other):
        from rhombus.std.math import pow
        return pow(other, self)

    def __and__(self, other):
        from rhombus.std.math import max
        return max(other, self)

    def __or__(self, other):
        from rhombus.std.math import min
        return min(other, self)

    def __abs__(self) -> Density:
        from rhombus.std.math import abs
        return abs(self)

    def __neg__(self) -> Density:
        from rhombus.std.math import neg
        return neg(self)
        
    def __pos__(self) -> Self:
        return self

    # ======// Logical Magic //===================================================================//

    def __eq__(self, other) -> Condition:
        from rhombus.std.conditional.fluent import when
        cond = when(self).equals(other)
        
        def _fallback():
            if hasattr(other, "AST"):
                return self.AST == other.AST
            return False
            
        object.__setattr__(cond, "_truthy_eval_fallback", _fallback)
        return cond

    def __ne__(self, other) -> Condition:
        from rhombus.std.conditional.fluent import when
        cond = when(self).unequals(other)
        
        def _fallback():
            if hasattr(other, "AST"):
                return self.AST != other.AST
            return True
            
        object.__setattr__(cond, "_truthy_eval_fallback", _fallback)
        return cond

    def __gt__(self, other) -> Condition:
        from rhombus.std.conditional.fluent import when
        return when(self).greater(other)

    def __lt__(self, other) -> Condition:
        from rhombus.std.conditional.fluent import when
        return when(self).less(other)

    def __ge__(self, other) -> Condition:
        from rhombus.std.conditional.fluent import when
        return when(self).atleast(other)

    def __le__(self, other) -> Condition:
        from rhombus.std.conditional.fluent import when
        return when(self).atmost(other)