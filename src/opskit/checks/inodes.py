"""Share of inodes used on each filesystem.

A filesystem can run out of inodes (one per file) while it still has free space,
for example a mail spool with millions of tiny files; writes then fail with
"No space left on device" even though `df -h` looks fine.
"""

from ._df import EXCLUDE, TIMEOUT, parse_df
from .base import Result, Status, grade

NAME = "inodes"
DEFAULTS = {"warn": 80.0, "crit": 90.0}


def command(cfg: dict) -> str:
    return f"{TIMEOUT} df -Pi {EXCLUDE}"


def parse(output: str, cfg: dict) -> list[Result]:
    results = []
    for mount, pct in parse_df(output):
        if pct is None:
            # btrfs (and others) create inodes on demand and report IUse% as "-":
            # there is no fixed inode table to run out of.
            results.append(
                Result(NAME, Status.OK, "n/a: inodes are allocated dynamically", target=mount)
            )
            continue
        status = grade(pct, cfg["warn"], cfg["crit"])
        results.append(
            Result(NAME, status, f"{pct}% of inodes used", target=mount, metrics={"used_pct": pct})
        )
    if not results:
        return [Result(NAME, Status.UNKNOWN, "no filesystem to check")]
    return results
