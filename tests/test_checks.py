from pathlib import Path

import pytest

from opskit.checks import disk, inodes, load, memory
from opskit.checks.base import Status, grade

FIXTURES = Path(__file__).parent / "fixtures"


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
