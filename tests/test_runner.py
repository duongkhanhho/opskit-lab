import re
from types import SimpleNamespace

import pytest

from opskit.checks import ALL
from opskit.checks.base import Result, Status
from opskit.runner import build_script, run_host, split_sections
from opskit.transport import Completed, TransportError, local_runner

DF_75 = "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/sda1 100 75 25 75% /\n"


# --- the bundled script, run by a real bash -------------------------------------


def run_sections(commands: dict[str, str]) -> dict[str, tuple[str, int, str]]:
    token = "t0ken"
    completed = local_runner(timeout=10)(build_script(commands, token))
    return split_sections(completed.stdout, token)


def test_round_trip_keeps_output_exit_code_and_stderr():
    sections = run_sections({"a": "printf 'x\\ny\\n'", "b": "echo oops >&2; exit 4"})
    assert sections["a"] == ("x\ny\n", 0, "")
    assert sections["b"] == ("\n", 4, "oops")


def test_output_without_trailing_newline():
    assert run_sections({"a": "printf abc"})["a"] == ("abc\n", 0, "")


def test_exit_in_one_check_does_not_stop_the_next():
    sections = run_sections({"a": "exit 3", "b": "echo hi"})
    assert sections["a"][1] == 3
    assert sections["b"] == ("hi\n", 0, "")


def test_local_runner_timeout_is_a_transport_error():
    with pytest.raises(TransportError):
        local_runner(timeout=0.5)("sleep 2")


# --- run_host with a fake runner ------------------------------------------------


def fake_runner(sections: dict[str, tuple[str, int, str]]):
    """Answer like a host would, with the given section for each check."""

    def run(script: str) -> Completed:
        token = re.search(r"@@(\w+):begin", script).group(1)
        stdout = "".join(
            f"\n@@{token}:begin\t{name}\n{out}\n@@{token}:end\t{name}\t{rc}\t{err}\n"
            for name, (out, rc, err) in sections.items()
        )
        return Completed(stdout, "", 0)

    return run


def test_failed_command_without_output_is_unknown_with_stderr():
    run = fake_runner({"memory": ("", 1, "cat: /proc/meminfo: Permission denied")})
    [result] = run_host(run, ["memory"])
    assert result.status is Status.UNKNOWN
    assert "Permission denied" in result.message


def test_garbage_output_is_unknown():
    [result] = run_host(fake_runner({"load": ("garbage", 0, "")}), ["load"])
    assert result.status is Status.UNKNOWN
    assert result.message.startswith("cannot parse output")


def test_missing_section_is_unknown():
    results = run_host(
        fake_runner({"load": ("0.10 0.10 0.10 1/100 42\n2", 0, "")}), ["load", "memory"]
    )
    assert [(r.check, r.status) for r in results] == [
        ("load", Status.OK),
        ("memory", Status.UNKNOWN),
    ]


def test_transport_error_gives_one_connect_result():
    def unreachable(script: str) -> Completed:
        raise TransportError("ssh: connect to host db01 port 22: Connection refused")

    [result] = run_host(unreachable, list(ALL))
    assert (result.check, result.status) == ("connect", Status.UNKNOWN)
    assert "Connection refused" in result.message


def test_disabled_check_never_calls_the_runner(monkeypatch):
    disabled = SimpleNamespace(
        NAME="off",
        DEFAULTS={},
        enabled=lambda cfg: False,
        command=lambda cfg: "true",
        parse=lambda output, cfg: [Result("off", Status.OK, "")],
    )
    monkeypatch.setitem(ALL, "off", disabled)

    def must_not_run(script: str) -> Completed:
        raise AssertionError("runner called")

    assert run_host(must_not_run, ["off"]) == []


def test_config_precedence_defaults_inventory_cli():
    run = fake_runner({"disk": (DF_75, 0, "")})
    inventory = {"disk": {"warn": 70}}
    [result] = run_host(run, ["disk"], host_checks=inventory)
    assert result.status is Status.WARNING  # inventory 70 beats the default 80
    [result] = run_host(run, ["disk"], host_checks=inventory, overrides={"disk": {"warn": 80}})
    assert result.status is Status.OK  # CLI 80 beats the inventory


# --- report ----------------------------------------------------------------------


def test_report_quiet_color_and_empty_host():
    from opskit.report import as_table

    report = [
        ("web01", [Result("load", Status.OK, "fine"), Result("disk", Status.WARNING, "92%", "/")]),
        ("db01", []),  # nothing was checked: UNKNOWN, not OK
    ]
    plain = as_table(report, quiet=True)
    assert "load" not in plain
    assert "== db01: UNKNOWN" in plain
    assert plain.endswith("-- 2 host(s): 1 WARNING, 1 UNKNOWN")
    assert "\033[" not in plain
    assert "\033[33mWARNING" in as_table(report, color=True)
