__all__ = ["IDENTIFIER_PREAMBLE", "generate_identifier", "unwrap_nested_partitions"]

import hashlib

from rhombus.core import DatapackNode, DensityFunction, Reference, JSONDict, transform, JSON_hash
from rhombus.runtime import rho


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


IDENTIFIER_PREAMBLE = "rhombus:generated/"


def generate_identifier(data: JSONDict) -> str:
    
    hash = JSON_hash(data)
    hash_digest = hashlib.sha256(hash.encode()).digest()
    
    identifier = hash
    
    if rho.human_readable_names:
        adj_idx = int.from_bytes(hash_digest[0:4], "little") % len(_ADJECTIVES)
        noun_idx = int.from_bytes(hash_digest[4:8], "little") % len(_NOUNS)
        num = int.from_bytes(hash_digest[8:12], "little") % 10000
        identifier = f"{_ADJECTIVES[adj_idx]}_{_NOUNS[noun_idx]}_{num:04d}"
    
    return IDENTIFIER_PREAMBLE + identifier


def unwrap_nested_partitions(df: DensityFunction) -> DensityFunction:
    """Inlines intermediate auto-generated references (such as nested caching functions)
    into the current node so they do not produce redundant separate files.
    """
    import rhombus.library.vanilla.types as vt
    import rhombus.library.vanilla.legacy_types as lt
    from rhombus import engine

    # TODO
    caching_types = (
        vt.cache,
        lt.cache_2d,
        lt.flat_cache,
        lt.cache_all_in_cell,
        lt.interpolated,
    )

    while (
        isinstance(df, Reference)
        and df.target.startswith(engine.IDENTIFIER_PREAMBLE)
        and df.definition is not None
    ):
        df = df.definition

    def _unwrap_caching_references(n: DatapackNode) -> DatapackNode:
        if (
            isinstance(n, Reference)
            and n.target.startswith(engine.IDENTIFIER_PREAMBLE)
            and isinstance(n.definition, caching_types)
        ):
            return n.definition
        return n

    return transform(df, _unwrap_caching_references)