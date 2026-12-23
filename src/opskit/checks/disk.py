"""Space used on each filesystem."""

from ._df import EXCLUDE, TIMEOUT, parse_df
from .base import Result, Status, grade

NAME = "disk"
DEFAULTS = {"warn": 80.0, "crit": 90.0}


def command(cfg: dict) -> str:
    return f"{TIMEOUT} df -P {EXCLUDE}"


def parse(output: str, cfg: dict) -> list[Result]:
    results = []
    for mount, pct in parse_df(output):
        if pct is None:
            continue
        status = grade(pct, cfg["warn"], cfg["crit"])
        results.append(
            Result(NAME, status, f"{pct}% used", target=mount, metrics={"used_pct": pct})
        )
    if not results:
        return [Result(NAME, Status.UNKNOWN, "no filesystem to check")]
    return results
