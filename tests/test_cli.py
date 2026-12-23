import json
import os

import pytest

from opskit import cli
from opskit.checks.base import Result, Status
from opskit.cli import main, parse_overrides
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


@pytest.mark.parametrize(
    "argv",
    [
        [],  # no mode
        ["--local", "--inventory", "hosts.yaml"],  # both modes
        ["--local", "--workers", "0"],
        ["--local", "--timeout", "-1"],
        ["--local", "--only", "nope"],
        ["--local", "--threshold", "disk.warn=abc"],
        ["--local", "--host", "web01"],  # --host needs an inventory
    ],
)
def test_usage_errors_exit_unknown(argv):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 3


def test_missing_inventory_returns_unknown(tmp_path, capsys):
    assert main(["-i", str(tmp_path / "missing.yaml")]) == 3
    assert "cannot read inventory" in capsys.readouterr().err


@pytest.fixture
def two_hosts(tmp_path, monkeypatch):
    """An inventory of two hosts; run_host answers WARNING on web01 without any ssh."""
    path = tmp_path / "hosts.yaml"
    path.write_text("groups:\n  web: {hosts: [web01]}\n  db: {hosts: [db01]}\n")
    monkeypatch.setattr(cli, "ssh_runner", lambda host, **kwargs: host)

    def fake_run_host(run, names, host_checks, overrides):
        status = Status.WARNING if run == "web01" else Status.OK
        return [Result("disk", status, "fake", target="/")]

    monkeypatch.setattr(cli, "run_host", fake_run_host)
    return str(path)


def test_inventory_mode_table(two_hosts, capsys):
    assert main(["-i", two_hosts, "--no-color"]) == 1
    out = capsys.readouterr().out
    assert "== web01: WARNING" in out
    assert out.strip().endswith("-- 2 host(s): 1 OK, 1 WARNING")


def test_inventory_mode_json(two_hosts, capsys):
    assert main(["-i", two_hosts, "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "WARNING"
    assert [(h["host"], h["status"]) for h in data["hosts"]] == [
        ("web01", "WARNING"),
        ("db01", "OK"),
    ]


def test_inventory_mode_select_group(two_hosts, capsys):
    assert main(["-i", two_hosts, "--group", "db", "--json"]) == 0
    assert [h["host"] for h in json.loads(capsys.readouterr().out)["hosts"]] == ["db01"]


def test_unknown_host_or_group_returns_unknown(two_hosts, capsys):
    assert main(["-i", two_hosts, "--host", "web99"]) == 3
    assert "web99" in capsys.readouterr().err
