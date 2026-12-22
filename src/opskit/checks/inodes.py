"""Share of inodes used on each filesystem."""

from ._df import EXCLUDE, parse_df
from .base import Result, Status, grade

NAME = "inodes"
COMMAND = f"df -Pi {EXCLUDE}"
DEFAULTS = {"warn": 80.0, "crit": 90.0}


def parse(output: str, thresholds: dict[str, float]) -> list[Result]:
    results = []
    for mount, pct in parse_df(output):
        if pct is None:
            results.append(
                Result(NAME, Status.OK, "không áp dụng: filesystem cấp inode động", target=mount)
            )
            continue
        status = grade(pct, thresholds["warn"], thresholds["crit"])
        results.append(
            Result(NAME, status, f"đã dùng {pct}% inode", target=mount, metrics={"used_pct": pct})
        )
    if not results:
        return [Result(NAME, Status.UNKNOWN, "không có filesystem nào để kiểm tra")]
    return results
