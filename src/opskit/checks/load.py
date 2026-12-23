"""5-minute load average, divided by the number of CPUs."""

from .base import Result, grade

NAME = "load"
DEFAULTS = {"warn": 1.0, "crit": 2.0}


def command(cfg: dict) -> str:
    return "cat /proc/loadavg && nproc"


def parse(output: str, cfg: dict) -> list[Result]:
    lines = output.strip().splitlines()
    # /proc/loadavg: "load1 load5 load15 running/total last_pid".
    load1, load5, load15 = (float(x) for x in lines[0].split()[:3])
    cpus = int(lines[1])
    # A load of 4 is idle-ish on 16 CPUs but overloaded on 2, so compare per CPU.
    # load5 rather than load1: it ignores short spikes but still reacts within minutes.
    per_cpu = load5 / cpus
    status = grade(per_cpu, cfg["warn"], cfg["crit"])
    message = f"load5 {load5:.2f} on {cpus} CPUs ({per_cpu:.2f} per CPU)"
    metrics = {"load1": load1, "load5": load5, "load15": load15, "cpus": cpus}
    return [Result(NAME, status, message, metrics=metrics)]
