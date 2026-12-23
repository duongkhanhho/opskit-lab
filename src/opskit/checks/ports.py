"""Listening TCP ports, compared with what the host is supposed to expose.

- expected: ports that must be listening (a missing one means a service is down).
- allowed: ports that may also be open to the network; ranges like "6800-7300" work.
Without any policy the check only lists the ports.
"""

from .base import Result, Status

NAME = "ports"
DEFAULTS = {"expected": [], "allowed": []}


def command(cfg: dict) -> str:
    # -l listening, -t TCP, -n numeric ports, -H no header line.
    return "ss -ltnH"


def _in_policy(port: int, items: list) -> bool:
    for item in items:
        low, _, high = str(item).partition("-")
        if int(low) <= port <= int(high or low):
            return True
    return False


def _is_loopback(address: str) -> bool:
    return address.startswith("127.") or address == "::1"


def parse(output: str, cfg: dict) -> list[Result]:
    listening: set[int] = set()
    exposed: set[int] = set()  # reachable from the network, not only from this host
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 4:
            continue
        # Local address is column 4: "0.0.0.0:22", "[::]:22", "127.0.0.53%lo:53", "*:9100".
        # Split on the last colon because IPv6 addresses contain colons themselves.
        address, _, port_text = fields[3].rpartition(":")
        address = address.strip("[]").split("%")[0]  # drop IPv6 brackets and %interface
        port = int(port_text)
        listening.add(port)
        if not _is_loopback(address):
            exposed.add(port)

    expected = [int(p) for p in cfg["expected"]]
    policy = expected + list(cfg["allowed"])
    missing = sorted(p for p in expected if p not in listening)
    unexpected = sorted(p for p in exposed if not _in_policy(p, policy)) if policy else []

    problems = []
    if missing:
        problems.append(f"expected but not listening: {', '.join(map(str, missing))}")
    if unexpected:
        problems.append(f"open to the network but not allowed: {', '.join(map(str, unexpected))}")
    if missing:
        status = Status.CRITICAL
    elif unexpected:
        status = Status.WARNING
    else:
        status = Status.OK
    if problems:
        message = "; ".join(problems)
    elif listening:
        message = f"listening: {', '.join(map(str, sorted(listening)))}"
    else:
        message = "no listening TCP ports"
    metrics = {"listening": sorted(listening), "missing": missing, "unexpected": unexpected}
    return [Result(NAME, status, message, metrics=metrics)]
