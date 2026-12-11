#### And

Can be realized with nested `condition` material rules:

```py
if condition1 and condition2:
    return ...
```

should be equivalent to

```py
condition(
    if_true=condition1,
    then_run=condition(
        if_true=condition2,
        then_run=...
    )
)
```

#### Or

Can be realized with multiple entries in a `sequence` material condition:

```py
if condition1 or condition2:
    return ...
```

should be equivalent to

```py
sequence([
    condition(
        if_true=condition1,
        then_run=...
    ),
    condition(
        if_true=condition2,
        then_run=...
    )
])
```