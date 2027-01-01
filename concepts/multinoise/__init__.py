"""The **`multinoise`** module brings biome layout and region-dependent terrain features and material rules under one hood."""

__all__ = ["MultiNoiseRegion", "MultiNoiseRouter", "fittest_marker"]

import dataclasses

from rhombus.std.builtin.density import Density
from rhombus.std import math, caching, conditional


@dataclasses.dataclass
class MultiNoiseRouter:
    temperature: Density = Density(0)
    humidity: Density = Density(0)
    continentalness: Density = Density(0)
    erosion: Density = Density(0)
    weirdness: Density = Density(0)
    depth: Density = Density(0)
    
    def fitness(self, region: MultiNoiseRegion) -> Density:
        return caching.optimize(math.sum(
            math.max(0, region.temperature[0] - self.temperature, self.temperature - region.temperature[1]) ** 2,
            math.max(0, region.humidity[0] - self.humidity, self.humidity - region.humidity[1]) ** 2,
            math.max(0, region.continentalness[0] - self.continentalness, self.continentalness - region.continentalness[1]) ** 2,
            math.max(0, region.erosion[0] - self.erosion, self.erosion - region.erosion[1]) ** 2,
            math.max(0, region.weirdness[0] - self.weirdness, self.weirdness - region.weirdness[1]) ** 2,
            math.max(0, region.depth[0] - self.depth, self.depth - region.depth[1]) ** 2,
        ) + region.offset ** 2)


# allow multiple values for parameters to have the same "region" in multiple places? Probably not -> use identical biomes/marker instead
@dataclasses.dataclass
class MultiNoiseRegion:
    
    def __init__(
        self,
        biome: str,
        *,
        temperature: float | tuple[float, float] = 0.0,
        humidity: float | tuple[float, float] = 0.0,
        continentalness: float | tuple[float, float] = 0.0,
        erosion: float | tuple[float, float] = 0.0,
        weirdness: float | tuple[float, float] = 0.0,
        depth: float | tuple[float, float] = 0.0,
        offset: float = 0.0,
        marker: Density = Density(0)
    ):
        # Corresponds to net.minecraft.world.level.biome.Climate$ParameterPoint
        self.biome = "minecraft:" + biome if not ":" in biome else biome
        self.temperature = temperature if isinstance(temperature, tuple) else (temperature, temperature)
        self.humidity = humidity if isinstance(humidity, tuple) else (humidity, humidity)
        self.continentalness = continentalness if isinstance(continentalness, tuple) else (continentalness, continentalness)
        self.erosion = erosion if isinstance(erosion, tuple) else (erosion, erosion)
        self.weirdness = weirdness if isinstance(weirdness, tuple) else (weirdness, weirdness)
        self.depth = depth if isinstance(depth, tuple) else (depth, depth)
        self.offset = offset
        
        self.marker = marker


def fittest_marker(multi_noise: MultiNoiseRouter, *regions: MultiNoiseRegion) -> Density:
    "Returns the marker value of the fittest region."
    fitnesses = [multi_noise.fitness(region) for region in regions]
    best_fitness = math.min(*fitnesses)
    
    if not regions:
        raise ValueError("At least one region is required")
    if len(regions) == 1:
        return regions[0].marker
    
    it = iter(zip(regions[:-1], fitnesses[:-1]))
    first = next(it)
    
    result = conditional.when(best_fitness).equals(first[1]).then(first[0].marker)
    for region, fitness in it:
        result = result.elsewhen(best_fitness).equals(fitness).then(region.marker)
    result = result.otherwise(regions[-1].marker)
    
    return caching.cache(caching.optimize(result))

# We need a function that returns how deep we are in a region