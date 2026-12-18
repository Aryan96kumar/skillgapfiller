"""SQLite access layer.

Every query uses parameter placeholders (?) - never string formatting - which
prevents SQL injection.
"""
from contextlib import contextmanager
from datetime import datetime
import os
import re
import sqlite3

from config import Config

IntegrityError = sqlite3.IntegrityError

_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?$")


def _convert_value(val):
    if isinstance(val, str) and _TS_RE.match(val):
        try:
            return datetime.fromisoformat(val)
        except ValueError:
            return val
    return val


def _row_to_dict(row):
    return {k: _convert_value(row[k]) for k in row.keys()}


class _DictCursor:
    """Thin wrapper around sqlite3.Cursor returning dicts with parsed timestamps."""

    def __init__(self, cur):
        self._cur = cur

    def execute(self, sql, params=()):
        return self._cur.execute(sql, params or ())

    def fetchall(self):
        return [_row_to_dict(r) for r in self._cur.fetchall()]

    def fetchone(self):
        row = self._cur.fetchone()
        return _row_to_dict(row) if row is not None else None

    @property
    def lastrowid(self):
        return self._cur.lastrowid

    def close(self):
        self._cur.close()


def get_connection():
    db_dir = os.path.dirname(os.path.abspath(Config.DB_PATH))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(Config.DB_PATH, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def query(sql, params=None, one=False):
    """Run a SELECT. Returns a list of dicts, or a single dict/None when one=True."""
    conn = get_connection()
    try:
        cur = conn.execute(sql, params or ())
        rows = [_row_to_dict(r) for r in cur.fetchall()]
        cur.close()
        if one:
            return rows[0] if rows else None
        return rows
    finally:
        conn.close()


def execute(sql, params=None):
    """Run INSERT/UPDATE/DELETE and commit. Returns lastrowid."""
    conn = get_connection()
    try:
        cur = conn.execute(sql, params or ())
        conn.commit()
        last_id = cur.lastrowid
        cur.close()
        return last_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def transaction():
    """Group several statements in one transaction.

        with transaction() as cur:
            cur.execute(...)
    """
    conn = get_connection()
    try:
        cur = _DictCursor(conn.cursor())
        yield cur
        conn.commit()
        cur.close()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def log_progress(user_id, event_type, description, skill_id=None, level=None, task_id=None, cur=None):
    """Insert an activity row into learning_progress."""
    sql = ("INSERT INTO learning_progress (user_id, event_type, skill_id, level_snapshot, task_id, description) "
           "VALUES (?,?,?,?,?,?)")
    args = (user_id, event_type, skill_id, level, task_id, description[:300])
    if cur is not None:
        cur.execute(sql, args)
    else:
        execute(sql, args)


__all__ = ["IntegrityError", "get_connection", "query", "execute", "transaction", "log_progress", "sqlite3"]
