from rhombus.core.abstract import RhombusASTNode

def test_defer_parametrization():

    def typed_func() -> int:
        return 42

    node = RhombusASTNode.defer(typed_func)
    assert node.return_type is int
    assert getattr(node, "__orig_class__", None) == RhombusASTNode[int]
    assert node.build() == 42

    def untyped_func():
        return "hello"

    untyped_node = RhombusASTNode.defer(untyped_func)
    assert untyped_node.build() == "hello"
