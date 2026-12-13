"""The Python SDK for Minecraft Terrain Generation - Especially Density Functions and Material Rules.

[Documentation](https://annhilati.github.io/rhombus) •
[GitHub](https://github.com/annhilati/rhombus)

It is recommended to import `*` from this module and from other module only
specific symbols to be able to make the most of the DSL experience. Note
that some builtin symbols from Python might be overwritten. To get them
back, you can import from `builtins` like with this idiom:

```
from rhombus import *
from builtins import abs as python_abs
```
"""

from rhombus._prelude import *

from rhombus.runtime import rho

from rhombus.library import vanilla as _vanilla
rho.require({_vanilla: ...})


# Convenience when importing *
from rich import print
from rich.traceback import install as _install
_install(width=120, show_locals=True)


import warnings as _warnings
from rich.markup import escape as _escape

def _warn(message, category, filename, lineno, file=None, line=None):
    print(f"[bold #dc9650]Rhombus Warning\n╰─×[/] {_escape(str(message))}\n")

_warnings.showwarning = _warn

from rhombus.core.syntax import install_syntax_hook as _install_syntax_hook, rewrite_main_if_needed as _rewrite_main_if_needed
_install_syntax_hook()
_rewrite_main_if_needed()
