---
icon: lucide/play
title: Quickstart
---

### 1. Installation

Rhombus is present on the Python Package Index PyPI and can be installed via various package managers.

!!! info
    While Rhombus is still only available as preview versions, many package managers require you to set a flag that allows to install them. Otherwise, an error will be returned.

=== ":simple-python: pip"

    ```sh
    pip install --pre rhombus
    ```
    or to install the latest commit version from GitHub
    ```sh
    pip install git+https://github.com/annhilati/rhombus.git
    ```

=== ":simple-uv: uv"

    ```sh
    uv pip install --pre rhombus
    ```
    or to install the latest commit version from GitHub
    ```sh
    uv pip install git+https://github.com/annhilati/rhombus.git
    ```

### 2. Define your first Density Function

In an arbitrary Python file, import the `rhombus` module and use the `Density` type to define constants and do math with them.

```python
from rhombus import Density

df1 = Density(1)
df2 = Density(2)

df = (df1 + df2) / Density(3)
```

Use the `as_dict()` method to see the JSON structure of the density function.

```
print(df.as_dict())
```
```python title="Output"
{'type': 'minecraft:div', 'left': {'type': 'minecraft:add', 'left': 1.0, 'right': 2.0}, 'right': 3.0}
```