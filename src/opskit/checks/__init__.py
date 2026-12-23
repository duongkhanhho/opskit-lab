"""Registry of all checks.

Each check module exposes NAME, DEFAULTS, command(cfg) -> shell code to run on the
target, parse(output, cfg) -> list[Result] (a pure function, tested with fixture
text), and optionally enabled(cfg) -> bool.
"""

from . import disk, inodes, load, memory

# Dict order is the order checks run and appear in the report.
ALL = {m.NAME: m for m in (load, memory, disk, inodes)}
