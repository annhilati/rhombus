"""Symbolic control-flow rewriting and runtime protocols."""

# Enabling special behaviour for if/elif/else and with statements as Python wouldn't
# allow it on its own is maintained by Annhilati with the help of a Google Gemini language model. 

__all__ = [
    "SymbolicCondition",
    "SymbolicContext",
    "RUNTIME_SYMBOL",
    "SymbolicRuntime",
    "DEFAULT_RUNTIME",
    "ConditionalTransformer",
    "transform_ast",
    "compile_module_source",
    "install_syntax_hook",
    "rewrite_main_if_needed",
    "warn_if_unrewritten_beet_plugin",
]

from rhombus.core.syntax.protocols import SymbolicCondition, SymbolicContext
from rhombus.core.syntax.runtime import DEFAULT_RUNTIME, RUNTIME_SYMBOL, SymbolicRuntime
from rhombus.core.syntax.transformer import ConditionalTransformer, transform_ast
from rhombus.core.syntax.loader import (
    compile_module_source,
    install_syntax_hook,
    rewrite_main_if_needed,
    warn_if_unrewritten_beet_plugin,
)
