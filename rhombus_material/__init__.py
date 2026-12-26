"""Experimental surface rules for source checkouts. Excluded from the rhombus wheel."""

from rhombus_material.condition import Condition, SimpleCondition
from rhombus_material.material import Material
from rhombus_material import models as t



if __name__ == "__main__":
    from rhombus import print
    print((~(SimpleCondition(t.temperature()) & SimpleCondition(t.above_preliminary_surface()))).then("minecraft:block").as_dict())