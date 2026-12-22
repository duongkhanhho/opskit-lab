"""Run commands on the target host. Day 1: local only; day 2 adds SSH."""

import subprocess


class CommandError(Exception):
    """The command failed and printed no output."""


def run_local(command: str, timeout: float = 10) -> str:
    proc = subprocess.run(["bash", "-c", command], capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0 and not proc.stdout.strip():
        raise CommandError(proc.stderr.strip() or f"exit code {proc.returncode}")
    return proc.stdout
