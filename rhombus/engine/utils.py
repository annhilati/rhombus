__all__ = ["IDENTIFIER_PREAMBLE", "generate_identifier", "unwrap_nested_references"]

from typing import Callable, Collection
import dataclasses
import hashlib

from rhombus.core.data import DensityFunction, Reference, constant
from rhombus.core.utils import JSONDict, JSON_hash
from rhombus.library.vanilla import density_function_types as dft
from rhombus import runtime


IDENTIFIER_PREAMBLE = "rhombus:generated/" # make this an environment variable?

_ADJECTIVES = [
    "agile", "brave", "calm", "clever", "cool", "crazy", "eager", "epic",
    "fierce", "fluffy", "flying", "frosty", "golden", "happy", "hidden",
    "jolly", "lazy", "lucky", "magic", "mighty", "mystic", "noble", "proud",
    "quiet", "rapid", "secret", "silent", "smart", "sneaky", "solid", "swift",
    "wild", "wise", "wooden", "ancient", "angry", "awesome", "bold",
    "bouncy", "bright", "broken", "bumpy", "busy", "careful", "chilly", "chunky",
    "classic", "clean", "clumsy", "creepy", "crispy", "curious", "cute", "dark",
    "deadly", "deep", "dizzy", "dry", "dusty", "empty", "evil", "fancy", "fast",
    "fat", "fierce", "filthy", "fine", "flat", "fresh", "friendly", "funny",
    "gentle", "giant", "glad", "gloomy", "good", "great", "greedy", "green",
    "heavy", "holy", "hot", "huge", "hungry", "icy", "itchy", "kind", "large",
    "light", "little", "lonely", "long", "lost", "loud", "lovely", "mad", "mean"
]

_NOUNS = [
    "axolotl", "bee", "cat", "creeper", 
    "enderman", "fox", "frog", "ghast", "horse",
    "llama", "panda", "phantom",
    "piglin", "sheep", "slime", "spider", "squid",
    "turtle", "warden", "wolf", "zombie", "allay", "armadillo",
    "bat", "blaze", "breeze", "camel", "chicken", "cod", "cow", "dolphin",
    "donkey", "drowned", "evoker", "glowsquid", "goat",
    "hoglin", "husk", "illusioner", "magmacube", "mooshroom",
    "mule", "ocelot", "parrot", "pig", "pillager", "pufferfish",
    "rabbit", "ravager", "salmon", "shulker", "silverfish", "skeleton",
    "sniffer", "snowgolem", "stray", "strider", "tadpole", "vex",
    "villager", "vindicator", "witch", "wither", "zoglin"
]


def generate_identifier(data: JSONDict) -> str:
    
    hash = JSON_hash(data)
    hash_digest = hashlib.sha256(hash.encode()).digest()
    
    identifier = hash
    
    if runtime.rho.human_readable_names:
        adj_idx = int.from_bytes(hash_digest[0:4], "little") % len(_ADJECTIVES)
        noun_idx = int.from_bytes(hash_digest[4:8], "little") % len(_NOUNS)
        num = int.from_bytes(hash_digest[8:12], "little") % 10000
        identifier = f"{_ADJECTIVES[adj_idx]}_{_NOUNS[noun_idx]}_{num:04d}"
    
    return IDENTIFIER_PREAMBLE + identifier


def _is_expensive_noise(n: dft.NoiseDefinition) -> bool:
    if n.is_reference:
        return True
    if n.amplitude_modifiers:
        return sum(1 for a in n.amplitude_modifiers if a != 0) >= 1
    return (n.octave_count or 0) >= 1


def _is_expensive_spline(s: dft.SplineConfig, *, min_points: int = 4) -> bool:
    for point in s.points:
        if isinstance(point.value, dft.SplineConfig):
            return True
        if isinstance(point.value, DensityFunction) and not isinstance(point.value, constant):
            return True
    return len(s.points) >= min_points


# TODO: Make these environment variables and populate by extensions?
TRUE_CACHES: list[type[DensityFunction]] = [dft.cache, dft.cache_2d, dft.cache_all_in_cell, dft.flat_cache]
"`DensityFunction` types that can reduce redundant calculations."
CACHE_LIKES: list[type[DensityFunction]] = [dft.interpolated, dft.upscale]
"`DensityFunction` types that can reduce calculations, but not by caching."
EXPENSIVE_NODES: dict[type[DensityFunction], Callable[[DensityFunction], bool]] = {
    dft.noise: lambda n: _is_expensive_noise(n.noise),
    dft.shifted_noise: lambda n: _is_expensive_noise(n.noise),
    dft.shift: lambda n: _is_expensive_noise(n.noise),
    dft.shift_a: lambda n: _is_expensive_noise(n.noise),
    dft.shift_b: lambda n: _is_expensive_noise(n.noise),
    dft.old_blended_noise: lambda n: n.xz_scale != 0 and n.y_scale != 0,
    dft.end_outer_islands: lambda n: True,
    dft.end_islands: lambda n: True,
    dft.weird_scaled_sampler: lambda n: _is_expensive_noise(n.noise),
    dft.spline: lambda n: _is_expensive_spline(n.spline),
    dft.find_top_surface: lambda n: True, # check whether we should distinguish between using cache and upscale
}
"`DensityFunction` types that are especially expensive. Their associated function return `True` when a node should be cached."
DONT_CACHE_INSIDE: dict[type[DensityFunction], Callable[[DensityFunction], Collection[str]]] = {  # NOTE: The functions return what fields to not cache
    dft.domain_warp: lambda n: ["input"],
}
"`DensityFunction` types in which certain fields should not be cached. Their associated function return a collection of the affected fields' names."



def unwrap_nested_references(df: DensityFunction) -> DensityFunction:
    """Inlines immediately nested auto-generated caching references (e.g. `flat_cache(cache_2d(...))`)
    so chained cachers do not produce redundant separate files, while keeping shared subtrees intact.
    """
    cacher_types = tuple(TRUE_CACHES + CACHE_LIKES)

    while (
        isinstance(df, Reference)
        and df.target.startswith(IDENTIFIER_PREAMBLE)
        and df.definition is not None
    ):
        df = df.definition

    if isinstance(df, cacher_types) and hasattr(df, "input"): # TODO: obviously, the cache's input is not trivial. This could be improved
        inner = df.input
        while (
            isinstance(inner, Reference)
            and inner.target.startswith(IDENTIFIER_PREAMBLE)
            and isinstance(inner.definition, cacher_types)
        ):
            inner = unwrap_nested_references(inner.definition)
        if inner is not df.input:
            df = dataclasses.replace(df, input=inner)

    return df