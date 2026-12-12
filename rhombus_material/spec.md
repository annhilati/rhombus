## Syntax

### Variant 1

```py
m = Material()
with m:
    m.run("minecraft:bedrock_floor")
    m.run("minecraft:overworld/copper_ore_vein")
    m.run("minecraft:overworld/iron_ore_vein")

    if above_preliminary_surface(): # except material conditions
        m.run("minecraft:overworld/surface")

    m.run("minecraft:overworld/underground")

    if False:
        badlands(m) # badlands is to specific and not a method of MaterialBuilder

    m.block("minecraft:stone")
```

- `.run()` can also take `Material` arguments

<!-- - Problem: conditions need to be attributes of MaterialBuilder -> hardcoded -->