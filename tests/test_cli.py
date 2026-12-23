import os

import pytest

from opskit.cli import parse_overrides
from opskit.transport import ssh_command


def test_parse_overrides():
    assert parse_overrides(["disk.warn=70", "disk.crit=85"]) == {
        "disk": {"warn": 70.0, "crit": 85.0}
    }


@pytest.mark.parametrize("bad", ["disk=70", "nope.warn=1", "disk.warn=abc", "disk.max=5"])
def test_parse_overrides_rejects(bad):
    with pytest.raises(ValueError):
        parse_overrides([bad])


def test_ssh_command_argv():
    argv = ssh_command(
        "node01",
        user="opskit",
        port=2222,
        ssh_config="~/lab/ssh/config",
        options=["StrictHostKeyChecking=accept-new"],
    )
    assert argv == [
        "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
        "-F", os.path.expanduser("~/lab/ssh/config"),
        "-l", "opskit", "-p", "2222",
        "-o", "StrictHostKeyChecking=accept-new",
        "node01", "bash", "-s",
    ]  # fmt: skip


def test_ssh_command_minimal():
    assert ssh_command("web01") == [
        "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "web01", "bash", "-s",
    ]  # fmt: skip
