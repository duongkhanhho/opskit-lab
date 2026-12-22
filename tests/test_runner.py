from opskit.checks.base import Status
from opskit.runner import run_checks
from opskit.transport import CommandError


def test_command_failure_is_unknown():
    def broken(command: str) -> str:
        raise CommandError("permission denied")

    [result] = run_checks(broken, ["memory"], {})
    assert result.status is Status.UNKNOWN


def test_garbage_output_is_unknown():
    [result] = run_checks(lambda command: "garbage", ["load"], {})
    assert result.status is Status.UNKNOWN


def test_one_failing_check_does_not_stop_the_others():
    outputs = {"cat /proc/loadavg && nproc": "0.10 0.10 0.10 1/100 42\n2\n"}

    def partial(command: str) -> str:
        if command not in outputs:
            raise CommandError("boom")
        return outputs[command]

    results = run_checks(partial, ["load", "memory"], {})
    assert [r.status for r in results] == [Status.OK, Status.UNKNOWN]
