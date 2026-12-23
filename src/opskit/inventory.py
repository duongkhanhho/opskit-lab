"""Load the YAML inventory: which hosts to check, how to reach them, check settings.

    defaults:            # SSH settings and check settings for every host
      user: opskit
      options: [StrictHostKeyChecking=accept-new]
      checks: {disk: {warn: 80, crit: 90}}
    groups:
      web:
        hosts: [web01.orb.local]
        checks: {ports: {expected: [22, 80]}}
    hosts:               # optional per-host settings; a host listed only here is valid too
      web01.orb.local:
        checks: {cert_expiry: {paths: [/etc/ssl/certs/web01.pem]}}

Precedence: defaults < each group of the host (file order) < hosts.<name>.
Check settings merge per check; a list replaces the earlier list.
"""

from dataclasses import dataclass

import yaml

from .checks import ALL

SSH_KEYS = {"user", "port", "ssh_config", "options"}
DEFAULTS_KEYS = SSH_KEYS | {"checks"}
GROUP_KEYS = SSH_KEYS | {"checks", "hosts"}
HOST_KEYS = SSH_KEYS | {"checks"}
TOP_KEYS = {"defaults", "groups", "hosts"}


class InventoryError(Exception):
    """The inventory file cannot be read or is not valid."""


@dataclass
class Host:
    name: str
    groups: list[str]
    ssh: dict  # keyword arguments for transport.ssh_command
    checks: dict  # check name -> settings, merged from all layers


def _mapping(value, where: str) -> dict:
    if value is None:  # an empty section in YAML ("defaults:") is None
        return {}
    if not isinstance(value, dict):
        raise InventoryError(f"{where}: expected a mapping")
    return value


def _section(value, where: str, allowed: set[str]) -> dict:
    """Validate one defaults/group/host section and return a normalised copy."""
    section = dict(_mapping(value, where))
    unknown = sorted(str(key) for key in set(section) - allowed)
    if unknown:
        raise InventoryError(f"{where}: unknown key(s): {', '.join(unknown)}")
    options = section.get("options", [])
    if not isinstance(options, list) or not all(isinstance(o, str) for o in options):
        raise InventoryError(f"{where}.options: expected a list of ssh options")
    checks = _mapping(section.get("checks"), f"{where}.checks")
    for name, cfg in checks.items():
        if name not in ALL:
            raise InventoryError(f"{where}.checks: unknown check {name!r}")
        if not isinstance(cfg, dict):
            raise InventoryError(f"{where}.checks.{name}: expected a mapping")
    section["checks"] = checks
    return section


def _host_name(value, where: str) -> str:
    # A name starting with "-" would be read by ssh as an option, not a host.
    if not isinstance(value, str) or not value or value.startswith("-"):
        raise InventoryError(f"{where}: invalid host name {value!r}")
    return value


def _merge(layers: list[dict]) -> tuple[dict, dict]:
    ssh: dict = {}
    checks: dict = {}
    for layer in layers:
        ssh.update({key: layer[key] for key in SSH_KEYS if key in layer})
        for name, cfg in layer.get("checks", {}).items():
            checks[name] = {**checks.get(name, {}), **cfg}
    return ssh, checks


def parse_inventory(data) -> list[Host]:
    if not isinstance(data, dict):
        raise InventoryError("inventory: expected a mapping with defaults/groups/hosts")
    unknown = sorted(str(key) for key in set(data) - TOP_KEYS)
    if unknown:
        raise InventoryError(f"inventory: unknown key(s): {', '.join(unknown)}")

    defaults = _section(data.get("defaults"), "defaults", DEFAULTS_KEYS)
    groups: dict[str, dict] = {}
    for group, value in _mapping(data.get("groups"), "groups").items():
        section = _section(value, f"groups.{group}", GROUP_KEYS)
        members = section.get("hosts", [])
        if not isinstance(members, list):
            raise InventoryError(f"groups.{group}.hosts: expected a list of host names")
        section["hosts"] = [_host_name(h, f"groups.{group}.hosts") for h in members]
        groups[group] = section
    host_sections = {
        _host_name(name, "hosts"): _section(value, f"hosts.{name}", HOST_KEYS)
        for name, value in _mapping(data.get("hosts"), "hosts").items()
    }

    # Report hosts in the order they first appear in the file (YAML keeps key order).
    order: list[str] = []
    for key in data:
        if key == "groups":
            order += [h for section in groups.values() for h in section["hosts"]]
        elif key == "hosts":
            order += list(host_sections)
    order = list(dict.fromkeys(order))  # drop repeats, keep the first position
    if not order:
        raise InventoryError("inventory: no hosts")

    hosts = []
    for name in order:
        member_of = [group for group, section in groups.items() if name in section["hosts"]]
        layers = [defaults, *(groups[g] for g in member_of), host_sections.get(name, {})]
        ssh, checks = _merge(layers)
        hosts.append(Host(name, member_of, ssh, checks))
    return hosts


def load_inventory(path: str) -> list[Host]:
    try:
        with open(path, encoding="utf-8") as file:
            # safe_load only builds plain data; yaml.load could construct Python objects.
            data = yaml.safe_load(file)
    except OSError as exc:
        raise InventoryError(f"cannot read inventory: {exc}") from exc
    except yaml.YAMLError as exc:
        raise InventoryError(f"{path}: invalid YAML: {exc}") from exc
    return parse_inventory(data)


def select(hosts: list[Host], groups=(), names=()) -> list[Host]:
    """No filter: every host. Otherwise hosts named in `names` or in one of `groups`."""
    if not groups and not names:
        return list(hosts)
    return [h for h in hosts if h.name in names or set(h.groups) & set(groups)]
