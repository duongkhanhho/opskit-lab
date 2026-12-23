"""Parse df -P output (POSIX format: exactly one line per filesystem)."""

# Filesystems that say nothing about this host's own disks:
# - tmpfs, devtmpfs: live in RAM, the memory check covers them.
# - squashfs: read-only images (snaps), always 100% full by design.
# - efivarfs: firmware variables, not storage.
# - overlay: a container's view of a disk that df already lists.
# - virtiofs: a folder shared from the hypervisor host (e.g. OrbStack's /mnt/mac);
#   its usage is the host's disk, not this machine's.
EXCLUDE = "-x tmpfs -x devtmpfs -x squashfs -x efivarfs -x overlay -x virtiofs"

# df can hang forever on a dead NFS server. All checks of a host share one
# connection, so one hung df would block them all: give up after 10 seconds.
TIMEOUT = "timeout 10"


def parse_df(output: str) -> list[tuple[str, int | None]]:
    """Return [(mount point, % used)], with None when the filesystem reports no figure.

    A device mounted at several places (bind mounts, btrfs subvolumes) is the same
    filesystem with the same numbers, so only its first mount point is kept; otherwise
    one full disk would raise one alert per mount.
    """
    rows = []
    seen_devices = set()
    for line in output.strip().splitlines()[1:]:
        fields = line.split()
        if len(fields) < 6:
            continue
        device = fields[0]
        if device in seen_devices:
            continue
        seen_devices.add(device)
        pct_field = fields[4]
        mount = " ".join(fields[5:])  # mount points may contain spaces
        pct = None if pct_field == "-" else int(pct_field.rstrip("%"))
        rows.append((mount, pct))
    return rows
