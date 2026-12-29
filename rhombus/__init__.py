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

rho.require({vanilla: ...})


# Convenience when importing *
from rich import print
from rich.traceback import install as _install
from rhombus.core import syntax as _syntax_mod
from rhombus.std.conditional import ast_parser as _ast_parser_mod
_install(width=120, show_locals=True, suppress=[_syntax_mod, _ast_parser_mod])


import sys as _sys
import warnings as _warnings
from rich.markup import escape as _escape

def _warn(message, category, filename, lineno, file=None, line=None):
    encoding = getattr(_sys.stdout, "encoding", None) or "utf-8"
    prefix = "╰─×"
    msg_text = str(message)
    try:
        prefix.encode(encoding)
        msg_text.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        prefix = "\\-x"
        msg_text = msg_text.encode(encoding, errors="replace").decode(encoding, errors="replace")
    print(f"[bold #dc9650]Rhombus Warning\n{prefix}[/] {_escape(msg_text)}\n")

_warnings.showwarning = _warn

from rhombus._beet import beet_default

from rhombus.core.syntax.syntax import (
    install_syntax_hook as _install_syntax_hook,
    rewrite_main_if_needed as _rewrite_main_if_needed,
    warn_if_unrewritten_beet_plugin as _warn_if_unrewritten_beet_plugin,
)

_install_syntax_hook()
_warn_if_unrewritten_beet_plugin()
_rewrite_main_if_needed()
