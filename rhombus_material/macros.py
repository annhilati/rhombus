from typing import Optional
import uuid

from rhombus.core.utils import JSONDict
from rhombus.library.vanilla.density_function_types import VerticalAnchor  # re-export

from rhombus_material.types import rules, conditions
from rhombus_material.material import Material
from rhombus_material.condition import Condition, SimpleCondition
from rhombus_material.dec import macro


# TODO: Do we even need a decorator here? We lowkey can also resolve manually. But check regarding laziness
@macro
def block(id: str, properties: JSONDict = {}):
    id = "minecraft:" + id if not ":" in id else id
    return Material(rules.block(rules.BlockState(id, properties or None)))

@macro
def badlands():
    return Material(rules.badlands())

def vertical_gradient(true_at_and_below: VerticalAnchor, false_at_and_above: VerticalAnchor, key: str = ...) -> Condition:
    key = key if key is not ... else str(uuid.uuid4()).replace("-", "")
    return SimpleCondition(conditions.vertical_gradient(
        true_at_and_below=true_at_and_below,
        false_at_and_above=false_at_and_above,
        random_name=key
    ))

def above_preliminary_surface():
    return SimpleCondition(conditions.above_preliminary_surface())