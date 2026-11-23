"""Process-level cache of the read-only queries of the dashboard (no Streamlit import, so a background thread can fill it before the first visitor comes).

A result is kept under the key (database path, stamp of the file and of its -wal file, query name, arguments): while the collector writes, the stamp changes and the
result is asked again; when nothing writes it stays. `call` returns a COPY of the stored frame, so a caller that changes its frame cannot spoil the cache.
At most MAX_ENTRIES results are kept, the least recently used one goes first.
"""
from __future__ import annotations

import threading
from collections import OrderedDict

from liquidity_lens.app import dbcache
from liquidity_lens.app import queries as q

MAX_ENTRIES = 64
_LOCK = threading.Lock()
_MEMO: "OrderedDict[tuple, object]" = OrderedDict()


def _copy(value):
    return value.copy() if hasattr(value, "copy") else value


def cached(path: str, stamp: tuple, name: str, args: tuple = (), kwargs: tuple = ()):
    """Run the query function `name` of app/queries.py on a fresh read-only connection, or return the copy kept for the same key."""
    key = (path, stamp, name, args, kwargs)
    with _LOCK:
        if key in _MEMO:
            _MEMO.move_to_end(key)
            return _copy(_MEMO[key])
    conn = q.connect_ro(path)
    try:
        value = getattr(q, name)(conn, *args, **dict(kwargs))
    finally:
        conn.close()
    with _LOCK:
        _MEMO[key] = value
        _MEMO.move_to_end(key)
        while len(_MEMO) > MAX_ENTRIES:
            _MEMO.popitem(last=False)
    return _copy(value)


def call(path: str, name: str, args: tuple = (), kwargs: tuple = ()):
    return cached(path, dbcache.db_stamp(path), name, args, kwargs)


def clear() -> None:
    with _LOCK:
        _MEMO.clear()
