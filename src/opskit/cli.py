"""Entry point for the opskit-check command."""

import argparse
import socket
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor

from . import __version__
from .checks import ALL
from .checks.base import Result, Status
from .inventory import Host, InventoryError, load_inventory, select
from .report import HostResults, as_json, as_table, worst
from .runner import run_host
from .transport import local_runner, ssh_runner

UNKNOWN = int(Status.UNKNOWN)


class Parser(argparse.ArgumentParser):
    """argparse exits 2 on a usage error, and to Nagios 2 means CRITICAL.
    A wrong command line says nothing about the hosts: exit 3 (UNKNOWN) instead."""

    def error(self, message: str):
        self.print_usage(sys.stderr)
        self.exit(UNKNOWN, f"{self.prog}: error: {message}\n")


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def positive_float(text: str) -> float:
    value = float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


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


def build_parser() -> Parser:
    p = Parser(prog="opskit-check", description="Agentless Linux health checks.")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--local", action="store_true", help="check the machine this command runs on")
    mode.add_argument(
        "-i", "--inventory", metavar="FILE", help="YAML inventory of hosts to check over ssh"
    )
    p.add_argument("--group", action="append", default=[], help="only hosts in GROUP (repeatable)")
    p.add_argument("--host", action="append", default=[], help="only HOST (repeatable)")
    p.add_argument("--only", help="comma-separated checks to run")
    p.add_argument(
        "--threshold",
        action="append",
        default=[],
        metavar="CHECK.LEVEL=VALUE",
        help="override a threshold, e.g. disk.warn=70 (repeatable)",
    )
    p.add_argument(
        "--workers", type=positive_int, default=8, help="hosts checked at once (default 8)"
    )
    p.add_argument(
        "--timeout",
        type=positive_float,
        default=30,
        metavar="SECONDS",
        help="time limit per host (default 30)",
    )
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("-q", "--quiet", action="store_true", help="hide OK lines")
    p.add_argument("--no-color", action="store_true", help="disable colors")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def check_inventory(args, names: list[str], overrides: dict) -> HostResults | None:
    """Check the selected inventory hosts in parallel. None means the selection failed."""
    try:
        hosts = load_inventory(args.inventory)
    except InventoryError as exc:
        print(f"opskit-check: {exc}", file=sys.stderr)
        return None
    # A typo in --host or --group must not silently shrink what gets checked.
    unknown = [n for n in args.host if n not in {h.name for h in hosts}]
    unknown += [g for g in args.group if g not in {g for h in hosts for g in h.groups}]
    if unknown:
        print(f"opskit-check: not in the inventory: {', '.join(unknown)}", file=sys.stderr)
        return None
    hosts = select(hosts, args.group, args.host)

    def check(host: Host) -> list[Result]:
        run = ssh_runner(host.name, timeout=args.timeout, **host.ssh)
        return run_host(run, names, host.checks, overrides)

    # Threads are enough: each one mostly waits for its ssh process. pool.map
    # returns results in input order, so the report follows the inventory.
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        return list(zip([h.name for h in hosts], pool.map(check, hosts), strict=True))


def _main(argv: list[str] | None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    names = args.only.split(",") if args.only else list(ALL)
    unknown = [n for n in names if n not in ALL]
    if unknown:
        parser.error(f"unknown check: {', '.join(unknown)}")
    try:
        overrides = parse_overrides(args.threshold)
    except ValueError as exc:
        parser.error(str(exc))

    if args.local:
        if args.group or args.host:
            parser.error("--group and --host need --inventory")
        if not sys.platform.startswith("linux"):
            # The checks read /proc and use GNU coreutils, which only exist on Linux.
            print("opskit-check --local needs Linux (it reads /proc).", file=sys.stderr)
            return UNKNOWN
        results = run_host(local_runner(args.timeout), names, overrides=overrides)
        report = [(socket.gethostname(), results)]
    else:
        report = check_inventory(args, names, overrides)
        if report is None:
            return UNKNOWN

    if args.json:
        print(as_json(report))
    else:
        color = sys.stdout.isatty() and not args.no_color
        print(as_table(report, color=color, quiet=args.quiet))
    # Nagios convention: the exit code is the worst status (0 OK .. 3 UNKNOWN).
    return int(worst(report))


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except Exception:
        # An uncaught exception would make Python exit 1, which reads as WARNING
        # (and the systemd unit accepts 1). A crash of opskit itself is UNKNOWN.
        traceback.print_exc()
        return UNKNOWN
