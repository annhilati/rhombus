# What do we want?

## Stats

- how many effective nodes total?
- how many nodes total (fully inlined)?
- how many nodes of which type
  - grouped by DensityFunction, DatapackResource, CodecStruct, other
- foreign references (including vanilla)
  - number of unique
  - number of uses

## Configuration (of DatapackNode classes)

#### Variant 1: Config Model

```py
class cache(MappedDensityFunction):
    id: ClassVar[str] = field("minecraft:cache", legacy_values={118: "minecraft:cache_once"})

    cfg: ClassVar[ModelConfig] = ModelConfig(
        partition = field(lambda n: False, legacy_values={
            118: lambda n: True
        })
    )
```