import dataclasses

from rhombus.core.node import transform

from . import models
from .models import MaterialRule, MaterialCondition
from .material import Material


class _Marker(MaterialRule):
    pass

_MARKER = _Marker()


@dataclasses.dataclass
class Condition:

    AST: MaterialRule

    # def __init__(self, v: Condition | MaterialRule | MaterialCondition):
    #     if isinstance(v, Condition):
    #         self.AST = v.AST
    #     elif isinstance(v, MaterialCondition):
    #         self.AST = models.condition(if_true=v, then_run=_MARKER)
    #     elif isinstance(v, MaterialRule):
    #         self.AST = v
    #     else:
    #         raise TypeError


    def then(self, material: Material | str) -> Material:
        raise NotImplementedError


    def then_cond(self, cond: Condition) -> Condition:
        "Check another condition"
        ...


    # def __and__(self, other):
    #     if not isinstance(other, Condition):
    #         raise TypeError
    #     return Condition(models.condition(
    #         if_true=self.AST,
    #         then_run=models.condition(
    #             if_true=other.AST,
    #             then_run=_MARKER
    #         )
    #     ))

    # def __or__(self, other):
    #     if not isinstance(other, Condition):
    #         raise TypeError
    #     if isinstance(self.AST, models.sequence):
    #         if isinstance(other.AST, models.sequence):
    #             return Condition(models.sequence([
    #                 *self.AST.sequence,
    #                 *other.AST.sequence
    #             ]))
    #         return Condition(models.sequence([
    #             *self.AST.sequence,
    #             other.AST
    #         ]))
    #     if isinstance(other.AST, models.sequence):
    #         return Condition(models.sequence([
    #             *other.AST.sequence,
    #             self.AST
    #         ]))
    #     return Condition(models.sequence([
    #         self.AST,
    #         other.AST
    #     ]))

    # def __not__(self):
    #     ...


@dataclasses.dataclass
class SimpleCondition(Condition):

    condition: MaterialCondition

    def then(self, material: Material | str) -> Material:
        material = Material(material)
        # transform(self.AST, lambda node: material.AST if node is _MARKER else node)
        return Material(
            models.condition(if_true=self.condition, then_run=material.AST)
        )


@dataclasses.dataclass
class AndCondition(Condition):

    conditions: list[Condition]

    def then(self, material: Material | str) -> Material:
        material = Material(material)
        it = iter(reversed(self.conditions))
        out = models.condition(if_true=next(it), then_run=material.AST)
        while it:
            out = models.condition(if_true=next(it), then_run=out)
        return Material(out)



@dataclasses.dataclass
class OrCondition(Condition):

    conditions: list[Condition]

    def then(self, material: Material | str) -> Material:
        material = Material(material)
        return Material(models.sequence([models.condition(if_true=c, then_run=material.AST) for c in self.conditions]))


@dataclasses.dataclass
class NotCondition(Condition):

    condition: Condition


def OR(c1: Condition, c2: Condition) -> Condition:
    return c1 | c2

def AND(c1: Condition, c2: Condition) -> Condition:
    return c1 & c2

def NOT(c: Condition) -> Condition:
    return ~ c