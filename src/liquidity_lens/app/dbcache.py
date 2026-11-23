"""Cache stamp of the database for the dashboard.

The dashboard caches query results (st.cache_data) under a key that contains this stamp: the size and modification time of the database file and of its
-wal file (in WAL mode a commit grows the -wal file and leaves the main file alone until a checkpoint). While the collector writes, the stamp changes
and the cache is dropped, so live data and the session replay stay right; when nothing writes, results stay cached for as long as the process lives.
"""
from __future__ import annotations

import os
from pathlib import Path


def db_stamp(path: str | Path) -> tuple:
    """((mtime_ns, size) of the database file, (mtime_ns, size) of its -wal file); None for a file that does not exist."""
    out = []
    for p in (str(path), str(path) + "-wal"):
        try:
            st = os.stat(p)
            # an EMPTY -wal file (what opening a WAL database leaves behind) counts as no file: opening the database to read it must not change the stamp
            out.append(None if p.endswith("-wal") and st.st_size == 0 else (st.st_mtime_ns, st.st_size))
        except OSError:
            out.append(None)
    return tuple(out)
