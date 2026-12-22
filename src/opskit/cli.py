"""Entry point for the opskit-check command."""

import argparse
import socket
import sys

from . import __version__
from .checks import ALL
from .checks.base import Status
from .report import as_json, as_table, overall
from .runner import run_checks
from .transport import run_local


def parse_overrides(items: list[str]) -> dict[str, dict[str, float]]:
    """['disk.warn=70'] -> {'disk': {'warn': 70.0}}"""
    overrides: dict[str, dict[str, float]] = {}
    for item in items:
        key, _, value = item.partition("=")
        check, _, level = key.partition(".")
        if check not in ALL or level not in ("warn", "crit") or not value:
            raise ValueError(f"ngưỡng không hợp lệ: {item!r}")
        overrides.setdefault(check, {})[level] = float(value)
    return overrides


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="opskit-check", description="Kiểm tra sức khỏe máy Linux.")
    p.add_argument("--local", action="store_true", help="kiểm tra chính máy đang chạy lệnh")
    p.add_argument("--only", help="các kiểm tra cần chạy, phân cách bằng dấu phẩy")
    p.add_argument(
        "--threshold",
        action="append",
        default=[],
        metavar="CHECK.LEVEL=VALUE",
        help="ghi đè ngưỡng, ví dụ disk.warn=70 (dùng được nhiều lần)",
    )
    p.add_argument("--json", action="store_true", help="xuất JSON")
    p.add_argument("--no-color", action="store_true", help="tắt màu")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.local:
        parser.error("bản hiện tại mới hỗ trợ --local")
    if not sys.platform.startswith("linux"):
        print("opskit-check --local cần chạy trên Linux (đọc /proc).", file=sys.stderr)
        return int(Status.UNKNOWN)

    names = args.only.split(",") if args.only else list(ALL)
    unknown = [n for n in names if n not in ALL]
    if unknown:
        parser.error(f"kiểm tra không tồn tại: {', '.join(unknown)}")
    try:
        overrides = parse_overrides(args.threshold)
    except ValueError as exc:
        parser.error(str(exc))

    results = run_checks(run_local, names, overrides)
    host = socket.gethostname()
    if args.json:
        print(as_json(host, results))
    else:
        print(as_table(host, results, color=sys.stdout.isatty() and not args.no_color))
    return int(overall(results))
