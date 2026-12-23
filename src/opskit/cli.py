"""Entry point for the opskit-check command."""

import argparse
import socket
import sys

from . import __version__
from .checks import ALL
from .checks.base import Status
from .report import as_json, as_table, overall
from .runner import run_host
from .transport import local_runner


def parse_overrides(items: list[str]) -> dict[str, dict[str, float]]:
    """['disk.warn=70'] -> {'disk': {'warn': 70.0}}"""
    overrides: dict[str, dict[str, float]] = {}
    for item in items:
        key, _, value = item.partition("=")
        check, _, level = key.partition(".")
        if check not in ALL or level not in ("warn", "crit") or not value:
            raise ValueError(f"invalid threshold: {item!r}")
        overrides.setdefault(check, {})[level] = float(value)  # ValueError if not a number
    return overrides


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="opskit-check", description="Agentless Linux health checks.")
    p.add_argument("--local", action="store_true", help="check the machine this command runs on")
    p.add_argument("--only", help="comma-separated checks to run")
    p.add_argument(
        "--threshold",
        action="append",
        default=[],
        metavar="CHECK.LEVEL=VALUE",
        help="override a threshold, e.g. disk.warn=70 (repeatable)",
    )
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--no-color", action="store_true", help="disable colors")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.local:
        parser.error("only --local is supported for now")
    if not sys.platform.startswith("linux"):
        # The checks read /proc and use GNU coreutils, which only exist on Linux.
        print("opskit-check --local needs Linux (it reads /proc).", file=sys.stderr)
        return int(Status.UNKNOWN)

    names = args.only.split(",") if args.only else list(ALL)
    unknown = [n for n in names if n not in ALL]
    if unknown:
        parser.error(f"unknown check: {', '.join(unknown)}")
    try:
        overrides = parse_overrides(args.threshold)
    except ValueError as exc:
        parser.error(str(exc))

    # Temporary wiring (phase 2): --local only; inventory mode comes in phase 4.
    results = run_host(local_runner(), names, overrides=overrides)
    host = socket.gethostname()
    if args.json:
        print(as_json(host, results))
    else:
        print(as_table(host, results, color=sys.stdout.isatty() and not args.no_color))
    # Nagios convention: the exit code is the worst status (0 OK .. 3 UNKNOWN).
    return int(overall(results))
