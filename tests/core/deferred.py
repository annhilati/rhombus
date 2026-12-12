from rhombus.core.deferred import Deferred

def test_defer_parametrization():

    def typed_func() -> int:
        return 42

    node = Deferred.fabricate(typed_func)
    assert node.return_type is int
    assert getattr(node, "__orig_class__", None) == Deferred[int]
    assert node.build() == 42

    def untyped_func():
        return "hello"

    untyped_node = Deferred.fabricate(untyped_func)
    assert untyped_node.build() == "hello"


def test_deferred_cache_key():
    calls = 0

    def compute() -> int:
        nonlocal calls
        calls += 1
        return calls

    node = Deferred.fabricate(compute)
    assert node.build(cache_key="v1") == 1
    assert node.build(cache_key="v1") == 1
    assert node.build(cache_key="v2") == 2
    assert calls == 2

    # Without cache_key, plain Deferred does not serve stale cached results
    assert node.build() == 3
    assert node.build() == 4


def test_lazy_dispatcher_explicit_env():
    from rhombus.core.deferred import LazyDispatcher, register_implementation
    from rhombus.core.environment import RhombusEnvironment

    def versioned():
        register_implementation(lambda: "old", until=("my_ext", "2.0"))
        register_implementation(lambda: "new", since=("my_ext", "2.0"))

    dispatcher = LazyDispatcher(versioned)
    node = dispatcher()

    env = RhombusEnvironment()
    env.versions["my_ext"] = (1, 0)
    assert node.build(env=env) == "old"

    env.versions["my_ext"] = (2, 0)
    assert node.build(env=env) == "new"
