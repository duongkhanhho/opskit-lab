from . import disk, inodes, load, memory

ALL = {m.NAME: m for m in (load, memory, disk, inodes)}
