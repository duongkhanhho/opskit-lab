# opskit-lab
Linux ops lab: agentless SSH health checks in Python and snapshot backups in Bash, run by systemd timers.

![ci](https://github.com/<user>/opskit-lab/actions/workflows/ci.yml/badge.svg)

Agentless Linux health checks (Python) and snapshot backups (Bash), built to practise
Linux system administration and automation.

## Quick start

    pip install -e ".[dev]"
    opskit-check --local
    opskit-check --local --json
    opskit-check --local --only disk --threshold disk.warn=70

Exit codes follow the Nagios convention: 0 OK, 1 WARNING, 2 CRITICAL, 3 UNKNOWN.

## Checks

| Check  | Source                    | Default warn / crit          |
| ------ | ------------------------- | ---------------------------- |
| load   | /proc/loadavg, nproc      | 1.0 / 2.0 load5 per CPU      |
| memory | /proc/meminfo (MemAvailable) | 15% / 5% available        |
| disk   | df -P                     | 80% / 90% used per mount     |
| inodes | df -Pi                    | 80% / 90% used per mount     |
