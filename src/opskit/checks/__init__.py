"""Registry of all checks.

Each check module exposes NAME, DEFAULTS, command(cfg) -> shell code to run on the
target, parse(output, cfg) -> list[Result] (a pure function, tested with fixture
text), and optionally enabled(cfg) -> bool.
"""

from . import cert_expiry, deleted_open, disk, inodes, load, memory, ports, systemd

# Dict order is the order checks run and appear in the report.
ALL = {m.NAME: m for m in (load, memory, disk, inodes, systemd, ports, deleted_open, cert_expiry)}
