"""Parse df -P output (POSIX format: exactly one line per filesystem)."""

EXCLUDE = "-x tmpfs -x devtmpfs -x squashfs -x efivarfs"


def parse_df(output: str) -> list[tuple[str, int | None]]:
    """Return [(mount point, % used)], with None when the filesystem reports no figure."""
    rows = []
    for line in output.strip().splitlines()[1:]:
        fields = line.split()
        if len(fields) < 6:
            continue
        pct_field = fields[4]
        mount = " ".join(fields[5:])
        pct = None if pct_field == "-" else int(pct_field.rstrip("%"))
        rows.append((mount, pct))
    return rows
