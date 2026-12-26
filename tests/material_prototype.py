from rhombus_material import Material, SimpleCondition, t


def test_empty_sequence_and_repeated_append():
    rules = Material()
    assert rules.as_dict()["sequence"] == []
    rules.append(Material("stone"))
    prior = rules.build()
    rules.append(Material.block("dirt"))
    rules.append(Material("demo:sand"))
    assert [rule["result_state"]["id"] for rule in rules.as_dict()["sequence"]] == [
        "minecraft:stone",
        "minecraft:dirt",
        "demo:sand",
    ]
    assert len(prior.sequence) == 1


def test_append_to_single_rule_preserves_shared_input():
    original = Material("stone")
    copy = Material(original)
    copy.append(Material("dirt"))
    copy.append(Material("sand"))
    assert len(copy.as_dict()["sequence"]) == 3
    assert original.as_dict()["type"] == "minecraft:block"


def test_condition_accepts_block_name():
    rule = SimpleCondition(t.hole()).then("stone")
    assert rule.as_dict()["then_run"] == Material.block("stone").as_dict()
