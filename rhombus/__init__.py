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

# Convenience when importing *
from rich import print

from rhombus._beet import beet_default

from rhombus.core.syntax import (
    install_syntax_hook as _install_syntax_hook,
    rewrite_main_if_needed as _rewrite_main_if_needed,
    warn_if_unrewritten_beet_plugin as _warn_if_unrewritten_beet_plugin,
)

_install_syntax_hook()
_warn_if_unrewritten_beet_plugin()
_rewrite_main_if_needed()
