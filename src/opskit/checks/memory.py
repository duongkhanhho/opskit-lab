"""Usable RAM, read from MemAvailable in /proc/meminfo."""

from .base import Result, Status, grade

NAME = "memory"
DEFAULTS = {"warn": 15.0, "crit": 5.0}  # % available; lower is worse


def command(cfg: dict) -> str:
    return "cat /proc/meminfo"


def parse(output: str, cfg: dict) -> list[Result]:
    info: dict[str, int] = {}
    for line in output.splitlines():
        key, _, rest = line.partition(":")
        if rest:
            info[key] = int(rest.split()[0])  # values are in kB
    # Never use MemFree: Linux fills idle RAM with page cache, so MemFree is low on
    # every healthy server. MemAvailable is the kernel's own estimate of what new
    # programs can get, cache that can be dropped included.
    if "MemAvailable" not in info:
        return [Result(NAME, Status.UNKNOWN, "MemAvailable not reported (kernel older than 3.14)")]
    total = info["MemTotal"]
    available = info["MemAvailable"]
    pct = available / total * 100
    status = grade(pct, cfg["warn"], cfg["crit"], higher_is_worse=False)
    message = f"{available // 1024} MiB of {total // 1024} MiB available ({pct:.1f}%)"
    return [Result(NAME, status, message, metrics={"available_pct": round(pct, 1)})]
