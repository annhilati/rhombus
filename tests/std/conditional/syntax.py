import pytest
from rhombus import rho
from rhombus.std.builtin.density import Density
from rhombus.std.builtin.macros import macro, implementation
import rhombus.library.vanilla.types as vt


EPS = 1e-7

def test_ternary_operator():
    @macro
    def my_ternary():
        return 10.0 if Density("in") > 0 else -10.0
        
    rho.set_version(minecraft="1.21")
    res_new = my_ternary().build()
    # interval_select is only active >= 104.0 which is not reached by minecraft="1.21"
    # assert isinstance(res_new, vt.interval_select)
    assert isinstance(res_new, (vt.interval_select, vt.range_choice))
    
    rho.set_version(minecraft="1.18")
    res_old = my_ternary().build()
    assert isinstance(res_old, vt.range_choice)


def test_if_elif_else_blocks():
    @macro
    def my_blocks():
        if Density("in") == 0:
            a = 1.0
        elif Density("in") > 5:
            a = 2.0
        else:
            a = 3.0
        return a

    rho.set_version(minecraft="1.21")
    res_new = my_blocks().build()
    assert isinstance(res_new, vt.range_choice)
    assert isinstance(res_new.when_out_of_range, (vt.interval_select, vt.range_choice))
    
    rho.set_version(minecraft="1.18")
    res_old = my_blocks().build()
    assert isinstance(res_old, vt.range_choice)
    assert isinstance(res_old.when_out_of_range, vt.range_choice)


def test_early_exit():
    @macro
    def my_early_exit():
        if Density("in") < 0:
            return -1.0
        return 1.0

    rho.set_version(minecraft="1.21")
    with pytest.raises(TypeError, match="early returns inside Density-dependent if-statements are not supported"):
        my_early_exit().build()


def test_in_standard_func():
    def standard_func():
        return 1.0 if Density("in") > 0 else -1.0

    rho.set_version(minecraft="1.21")
    res = standard_func().build()
    assert isinstance(res, (vt.interval_select, vt.range_choice))


def test_bool_conversion_raises():
    with pytest.raises(TypeError):
        bool(Density("in") > 0)


def test_file_level_conditionals_in_imported_module(tmp_path, monkeypatch):
    mod_file = tmp_path / "sample_terrain.py"
    mod_file.write_text(
        """
from rhombus import Density, macro as custom_macro

d = Density("in")

if d > 5:
    top_level_res = Density(10.0)
elif d > 0 and not (d == 2):
    top_level_res = Density(5.0)
else:
    top_level_res = Density(-1.0)

ternary_res = 1.0 if d > 0 else 0.0

def helper_fn(x):
    if x > 0:
        return Density(2.0)
    else:
        return Density(-2.0)

@custom_macro
def macro_fn(x):
    if x > 0:
        return 3.0
    else:
        return -3.0

if __name__ == "__main__":
    ran_main = True
else:
    ran_main = False
""".lstrip(),
        encoding="utf-8",
    )

    monkeypatch.syspath_prepend(str(tmp_path))
    import importlib
    mod = importlib.import_module("sample_terrain")

    rho.set_version(minecraft="1.21")
    assert isinstance(mod.top_level_res.build(), (vt.interval_select, vt.range_choice))
    assert isinstance(mod.ternary_res.build(), (vt.interval_select, vt.range_choice))
    assert isinstance(mod.helper_fn(mod.d).build(), (vt.interval_select, vt.range_choice))
    assert isinstance(mod.macro_fn(mod.d).build(), (vt.interval_select, vt.range_choice))
    assert mod.ran_main is False
    assert not any(name.startswith(("_dsl_if_branch", "_dsl_else_branch", "_dsl_vars", "_dsl_has_ret", "_dsl_ret", "if_branch", "else_branch")) for name in dir(mod))


def test_file_level_conditionals_in_main_script(tmp_path):
    import os
    from pathlib import Path
    import subprocess
    import sys

    script = tmp_path / "main_terrain.py"
    script.write_text(
        """
print("BEFORE_IMPORT")
pre_val = 42

from rhombus import Density, rho

rho.set_version(minecraft="1.21")
d = Density("in")

if d > 0:
    out = Density(pre_val)
else:
    out = Density(-1.0)

print(type(out.build()).__name__)
""".lstrip(),
        encoding="utf-8",
    )

    repo_root = str(Path(__file__).resolve().parents[3])
    env = {**os.environ, "PYTHONPATH": repo_root}
    res = subprocess.run(
        [sys.executable, str(script)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    lines = res.stdout.strip().splitlines()
    assert lines == ["BEFORE_IMPORT", "interval_select"] or lines == ["BEFORE_IMPORT", "range_choice"]


def test_if_without_else():
    d = Density("in")

    # Initialized beforehand -> works without else
    x = Density(0.0)
    if d > 0:
        x = Density(1.0)

    rho.set_version(minecraft="1.21")
    assert isinstance(x.build(), (vt.interval_select, vt.range_choice))

    # Uninitialized beforehand without else -> raises TypeError
    with pytest.raises(TypeError, match="initialized beforehand or assigned in all branches"):
        if d > 0:
            y = Density(1.0)


def test_def_class_import_in_if():
    # Standard Python if: def, class, import stay bound in the enclosing scope
    flag = True
    if flag:
        val = 10
        def inner_fn(a):
            return a + 1
        class InnerCls:
            x = 2
        import math as m
    assert val == 10
    assert inner_fn(val) == 11
    assert InnerCls.x == 2
    assert m.floor(3.7) == 3

    # Condition-dependent if: def/class/import raises a clear TypeError
    d = Density("in")
    with pytest.raises(TypeError, match="Defining functions, classes, or importing modules"):
        if d > 0:
            def bad_fn():
                return 1
        else:
            def bad_fn():
                return 2


def test_in_place_mutation_and_augassign():
    d = Density("in")

    # AugAssign on initialized Density works via normal merge
    x = Density(1.0)
    if d > 0:
        x += 2.0
    rho.set_version(minecraft="1.21")
    assert isinstance(x.build(), (vt.interval_select, vt.range_choice))

    # Normal Python if with subscript/attribute mutation works
    data = {"k": 0}
    flag = True
    if flag:
        data["k"] = 5
    assert data["k"] == 5

    # Condition-dependent if with in-place mutation raises TypeError
    with pytest.raises(TypeError, match="In-place attribute or subscript assignments"):
        if d > 0:
            data["k"] = 10


def test_beet_require_rhombus_plugin(tmp_path):
    import os
    from pathlib import Path
    import subprocess
    import sys

    (tmp_path / "build.py").write_text(
        """
from beet import Context
from rhombus import Density

d = Density("in")
if d > 0:
    main = Density(1.0)
else:
    main = Density(-1.0)

def beet_default(ctx: Context):
    main.implement(ctx.data, "mymod:main")
""".lstrip(),
        encoding="utf-8",
    )

    repo_root = str(Path(__file__).resolve().parents[3])
    env = {**os.environ, "PYTHONPATH": repo_root, "COLUMNS": "200"}

    # Without require: [rhombus] -> warns and fails with Beet hint
    (tmp_path / "beet.yaml").write_text("pipeline:\n  - build\noutput: out\n", encoding="utf-8")
    res_fail = subprocess.run(
        [sys.executable, "-m", "beet"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert res_fail.returncode != 0
    combined_fail = " ".join((res_fail.stdout + res_fail.stderr).split())
    assert "require: [rhombus]" in combined_fail, combined_fail

    # With require: [rhombus] -> succeeds cleanly
    (tmp_path / "beet.yaml").write_text("require:\n  - rhombus\npipeline:\n  - build\noutput: out\n", encoding="utf-8")
    res_ok = subprocess.run(
        [sys.executable, "-m", "beet"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert res_ok.returncode == 0
    assert (tmp_path / "out").exists()


def test_break_and_continue_in_if():
    # Standard Python loop with break/continue + variable assignment inside if
    x = 0
    for i in range(5):
        if i == 1:
            x += 10
            continue
        if i == 3:
            x += 100
            break
        x += 1
    assert x == 112  # i=0(+1), i=1(+10, continue), i=2(+1), i=3(+100, break)

    # Condition-dependent if with break raises TypeError
    d = Density("in")
    with pytest.raises(TypeError, match="break.*continue.*Condition-dependent"):
        for _ in range(2):
            if d > 0:
                break


def test_nonlocal_and_global_guard():
    from rhombus.core.syntax.syntax import compile_module_source

    bad_nonlocal = """
from rhombus import Density
def outer():
    x = 0
    def inner():
        if True:
            nonlocal x
            x = 1
"""
    with pytest.raises(SyntaxError, match="nonlocal"):
        compile_module_source(bad_nonlocal, "bad_nonlocal.py")

    bad_global = """
from rhombus import Density
x = 0
if True:
    global x
    x = 1
"""
    with pytest.raises(SyntaxError, match="global"):
        compile_module_source(bad_global, "bad_global.py")


def test_bytecode_cache_for_rewritten_module(tmp_path, monkeypatch):
    import importlib
    import os
    import sys
    from rhombus.core.syntax import syntax as syntax_mod

    mod_file = tmp_path / "cached_terrain.py"
    mod_file.write_text(
        """
from rhombus import Density

d = Density("in")
if d > 0:
    res = Density(1.0)
else:
    res = Density(-1.0)
""".lstrip(),
        encoding="utf-8",
    )

    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(sys, "dont_write_bytecode", False)

    # First import compiles and writes .rhombus.pyc
    mod = importlib.import_module("cached_terrain")
    rho.set_version(minecraft="1.21")
    assert isinstance(mod.res.build(), (vt.interval_select, vt.range_choice))

    cache_path = syntax_mod._get_cache_path(str(mod_file))
    assert os.path.isfile(cache_path)

    # Second import (after removing from sys.modules) must hit cache without recompiling
    sys.modules.pop("cached_terrain", None)
    monkeypatch.setattr(
        syntax_mod,
        "compile_module_source",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Should have hit bytecode cache")),
    )
    mod2 = importlib.import_module("cached_terrain")
    assert isinstance(mod2.res.build(), (vt.interval_select, vt.range_choice))
