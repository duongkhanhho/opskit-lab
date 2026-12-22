"""Render results as a table or as JSON."""

import json

from .checks.base import Result, Status

COLORS = {
    Status.OK: "\033[32m",
    Status.WARNING: "\033[33m",
    Status.CRITICAL: "\033[31m",
    Status.UNKNOWN: "\033[35m",
}
RESET = "\033[0m"


def overall(results: list[Result]) -> Status:
    return max((r.status for r in results), default=Status.UNKNOWN)


def as_table(host: str, results: list[Result], color: bool) -> str:
    lines = [f"== {host}: {overall(results).name}"]
    for r in results:
        label = r.status.name.ljust(8)
        if color:
            label = f"{COLORS[r.status]}{label}{RESET}"
        target = f" {r.target}" if r.target else ""
        lines.append(f"  {label} {r.check:<7}{target}  {r.message}")
    return "\n".join(lines)


def as_json(host: str, results: list[Result]) -> str:
    data = {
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
        ]
    }
    return json.dumps(data, ensure_ascii=False, indent=2)
