## Syntax

### Variant 1

```py
floor = block("minecraft:bedrock") if vertical_gradient(
    false_at_and_above=VerticalAnchor.Above_bottom(5),
    true_at_and_below=VerticalAnchor.Above_bottom(0),
    key="minecraft:bedrock_floor"
) else pass

m = Material()

m.run(floor)
m.run("minecraft:overworld/copper_ore_vein")
m.run("minecraft:overworld/iron_ore_vein")

if above_preliminary_surface(): # except material conditions
    m.run("minecraft:overworld/surface")

m.run("minecraft:overworld/underground")

if False:
    m.run(badlands()) # badlands is to specific and not a method of MaterialBuilder

m.run(block("minecraft:stone"))
```