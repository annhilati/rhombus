"""
This module provides a fluent interface for realising conditionality by
constructing nested expressions with `range_choice` and `interval_select`.
"""

from rhombus.std.conditional.fluent import *
from rhombus.std.conditional.functions import *
import rhombus.std.conditional.ast_parser as _ast_parser  # registers syntax helpers