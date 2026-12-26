---
icon: lucide/diff
title: Conditionality
---

## Combining comparisons

Inside a synchronous macro, you can combine a density comparison with a Python
flag. In this example, disabling the flag always produces zero. Enabling it
selects one for inputs between zero and three.

```python
from rhombus import AnyDensity, macro

@macro
def band(value: AnyDensity, enabled: bool = True):
    return 1 if 0 < value < 3 and enabled else 0
```

Chained comparisons evaluate each operand once. Python conditions short-circuit
as usual. A density condition depends on the world position, so both branches
must be available when Rhombus builds the expression.

Functions declared with `async def` keep native Python control flow. To build
a density condition from an async function, call a synchronous macro such as
`band` after awaiting your inputs.
