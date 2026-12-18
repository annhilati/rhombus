---
icon: lucide/folder-open-dot
title: Use Rhombus in Datapack Projects
---

# Use Rhombus in Datapack Projects

In this article, we will show a few ways to integrate Rhombus into your datapack projects.

!!! note
    For now, we'll skip over everything related to versioning. If your project is based on an older version,
    or if you want to support multiple versions, be sure to read about [Versioning](../guides/versioning.md) too before you get started.

In Rhombus, all ressources that somehow represent datapack files inherit from the `RhombusObject` class, which declares a `.build()` method
and provides the `.compile()` and `.implement()` methods.

## With Beet

!!! info "See the [Beet documentation](https://mcbeet.dev)"
    Beet is a datapack and resourcepack processing framework that facilitates a lot of file handling.
    While absolutely not needed, it is recommended to use it, especially with Rhombus,
    since that only generates data and has nothing to do with the structure of datapacks.

Use the `.implement()` method to directly inject all files required by a `RhombusObject` like `Density` into a Beet datapack.

In a Beet plugin it could look like this:

```python
from rhombus import Density
from beet import Context

df = Density(5)

def beet_default(ctx: Context):

    df.implement(ctx.data, identifier="my_pack:density")
```


## Without Beet

Instead of implementing into a Beet datapack, file data can also be produced and processed manually.

Use the `.compile()` method to build the datapack files from a `RhombusObject` like `Density`.

```python
from rhombus import Density

df = Density(5) + Density(2)

print(df.compile("my_pack:density"))
```

```python title="Output"
{('my_pack:density', WorldgenDensityFunction({'type': 'minecraft:add', 'left': 5.0, 'right': 2.0}))}
```

The returned object has the type `set[tuple[str, BeetFile]]`. `BeetFile` is a protocol once again built on Beet,
however it's data can be accessed without the Beet pipeline.

```python
from rhombus import Density

df = Density(5) + Density(2)

files = df.compile("my_pack:density")

for identifier, file in files:
    file_data = file.data # normally this is a dictionary, as datapack files are JSON,
                          # however number-literal density functions or
                          # datapack files from mods might have different types
    
    scope = file.scope # this is essentially the registry path which the files belongs to
                       # for example, for WorldgenDensityFunction this is (worldgen, density_function)
                       # the scope attribute has the type tuple[str, ...] | Mapping[int, tuple[str, ...]]

    print(identifier, file_data, scope)
```

```python title="Output"
my_pack:density
{'type': 'minecraft:add', 'left': 5.0, 'right': 2.0}
('worldgen', 'density_function')
```

With these three pieces of information you should be able to piece a datapack together manually.