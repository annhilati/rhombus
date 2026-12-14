from beet import Context


def beet_default(ctx: Context) -> None:
    # The plugin currently does not need to do anything specific,
    # but it initializes Rhombus and rewrites modules to allow syntactic sugar
    ...