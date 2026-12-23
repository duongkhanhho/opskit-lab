"""Run the checks on one host: one bundled script, one connection, then parse.

All check commands are joined into a single bash script. Each command's output
is framed by marker lines, so the stdout of the one connection can be split
back into one section per check.
"""

import secrets

from .checks import ALL
from .checks.base import Result, Status
from .transport import Runner, TransportError

# What a parser raises on output it does not understand. Anything else is a bug
# in opskit and should crash loudly instead of hiding behind UNKNOWN.
PARSE_ERRORS = (ValueError, IndexError, KeyError, ZeroDivisionError)


def check_config(name: str, host_checks: dict, overrides: dict) -> dict:
    """Check defaults < inventory config for this host < CLI --threshold."""
    return {**ALL[name].DEFAULTS, **host_checks.get(name, {}), **overrides.get(name, {})}


def build_script(commands: dict[str, str], token: str) -> str:
    # stderr of each command goes to a temp file, so it never mixes with stdout.
    parts = ["err=$(mktemp)", "trap 'rm -f \"$err\"' EXIT"]
    for name, cmd in commands.items():
        # The leading \n ends the previous output even if it had no trailing newline.
        parts.append(f"printf '\\n@@{token}:begin\\t%s\\n' {name}")
        # A subshell: `exit` or an error in one check cannot stop the next one.
        # The newline before `)` keeps a trailing comment in cmd from eating it.
        parts.append(f'( {cmd}\n) 2>"$err"; rc=$?')
        parts.append(
            f"printf '\\n@@{token}:end\\t%s\\t%s\\t%s\\n' {name} \"$rc\" "
            "\"$(head -c 300 \"$err\" | tr '\\n\\t' '  ')\""
        )
    return "\n".join(parts) + "\n"


def split_sections(stdout: str, token: str) -> dict[str, tuple[str, int, str]]:
    """Return {check name: (output, exit code, stderr)}."""
    sections, current, buffer = {}, None, []
    for line in stdout.splitlines():
        if line.startswith(f"@@{token}:begin\t"):
            current, buffer = line.split("\t", 1)[1], []
        elif line.startswith(f"@@{token}:end\t") and current is not None:
            _, name, rc, err = (line.split("\t") + [""])[:4]
            if buffer and buffer[-1] == "":
                buffer.pop()  # blank line printed before the marker
            sections[name] = ("\n".join(buffer) + "\n", int(rc), err.strip())
            current = None
        elif current is not None:
            buffer.append(line)
    return sections


def evaluate(check, output: str, rc: int, err: str, cfg: dict) -> list[Result]:
    # A non-zero exit with output is still parsed: df exits 1 when one mount is
    # unreadable but still prints all the others.
    if rc != 0 and not output.strip():
        return [Result(check.NAME, Status.UNKNOWN, f"command failed: {err or f'exit code {rc}'}")]
    try:
        return check.parse(output, cfg)
    except PARSE_ERRORS as exc:
        return [Result(check.NAME, Status.UNKNOWN, f"cannot parse output: {exc!r}")]


def run_host(
    run: Runner,
    names: list[str],
    host_checks: dict | None = None,
    overrides: dict | None = None,
) -> list[Result]:
    configs = {name: check_config(name, host_checks or {}, overrides or {}) for name in names}
    configs = {
        name: cfg
        for name, cfg in configs.items()
        if not hasattr(ALL[name], "enabled") or ALL[name].enabled(cfg)
    }
    if not configs:
        return []

    # A random token, so no command output can ever look like one of our markers.
    token = secrets.token_hex(4)
    script = build_script({name: ALL[name].command(cfg) for name, cfg in configs.items()}, token)
    try:
        completed = run(script)
    except TransportError as exc:
        # One line for an unreachable host, not one UNKNOWN per check.
        return [Result("connect", Status.UNKNOWN, str(exc))]

    sections = split_sections(completed.stdout, token)
    results: list[Result] = []
    for name, cfg in configs.items():
        if name not in sections:
            results.append(Result(name, Status.UNKNOWN, "no output (script interrupted?)"))
            continue
        output, rc, err = sections[name]
        results.extend(evaluate(ALL[name], output, rc, err, cfg))
    return results
