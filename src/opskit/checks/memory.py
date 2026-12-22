"""Usable RAM, read from MemAvailable in /proc/meminfo."""

from .base import Result, grade

NAME = "memory"
COMMAND = "cat /proc/meminfo"
DEFAULTS = {"warn": 15.0, "crit": 5.0}


def parse(output: str, thresholds: dict[str, float]) -> list[Result]:
    info: dict[str, int] = {}
    for line in output.splitlines():
        key, _, rest = line.partition(":")
        if rest:
            info[key] = int(rest.split()[0])
    total = info["MemTotal"]
    available = info["MemAvailable"]
    pct = available / total * 100
    status = grade(pct, thresholds["warn"], thresholds["crit"], higher_is_worse=False)
    message = f"còn {available // 1024} MiB / {total // 1024} MiB ({pct:.1f}%)"
    return [Result(NAME, status, message, metrics={"available_pct": round(pct, 1)})]
