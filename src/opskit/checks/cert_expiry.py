"""Days left before TLS certificate files expire.

The host prints its own clock first, so parse() needs no clock and a host with
a wrong clock is judged by the time it actually uses for TLS.
"""

import shlex

from .base import Result, Status, grade

NAME = "cert_expiry"
DEFAULTS = {"warn": 30.0, "crit": 7.0, "paths": []}  # days left; lower is worse


def enabled(cfg: dict) -> bool:
    return bool(cfg.get("paths"))


def command(cfg: dict) -> str:
    # Paths come from the inventory: quote them so a path can never become shell code.
    paths = " ".join(shlex.quote(p) for p in cfg.get("paths", []))
    return f"""echo "now $(date -u +%s)"
for p in {paths}; do
  if end=$(openssl x509 -enddate -noout -in "$p" 2>/dev/null); then
    printf 'cert\\t%s\\t%s\\n' "$p" "$(date -u -d "${{end#notAfter=}}" +%s)"
  else
    printf 'cert\\t%s\\tERROR\\n' "$p"
  fi
done"""


def _days(n: int) -> str:
    return f"{n} day" if n == 1 else f"{n} days"


def parse(output: str, cfg: dict) -> list[Result]:
    now = None
    certs = []
    for line in output.splitlines():
        if line.startswith("now "):
            now = int(line.split()[1])
        elif line.startswith("cert\t"):
            _, path, end = line.split("\t", 2)
            certs.append((path, end))
    if now is None:
        raise ValueError("no 'now' line in output")

    results = []
    for path, end in certs:
        if end == "ERROR":
            results.append(Result(NAME, Status.UNKNOWN, "cannot read certificate", target=path))
            continue
        days = (int(end) - now) // 86400
        status = grade(days, cfg["warn"], cfg["crit"], higher_is_worse=False)
        message = f"expires in {_days(days)}" if days >= 0 else f"expired {_days(-days)} ago"
        results.append(Result(NAME, status, message, target=path, metrics={"days_left": days}))
    return results
