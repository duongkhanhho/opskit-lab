"""Shared types and helpers for all checks."""

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any


class Status(IntEnum):
    # Values are the Nagios plugin exit codes, so the worst status can be returned
    # directly as the process exit code.
    OK = 0
    WARNING = 1
    CRITICAL = 2
    UNKNOWN = 3


@dataclass(frozen=True)
class Result:
    check: str
    status: Status
    message: str
    target: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)  # numbers, or lists of names


def grade(value: float, warn: float, crit: float, *, higher_is_worse: bool = True) -> Status:
    """Compare a value against the warning and critical thresholds."""
    if higher_is_worse:
        if value >= crit:
            return Status.CRITICAL
        if value >= warn:
            return Status.WARNING
    else:
        if value <= crit:
            return Status.CRITICAL
        if value <= warn:
            return Status.WARNING
    return Status.OK
