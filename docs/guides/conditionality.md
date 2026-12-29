---
icon: lucide/diff
title: Conditionality
---

!!! warning
    When using the Beet pipeline for building, make sure that Rhombus is listed as a required plugin. This ensures that Rhombus starts and resolves the sugared syntax features before the pipeline plugins run.

    === "YAML"
        ```yaml
        require:
        - rhombus

        pipeline:
        # ...
        ```
    === "JSON"
        ```json
        {
            "require": [
                "rhombus"
            ],
            "pipeline": [
                // ...
            ]
        }
        ```