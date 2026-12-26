import beet
import pytest
from beet.contrib.worldgen import WorldgenNoise

from rhombus import Noise, rho
from rhombus.library.vanilla import types as vt


@pytest.fixture(autouse=True)
def modern_format(monkeypatch):
    monkeypatch.setitem(rho.versions, "datapack", (125, 1))


def test_noise_config_can_be_sampled():
    config = Noise.from_dict(
        {"base_octave": -5, "octave_count": 3, "normalize": "legacy"}
    )
    assert isinstance(config, Noise)
    assert config.amplitudes == [1, 1, 1]
    assert config.as_dict()["normalize"] == "legacy"
    assert config.sample().as_dict()["noise"] == config.build().identifier


def test_noise_from_pack_can_keep_or_drop_the_identifier():
    pack = beet.DataPack()
    assert Noise.from_datapack(pack, "test") is None
    original = Noise(-3, [0.25, 0, 1], 0.75, False)
    pack["minecraft:test"] = WorldgenNoise(original.as_dict())
    config = Noise.from_datapack(pack, "test")
    assert config.is_named
    assert config.sample().as_dict()["noise"] == "minecraft:test"
    assert config.as_dict() == original.as_dict()
    assert Noise.from_datapack(pack, "test", keep_identifier=False) == original


def test_legacy_config_and_version_specific_requirements():
    modern = vt.NoiseDefinition(base_octave=-3)
    assert "amplitude_modifiers" not in modern.serialize_toplevel()
    rho.set_version(datapack=112)
    with pytest.raises(ValueError, match="amplitude_modifiers"):
        modern.serialize_toplevel()
    data = {"firstOctave": -3, "amplitudes": [0.25, 0, 1]}
    assert Noise.from_dict(data).as_dict() == data


def test_required_operands_checked_on_export():
    with pytest.raises(ValueError, match="right"):
        vt.add(1).serialize_toplevel()
    assert Noise.refer("external").sample().as_dict()["noise"] == "minecraft:external"


def test_invalid_boolean_does_not_become_true():
    with pytest.raises(ValueError, match="false"):
        Noise.from_dict({"base_octave": -3, "normalize": "false"})
