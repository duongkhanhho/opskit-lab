from pathlib import Path

import pytest

from opskit.checks import cert_expiry, deleted_open, disk, inodes, load, memory, ports, systemd
from opskit.checks.base import Status, grade

FIXTURES = Path(__file__).parent / "fixtures"
REPO = Path(__file__).parents[1]


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


@pytest.mark.parametrize(
    ("value", "expected"),
    [(79, Status.OK), (80, Status.WARNING), (89.9, Status.WARNING), (90, Status.CRITICAL)],
)
def test_grade_higher_is_worse(value, expected):
    assert grade(value, 80, 90) is expected


def test_grade_lower_is_worse():
    assert grade(50, 15, 5, higher_is_worse=False) is Status.OK
    assert grade(10, 15, 5, higher_is_worse=False) is Status.WARNING
    assert grade(5, 15, 5, higher_is_worse=False) is Status.CRITICAL


def test_load_normal():
    [result] = load.parse(fixture("load/normal.txt"), load.DEFAULTS)
    assert result.status is Status.OK
    assert result.metrics["cpus"] == 4


def test_load_overloaded():
    [result] = load.parse(fixture("load/overloaded.txt"), load.DEFAULTS)
    assert result.status is Status.CRITICAL


def test_memory_uses_memavailable_not_memfree():
    # MemFree is only about 6% but MemAvailable is about 72%: most of the RAM is page cache
    [result] = memory.parse(fixture("meminfo/normal.txt"), memory.DEFAULTS)
    assert result.status is Status.OK


def test_memory_low():
    [result] = memory.parse(fixture("meminfo/low.txt"), memory.DEFAULTS)
    assert result.status is Status.CRITICAL


def test_disk_one_result_per_mount():
    results = disk.parse(fixture("df/full.txt"), disk.DEFAULTS)
    assert {r.target: r.status for r in results} == {
        "/": Status.CRITICAL,
        "/data": Status.WARNING,
        "/mnt/my disk": Status.OK,
    }


def test_disk_threshold_override():
    results = disk.parse(fixture("df/normal.txt"), {"warn": 30, "crit": 95})
    assert {r.target: r.status for r in results}["/"] is Status.WARNING


def test_inodes_dynamic_filesystem_is_not_an_error():
    results = inodes.parse(fixture("df/inodes_btrfs.txt"), inodes.DEFAULTS)
    assert all(r.status is Status.OK for r in results)


def test_inodes_exhausted():
    results = inodes.parse(fixture("df/inodes_exhausted.txt"), inodes.DEFAULTS)
    assert max(r.status for r in results) is Status.CRITICAL


def test_memory_without_memavailable_is_unknown():
    # Kernels older than 3.14 do not report MemAvailable; MemFree would be misleading.
    [result] = memory.parse(fixture("meminfo/old_kernel.txt"), memory.DEFAULTS)
    assert result.status is Status.UNKNOWN


def test_disk_empty_output_is_unknown():
    header = "Filesystem     1024-blocks     Used Available Capacity Mounted on\n"
    [result] = disk.parse(header, disk.DEFAULTS)
    assert result.status is Status.UNKNOWN


def test_disk_reports_a_bind_mounted_device_once():
    output = (
        "Filesystem 1024-blocks Used Available Capacity Mounted on\n"
        "/dev/vdb1  100 95 5 95% /\n"
        "/dev/vdb1  100 95 5 95% /mnt/machines/lab\n"
        "/dev/vdc1  100 10 90 10% /data\n"
    )
    results = disk.parse(output, disk.DEFAULTS)
    assert [r.target for r in results] == ["/", "/data"]


@pytest.mark.parametrize("check", [disk, inodes])
def test_df_commands_time_out_and_skip_shared_filesystems(check):
    cmd = check.command(check.DEFAULTS)
    assert cmd.startswith("timeout 10 df -P")
    assert "-x virtiofs" in cmd and "-x overlay" in cmd


# --- systemd ---------------------------------------------------------------------


def test_systemd_no_failed_units():
    [result] = systemd.parse(fixture("systemd/none.txt"), systemd.DEFAULTS)
    assert result.status is Status.OK


def test_systemd_failed_units():
    [result] = systemd.parse(fixture("systemd/failed.txt"), systemd.DEFAULTS)
    assert result.status is Status.CRITICAL
    assert result.metrics["failed"] == 3
    assert "nginx.service" in result.message


def test_systemd_ignore_list():
    cfg = {"ignore": ["motd-news.service"]}
    [result] = systemd.parse(fixture("systemd/failed.txt"), cfg)
    assert result.metrics["units"] == ["nginx.service", "opskit-backup.service"]


# --- ports -----------------------------------------------------------------------


def ports_result(expected=(), allowed=()):
    cfg = {"expected": list(expected), "allowed": list(allowed)}
    [result] = ports.parse(fixture("ports/listening.txt"), cfg)
    return result


def test_ports_without_policy_only_lists():
    result = ports_result()
    assert result.status is Status.OK
    assert result.metrics["listening"] == [22, 53, 80, 631, 9100]


def test_ports_nothing_listening():
    [result] = ports.parse("", ports.DEFAULTS)
    assert (result.status, result.message) == (Status.OK, "no listening TCP ports")


def test_ports_missing_expected_is_critical():
    result = ports_result(expected=[22, 443])
    assert result.status is Status.CRITICAL
    assert result.metrics["missing"] == [443]


def test_ports_unexpected_exposed_is_warning():
    # 53 and 631 listen on loopback only, so they are not exposed.
    result = ports_result(expected=[22, 80])
    assert result.status is Status.WARNING
    assert result.metrics["unexpected"] == [9100]


def test_ports_allowed_ranges():
    assert ports_result(expected=[22], allowed=["79-81", "9000-9200"]).status is Status.OK


def test_ports_all_allowed():
    assert ports_result(expected=[22, 80], allowed=[9100]).status is Status.OK


# --- deleted_open ----------------------------------------------------------------


def test_deleted_open_none():
    [result] = deleted_open.parse(fixture("deleted_open/none.txt"), deleted_open.DEFAULTS)
    assert result.status is Status.OK
    assert "own processes" not in result.message


def test_deleted_open_counts_each_file_once():
    # The same 2 GiB file is open in two java processes (three fds): it counts once.
    [result] = deleted_open.parse(fixture("deleted_open/held.txt"), deleted_open.DEFAULTS)
    assert result.status is Status.WARNING
    assert result.metrics == {"held_mib": 2098.0, "files": 2}
    assert "/var/lib/app/cache.bin" in result.message
    assert "java[" in result.message


def test_deleted_open_user_mode_says_scope_is_limited():
    [result] = deleted_open.parse(fixture("deleted_open/user_mode.txt"), deleted_open.DEFAULTS)
    assert "own processes only" in result.message


def test_deleted_open_helper_runs_the_same_scan():
    helper = (REPO / "deploy/libexec/deleted-open").read_text()
    assert deleted_open.SCAN in helper


# --- cert_expiry -----------------------------------------------------------------


def test_cert_expiry_enabled_only_with_paths():
    assert not cert_expiry.enabled(cert_expiry.DEFAULTS)
    assert cert_expiry.enabled({**cert_expiry.DEFAULTS, "paths": ["/etc/ssl/a.pem"]})


def test_cert_expiry_mixed():
    results = cert_expiry.parse(fixture("cert_expiry/mixed.txt"), cert_expiry.DEFAULTS)
    assert [(r.target, r.status) for r in results] == [
        ("/etc/ssl/ok.pem", Status.OK),
        ("/etc/ssl/expired.pem", Status.CRITICAL),
        ("/etc/ssl/soon.pem", Status.CRITICAL),
        ("/etc/ssl/broken.pem", Status.UNKNOWN),
    ]
    assert results[0].message == "expires in 90 days"
    assert results[1].message == "expired 7 days ago"


def test_cert_expiry_paths_are_shell_quoted():
    cmd = cert_expiry.command({**cert_expiry.DEFAULTS, "paths": ["/x;rm -rf /"]})
    assert "for p in '/x;rm -rf /'; do" in cmd
