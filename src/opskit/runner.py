"""Run the checks on one host and collect the results."""

import subprocess
from collections.abc import Callable

from .checks import ALL
from .checks.base import Result, Status
from .transport import CommandError

Runner = Callable[[str], str]
PARSE_ERRORS = (ValueError, IndexError, KeyError, ZeroDivisionError)


def run_checks(
    run: Runner, names: list[str], overrides: dict[str, dict[str, float]]
) -> list[Result]:
    results: list[Result] = []
    for name in names:
        check = ALL[name]
        thresholds = {**check.DEFAULTS, **overrides.get(name, {})}
        try:
            output = run(check.COMMAND)
            results.extend(check.parse(output, thresholds))
        except (CommandError, subprocess.TimeoutExpired) as exc:
            results.append(Result(name, Status.UNKNOWN, f"không chạy được lệnh: {exc}"))
        except PARSE_ERRORS as exc:
            results.append(Result(name, Status.UNKNOWN, f"không đọc được kết quả: {exc!r}"))
    return results
