from rhombus.core.deferred import Deferred

def test_defer_parametrization():

    def typed_func() -> int:
        return 42

    node = Deferred.defer(typed_func)
    assert node.return_type is int
    assert getattr(node, "__orig_class__", None) == Deferred[int]
    assert node.build() == 42

    def untyped_func():
        return "hello"

    untyped_node = Deferred.defer(untyped_func)
    assert untyped_node.build() == "hello"
