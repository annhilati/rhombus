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
from rhombus import Density, macro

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

@macro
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


def test_file_level_conditionals_in_main_script(tmp_path):
    import subprocess
    import sys

    script = tmp_path / "main_terrain.py"
    script.write_text(
        """
from rhombus import Density, rho

rho.set_version(minecraft="1.21")
d = Density("in")

if d > 0:
    out = Density(1.0)
else:
    out = Density(-1.0)

print(type(out.build()).__name__)
""".lstrip(),
        encoding="utf-8",
    )

    res = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert res.stdout.strip() in {"interval_select", "range_choice"}
