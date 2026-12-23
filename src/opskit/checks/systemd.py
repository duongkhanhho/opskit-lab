"""Units that systemd reports as failed."""

from .base import Result, Status

NAME = "systemd"
DEFAULTS = {"ignore": []}  # unit names that are allowed to be failed


def command(cfg: dict) -> str:
    # --plain drops the "●" bullet, --no-legend the header and footer: one unit per line,
    # unit name in the first column.
    return "systemctl --failed --no-legend --plain --no-pager"


def parse(output: str, cfg: dict) -> list[Result]:
    units = [line.split()[0] for line in output.splitlines() if line.strip()]
    failed = [unit for unit in units if unit not in cfg["ignore"]]
    metrics = {"failed": len(failed), "units": failed}
    if not failed:
        return [Result(NAME, Status.OK, "no failed units", metrics=metrics)]
    shown = ", ".join(failed[:5]) + (", ..." if len(failed) > 5 else "")
    return [Result(NAME, Status.CRITICAL, f"{len(failed)} failed: {shown}", metrics=metrics)]
