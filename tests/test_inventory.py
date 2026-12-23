import pytest
import yaml

from opskit.inventory import InventoryError, load_inventory, parse_inventory, select

INVENTORY = """
defaults:
  user: opskit
  options: [StrictHostKeyChecking=accept-new]
  checks:
    disk: {warn: 80, crit: 90}
    systemd: {ignore: [motd-news.service]}
groups:
  web:
    hosts: [web01, web02]
    port: 2222
    checks:
      ports: {expected: [22, 80]}
  db:
    hosts: [db01, web02]
    checks:
      disk: {warn: 70}
      ports: {expected: [22, 5432]}
hosts:
  web02:
    user: admin
    checks:
      disk: {crit: 95}
  backup01: {}
"""


def hosts_by_name(text=INVENTORY):
    return {h.name: h for h in parse_inventory(yaml.safe_load(text))}


def test_hosts_keep_file_order():
    names = [h.name for h in parse_inventory(yaml.safe_load(INVENTORY))]
    assert names == ["web01", "web02", "db01", "backup01"]


def test_defaults_group_and_host_are_merged():
    web01 = hosts_by_name()["web01"]
    assert web01.groups == ["web"]
    assert web01.ssh == {
        "user": "opskit",
        "port": 2222,
        "options": ["StrictHostKeyChecking=accept-new"],
    }
    assert web01.checks["disk"] == {"warn": 80, "crit": 90}
    assert web01.checks["ports"] == {"expected": [22, 80]}
    assert web01.checks["systemd"] == {"ignore": ["motd-news.service"]}


def test_host_in_two_groups_later_group_and_host_win():
    web02 = hosts_by_name()["web02"]
    assert web02.groups == ["web", "db"]
    assert web02.ssh["user"] == "admin"  # hosts section beats defaults
    assert web02.ssh["port"] == 2222  # from group web
    assert web02.checks["disk"] == {"warn": 70, "crit": 95}  # merged per key
    assert web02.checks["ports"] == {"expected": [22, 5432]}  # lists are replaced


def test_host_listed_only_in_hosts_section():
    backup01 = hosts_by_name()["backup01"]
    assert backup01.groups == []
    assert backup01.ssh["user"] == "opskit"


def test_select_by_group_and_name():
    hosts = parse_inventory(yaml.safe_load(INVENTORY))
    assert [h.name for h in select(hosts)] == ["web01", "web02", "db01", "backup01"]
    assert [h.name for h in select(hosts, groups=["db"])] == ["web02", "db01"]
    assert [h.name for h in select(hosts, ["web"], ["backup01"])] == ["web01", "web02", "backup01"]


@pytest.mark.parametrize(
    "text",
    [
        "- web01\n- web02\n",  # root is not a mapping
        "servers: {}\n",  # unknown top-level key
        "groups: [web01]\n",  # section is not a mapping
        "groups: {web: {hosts: [web01], usr: opskit}}\n",  # unknown key in a section
        "hosts: {web01: {checks: {dsik: {warn: 1}}}}\n",  # unknown check
        "hosts: {web01: {checks: {disk: 70}}}\n",  # check config is not a mapping
        "groups: {web: {hosts: web01}}\n",  # hosts is not a list
        "groups: {web: {hosts: [web01, 42]}}\n",  # host name is not a string
        "defaults: {user: opskit}\n",  # no hosts at all
        "hosts: {-oProxyCommand=x: {}}\n",  # would be read by ssh as an option
        "defaults: {options: StrictHostKeyChecking=no}\nhosts: {a: {}}\n",  # options not a list
    ],
)
def test_invalid_inventories_are_rejected(text):
    with pytest.raises(InventoryError):
        parse_inventory(yaml.safe_load(text))


def test_load_inventory_errors(tmp_path):
    with pytest.raises(InventoryError):
        load_inventory(str(tmp_path / "missing.yaml"))
    bad = tmp_path / "bad.yaml"
    bad.write_text("hosts: [unclosed\n")
    with pytest.raises(InventoryError):
        load_inventory(str(bad))


@pytest.mark.parametrize("name", ["hosts.yaml", "hosts-biohpc.yaml"])
def test_example_inventories_are_valid(name):
    from pathlib import Path

    hosts = load_inventory(str(Path(__file__).parents[1] / "examples" / name))
    assert hosts
