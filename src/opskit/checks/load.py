"""5-minute load average, divided by the number of CPUs."""

from .base import Result, grade

NAME = "load"
COMMAND = "cat /proc/loadavg && nproc"
DEFAULTS = {"warn": 1.0, "crit": 2.0}


def parse(output: str, thresholds: dict[str, float]) -> list[Result]:
    lines = output.strip().splitlines()
    load1, load5, load15 = (float(x) for x in lines[0].split()[:3])
    cpus = int(lines[1])
    per_cpu = load5 / cpus
    status = grade(per_cpu, thresholds["warn"], thresholds["crit"])
    message = f"load5 {load5:.2f} trên {cpus} CPU ({per_cpu:.2f}/CPU)"
    metrics = {"load1": load1, "load5": load5, "load15": load15, "cpus": cpus}
    return [Result(NAME, status, message, metrics=metrics)]
