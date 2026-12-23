"""Render results of one or more hosts as a table or as JSON."""

import json

from .checks.base import Result, Status

HostResults = list[tuple[str, list[Result]]]  # [(host, results)] in inventory order

COLORS = {
    Status.OK: "\033[32m",
    Status.WARNING: "\033[33m",
    Status.CRITICAL: "\033[31m",
    Status.UNKNOWN: "\033[35m",
}
RESET = "\033[0m"


def overall(results: list[Result]) -> Status:
    # No result at all means nothing was checked: that is not "OK".
    return max((r.status for r in results), default=Status.UNKNOWN)


def worst(report: HostResults) -> Status:
    return max((overall(results) for _, results in report), default=Status.UNKNOWN)


def as_table(report: HostResults, color: bool = False, quiet: bool = False) -> str:
    def paint(status: Status, text: str) -> str:
        return f"{COLORS[status]}{text}{RESET}" if color else text

    lines = []
    counts = dict.fromkeys(Status, 0)
    for host, results in report:
        status = overall(results)
        counts[status] += 1
        lines.append(f"== {host}: {paint(status, status.name)}")
        for r in results:
            if quiet and r.status is Status.OK:
                continue
            target = f"{r.target}  " if r.target else ""
            lines.append(
                f"  {paint(r.status, r.status.name.ljust(8))} {r.check:<12} {target}{r.message}"
            )
    summary = ", ".join(f"{n} {status.name}" for status, n in counts.items() if n)
    lines.append(f"-- {len(report)} host(s): {summary}")
    return "\n".join(lines)


def as_json(report: HostResults) -> str:
    data = {
        "status": worst(report).name,
        "hosts": [
            {
                "host": host,
                "status": overall(results).name,
                "results": [
                    {
                        "check": r.check,
                        "status": r.status.name,
                        "target": r.target,
                        "message": r.message,
                        "metrics": r.metrics,
                    }
                    for r in results
                ],
            }
            for host, results in report
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2)
