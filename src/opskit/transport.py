"""Run a check script on a host: locally, or over the system ssh client.

The script always travels on stdin to `bash -s`. Nothing is put on a command
line, so there is no quoting to get wrong and no way to inject shell code.
"""

import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass


class TransportError(Exception):
    """The host could not be reached or did not answer in time."""


@dataclass(frozen=True)
class Completed:
    stdout: str
    stderr: str
    returncode: int


Runner = Callable[[str], Completed]


def _run(argv: list[str], script: str, timeout: float) -> Completed:
    try:
        proc = subprocess.run(
            argv, input=script, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise TransportError(f"no answer within {timeout:g}s") from exc
    except FileNotFoundError as exc:
        raise TransportError(f"{argv[0]} not found") from exc
    return Completed(proc.stdout, proc.stderr, proc.returncode)


def local_runner(timeout: float = 30) -> Runner:
    """Run scripts on this machine."""

    def run(script: str) -> Completed:
        return _run(["bash", "-s"], script, timeout)

    return run


def ssh_command(
    host: str,
    *,
    user: str | None = None,
    port: int | None = None,
    ssh_config: str | None = None,
    options: tuple[str, ...] | list[str] = (),
    connect_timeout: int = 5,
) -> list[str]:
    """Build the ssh argv. The system ssh is used on purpose (not Paramiko), so
    ~/.ssh/config, ProxyJump, known_hosts and ssh-agent all work as usual."""
    # BatchMode: fail instead of prompting for a password or host key; there is
    # nobody to answer when this runs from a systemd timer.
    argv = ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={connect_timeout}"]
    if ssh_config:
        argv += ["-F", os.path.expanduser(ssh_config)]
    if user:
        argv += ["-l", user]
    if port:
        argv += ["-p", str(port)]
    for option in options:
        argv += ["-o", option]
    return argv + [host, "bash", "-s"]


def ssh_runner(host: str, timeout: float = 30, **ssh_settings) -> Runner:
    """Run scripts on `host` over ssh, one connection per script."""
    argv = ssh_command(host, **ssh_settings)

    def run(script: str) -> Completed:
        completed = _run(argv, script, timeout)
        # ssh exits 255 for its own errors (DNS, connection refused, auth, host key).
        # Our script never exits 255 itself (its last command is a printf), so 255
        # always means the host was not reached. ssh's message is the last stderr line.
        if completed.returncode == 255:
            lines = completed.stderr.strip().splitlines()
            raise TransportError(lines[-1] if lines else "ssh failed (exit 255)")
        return completed

    return run
