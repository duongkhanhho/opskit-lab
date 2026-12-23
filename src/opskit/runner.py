"""Run the checks on one host and collect the results."""

import subprocess
from collections.abc import Callable

from .checks import ALL
from .checks.base import Result, Status
from .transport import CommandError

Runner = Callable[[str], str]
# What a parser raises on output it does not understand. Anything else is a bug
# in opskit and should crash loudly instead of hiding behind UNKNOWN.
PARSE_ERRORS = (ValueError, IndexError, KeyError, ZeroDivisionError)


def check_config(name: str, overrides: dict[str, dict]) -> dict:
    """Defaults of the check, then CLI overrides on top."""
    return {**ALL[name].DEFAULTS, **overrides.get(name, {})}


def run_checks(run: Runner, names: list[str], overrides: dict[str, dict]) -> list[Result]:
    results: list[Result] = []
    for name in names:
        check = ALL[name]
        cfg = check_config(name, overrides)
        if hasattr(check, "enabled") and not check.enabled(cfg):
            continue
        # One failing check becomes one UNKNOWN result; the other checks still run.
        try:
            output = run(check.command(cfg))
            results.extend(check.parse(output, cfg))
        except (CommandError, subprocess.TimeoutExpired) as exc:
            results.append(Result(name, Status.UNKNOWN, f"command failed: {exc}"))
        except PARSE_ERRORS as exc:
            results.append(Result(name, Status.UNKNOWN, f"cannot parse output: {exc!r}"))
    return results
