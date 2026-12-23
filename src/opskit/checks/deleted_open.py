"""Disk space held by files that were deleted but are still open.

Deleting a file only removes its name. The kernel frees the blocks when the last
process closes it, so a log deleted under a running daemon keeps filling the disk
while `du` cannot find it. `df` and `du` then disagree, and only /proc shows why:
/proc/<pid>/fd/<n> links to "<path> (deleted)".

Other users' /proc/<pid>/fd is only readable by root. The check first tries a
fixed root-owned helper through `sudo -n` (one sudoers line, never `sudo bash`);
without it, it scans its own processes and says so.
"""

from .base import Result, grade

NAME = "deleted_open"
DEFAULTS = {"warn": 1024.0, "crit": 5120.0}  # MiB held

HELPER = "/usr/local/libexec/opskit/deleted-open"
# Must stay identical to the scan in deploy/libexec/deleted-open (a test checks it).
# stat -L follows the fd link to the open file itself, so it still has a size.
SCAN = r"""find /proc/[0-9]*/fd -lname '*(deleted)' 2>/dev/null | while read -r fd; do
  size=$(stat -L -c %s "$fd" 2>/dev/null) || continue
  pid=${fd#/proc/}; pid=${pid%%/*}
  comm=$(cat "/proc/$pid/comm" 2>/dev/null)
  printf '%s\t%s\t%s\t%s\n' "$pid" "$comm" "$size" "$(readlink "$fd")"
done"""


def command(cfg: dict) -> str:
    # The first line says whether the scan saw every process (# root) or only ours.
    # Checked with id -u, so running as root without the helper still says # root.
    mode = """if [ "$(id -u)" = 0 ]; then echo '# root'; else echo '# user'; fi"""
    return f"sudo -n {HELPER} 2>/dev/null || {{ {mode}; {SCAN}; }}"


def parse(output: str, cfg: dict) -> list[Result]:
    as_root = False
    files: dict[str, tuple[int, str, str]] = {}  # path -> (size, comm, pid)
    for line in output.splitlines():
        if line.startswith("#"):
            as_root = line.strip() == "# root"
            continue
        parts = line.split("\t", 3)
        if len(parts) != 4:
            continue
        pid, comm, size_text, target = parts
        path = target.removesuffix(" (deleted)")
        size = int(size_text)
        # The same file is often open through several fds or forked workers:
        # count it once, or one log would be counted once per nginx worker.
        if path not in files or size > files[path][0]:
            files[path] = (size, comm, pid)

    total_mib = sum(size for size, _, _ in files.values()) / 1024**2
    status = grade(total_mib, cfg["warn"], cfg["crit"])
    if files:
        path, (size, comm, pid) = max(files.items(), key=lambda item: item[1][0])
        message = (
            f"{total_mib:.0f} MiB held by {len(files)} deleted file(s); "
            f"largest {path} ({size / 1024**2:.0f} MiB, {comm}[{pid}])"
        )
    else:
        message = "no deleted files held open"
    if not as_root:
        message += " (own processes only, run with the sudo helper to see all)"
    metrics = {"held_mib": round(total_mib, 1), "files": len(files)}
    return [Result(NAME, status, message, metrics=metrics)]
