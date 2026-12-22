import pytest

from opskit.cli import parse_overrides


def test_parse_overrides():
    assert parse_overrides(["disk.warn=70", "disk.crit=85"]) == {
        "disk": {"warn": 70.0, "crit": 85.0}
    }


@pytest.mark.parametrize("bad", ["disk=70", "nope.warn=1", "disk.warn=abc", "disk.max=5"])
def test_parse_overrides_rejects(bad):
    with pytest.raises(ValueError):
        parse_overrides([bad])
