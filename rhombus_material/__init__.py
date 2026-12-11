from rhombus_material.condition import Condition
from rhombus_material.material import Material
from rhombus_material import models as t



if __name__ == "__main__":
    from rhombus import print
    print((Condition(t.temperature()) & Condition(t.above_preliminary_surface())).then("minecraft:block").as_dict())