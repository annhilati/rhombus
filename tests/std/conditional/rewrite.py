import asyncio
from textwrap import dedent

import pytest

from rhombus import Density, math, rho
from rhombus.core import syntax
from rhombus.std.conditional.ast_parser import transform_conditional_ast


def rewritten(source, **values):
    source = "from rhombus import *\n" + dedent(source)
    scope = syntax.get_syntax_helpers() | values
    code = syntax.compile_module_source(source, "<conditional>")
    assert code is not None
    exec(code, scope)  # noqa: S102 - the source comes from the test cases below
    return scope


def test_comparison_order_and_short_circuit():
    calls = []

    def record(n):
        calls.append(n)
        return n

    scope = rewritten(
        """
        first = record(0) < record(1) < record(2) <= record(3)
        second = record(4) < record(5) > record(6) < record(7)
        """,
        record=record,
    )
    assert scope["first"] is True
    assert scope["second"] is False
    assert calls == list(range(7))


def test_density_chain_reuses_the_middle_operand():
    scope = rewritten(
        """
        values = iter([Density("demo:x"), 42])
        result = 1 if 0 < next(values) < 3 else 0
        """
    )
    assert next(scope["values"]) == 42
    assert scope["result"].as_dict()["input"] == "demo:x"


def test_nan_negation_preserves_python_and_density_types():
    scope = rewritten(
        """
        missing = float("nan") is not NaN
        present = 1 is not NaN
        result = 1 if Density("demo:x") is not NaN else 0
        """
    )
    assert scope["missing"] is False
    assert scope["present"] is True
    assert isinstance(scope["result"], Density)
    assert scope["result"].as_dict()


@pytest.mark.parametrize(
    ("operator", "flag", "constant"),
    [("and", True, None), ("and", False, 5), ("or", False, None), ("or", True, 3)],
)
def test_mixed_conditions(operator, flag, constant):
    scope = rewritten(
        f"""
        condition = Density("demo:x") > 0
        actual = 3 if condition {operator} flag else 5
        expected = 3 if condition else 5
        """,
        flag=flag,
    )
    if constant is None:
        assert scope["actual"].as_dict() == scope["expected"].as_dict()
    else:
        assert scope["actual"] == constant


def test_async_body_keeps_await_in_its_original_scope():
    scope = rewritten(
        """
        async def answer():
            return 42

        async def choose(fn):
            if fn:
                return await fn()
            return 0
        """
    )
    assert asyncio.run(scope["choose"](scope["answer"])) == 42
    assert asyncio.run(scope["choose"](None)) == 0


def test_context_wraps_direct_returns_and_assignments():
    class Wrapper:
        def wrap_density(self, value):
            return value + 1

    scope = rewritten(
        """
        def example():
            with wrapper:
                return 1

        with wrapper:
            answer = example()
        """,
        wrapper=Wrapper(),
    )
    assert scope["answer"] == 3


def test_rewrite_keeps_closure_cells_and_existing_defaults():
    defaults = iter([2, 99])

    def original(step=next(defaults)):  # noqa: B008 - detect duplicate evaluation
        nonlocal total
        total += step
        return total if total else 0

    rewritten_fn = transform_conditional_ast(original)
    total = 4
    assert rewritten_fn() == 6
    assert total == 6
    assert next(defaults) == 99
    assert rewritten_fn.__globals__ is original.__globals__


def test_arcsin_can_use_a_later_macro(monkeypatch):
    monkeypatch.setitem(rho.versions, "datapack", (125, 1))
    assert math.arcsin(0.5).as_dict()
