from typing import Any, Callable
import dataclasses
import types

from rhombus.core.syntax import SymbolicCondition
from .types import material_rule_types
from .types import material_condition_types
from .types.material_rule_types import MaterialCondition
from .material import AnyMaterial, Material


@dataclasses.dataclass
class Condition(SymbolicCondition):

    def __sym_if__(self, true_val: Any, false_val: Any) -> Any:
        if false_val is ...:
            return self.then(true_val)
        return Material(
            material_rule_types.sequence([self.then(true_val).build(), (~self).then(false_val).build()])
        )

    def __sym_and__(self, other_fn: Callable[[], Any]) -> Any:
        return self & other_fn()

    def __sym_or__(self, other_fn: Callable[[], Any]) -> Any:
        return self | other_fn()

    def __sym_not__(self) -> Any:
        return ~self

    def __bool__(self) -> bool:
        raise TypeError(
            "A Material Condition cannot be evaluated as a Python boolean directly. "
            "Use it inside a rewritten 'if' / ternary expression or via '.then(...)'."
        )

    def __sym_if_block__(
        self,
        true_fn: Callable[..., Any],
        false_fn: Callable[..., Any],
        *args: Any,
        has_mutation: bool = False,
        cont_fn: Callable[..., Any] | None = None,
    ) -> tuple[tuple[Any, ...], str | None, Any]:
        if has_mutation:
            raise TypeError(
                "In-place attribute or subscript assignments inside a Condition-dependent 'if' statement are not supported."
            )

        true_rules, (t_vals, t_flow, t_ret) = Material._capture_scope(lambda: true_fn(*args))
        false_rules, (f_vals, f_flow, f_ret) = Material._capture_scope(lambda: false_fn(*args))

        if t_flow in ("break", "continue") or f_flow in ("break", "continue"):
            raise TypeError(
                "'break' and 'continue' inside Condition-dependent 'if' statements are not supported."
            )

        def _group_by_target(entries: list[tuple[Material, Any]]) -> dict[int, tuple[Material, list[Any]]]:
            grouped: dict[int, tuple[Material, list[Any]]] = {}
            for target, rule in entries:
                tid = id(target)
                if tid not in grouped:
                    grouped[tid] = (target, [])
                grouped[tid][1].append(rule)
            return grouped

        for target, target_rules in _group_by_target(true_rules).values():
            inner_true = target_rules[0] if len(target_rules) == 1 else material_rule_types.sequence(target_rules)
            target.run(self.then(inner_true))

        for target, target_rules in _group_by_target(false_rules).values():
            inner_false = target_rules[0] if len(target_rules) == 1 else material_rule_types.sequence(target_rules)
            target.run((~self).then(inner_false))

        if t_flow == "return" and f_flow == "return":
            return t_vals, "return", self.__sym_if__(t_ret, f_ret)

        if t_flow == "return" or f_flow == "return":
            if cont_fn is not None:
                non_returning_vals = f_vals if t_flow == "return" else t_vals
                c_vals, c_flow, c_ret = cont_fn(*non_returning_vals)
                if c_flow == "return":
                    merged_ret = (
                        self.__sym_if__(t_ret, c_ret)
                        if t_flow == "return"
                        else self.__sym_if__(c_ret, f_ret)
                    )
                    return c_vals, "return", merged_ret
            raise TypeError(
                "Early returns inside Condition-dependent if-statements require all branches (including any following continuation) to return a value."
            )

        merged_vars = []
        for t, f in zip(t_vals, f_vals):
            if t is f:
                merged_vars.append(t)
            elif isinstance(t, (types.FunctionType, type, types.ModuleType)) or isinstance(
                f, (types.FunctionType, type, types.ModuleType)
            ):
                raise TypeError(
                    "Defining functions, classes, or importing modules inside a Condition-dependent 'if' statement is not supported."
                )
            elif t is None or f is None:
                raise TypeError(
                    "Variables assigned inside a Condition-dependent 'if' statement must either be initialized beforehand or assigned in all branches (including 'else')."
                )
            else:
                merged_vars.append(self.__sym_if__(t, f))

        merged_tuple = tuple(merged_vars)
        if cont_fn is not None:
            return cont_fn(*merged_tuple)
        return merged_tuple, None, None

    def then(self, material: AnyMaterial) -> Material:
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
            material_rule_types.condition(if_true=self.condition, then_run=material.AST)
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
        return Material(material_rule_types.sequence([c.then(material).AST for c in self.conditions]))


@dataclasses.dataclass
class NotCondition(Condition):

    condition: Condition
    
    def then(self, material: Material | str) -> Material:
        material = Material(material)

        match self.condition:
            case SimpleCondition(c):
                inner = c.invert if isinstance(c, material_condition_types.Not) else material_condition_types.Not(c)
                return Material(material_rule_types.condition(if_true=inner, then_run=material.AST))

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