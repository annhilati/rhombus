import dataclasses

from . import models
from .models import MaterialCondition
from .material import Material


@dataclasses.dataclass
class Condition:

    def then(self, material: Material | str) -> Material:
        raise NotImplementedError


    def then_cond(self, cond: Condition) -> Condition:
        "Check another condition"
        ...


    def __and__(self, other):
        if not isinstance(other, Condition):
            raise TypeError
        return AndCondition([self, other])
    
    def __or__(self, other):
        if not isinstance(other, Condition):
            raise TypeError
        return OrCondition([self, other])
    
    def __invert__(self):
        if isinstance(self, NotCondition):
            return self.condition
        return NotCondition(self)



@dataclasses.dataclass
class SimpleCondition(Condition):

    condition: MaterialCondition

    def then(self, material: Material | str) -> Material:
        material = Material(material)
        return Material(
            models.condition(if_true=self.condition, then_run=material.AST)
        )


@dataclasses.dataclass
class AndCondition(Condition):

    conditions: list[Condition]

    def then(self, material: Material | str) -> Material:
        out = Material(material)
        for cond in reversed(self.conditions):
            out = cond.then(out)
        return out



@dataclasses.dataclass
class OrCondition(Condition):

    conditions: list[Condition]

    def then(self, material: Material | str) -> Material:
        material = Material(material)
        return Material(models.sequence([c.then(material).AST for c in self.conditions]))


@dataclasses.dataclass
class NotCondition(Condition):

    condition: Condition
    
    def then(self, material: Material | str) -> Material:
        material = Material(material)

        match self.condition:
            case SimpleCondition(c):
                inner = c.invert if isinstance(c, models.Not) else models.Not(c)
                return Material(models.condition(if_true=inner, then_run=material.AST))

            case NotCondition(inner_cond):
                return inner_cond.then(material)

            case AndCondition(conds):
                # ¬(A ∧ B) == (¬A) ∨ (¬B)
                return OrCondition([NotCondition(c) for c in conds]).then(material)

            case OrCondition(conds):
                # ¬(A ∨ B) == (¬A) ∧ (¬B)
                return AndCondition([NotCondition(c) for c in conds]).then(material)

            case _:
                raise TypeError(f"Cannot invert condition of type {type(self.condition).__name__}")


def OR(c1: Condition, c2: Condition) -> Condition:
    return c1 | c2

def AND(c1: Condition, c2: Condition) -> Condition:
    return c1 & c2

def NOT(c: Condition) -> Condition:
    return ~ c