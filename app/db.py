"""SQLite connection management and schema initialization.

The project uses SQLite in WAL mode with foreign keys enabled. Every query in
the service layer is parameterized; this module never builds SQL from user
input.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app import config

SCHEMA_PATH = config.PROJECT_ROOT / "data" / "schema.sql"


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection.

    ``isolation_level=None`` puts sqlite3 in autocommit mode so the explicit
    ``transaction()`` helper can choose ``BEGIN IMMEDIATE`` for write paths.
    """

    if path is None:
        db_file = config.db_path()
    elif str(path) == ":memory:":
        db_file = ":memory:"
    else:
        db_file = Path(path).expanduser().resolve()

    if db_file != ":memory:":
        Path(db_file).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_file), timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def open_db(path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = connect(path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Serialize a write unit, rolling back on any exception."""

    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def init_db(
    path: str | Path | None = None,
    *,
    schema_path: str | Path | None = None,
) -> None:
    """Create missing tables, roles, permissions, and audit triggers."""

    schema_file = Path(schema_path) if schema_path else SCHEMA_PATH
    sql = schema_file.read_text(encoding="utf-8")
    with open_db(path) as conn:
        conn.executescript(sql)


def integrity_check(path: str | Path | None = None) -> bool:
    with open_db(path) as conn:
        row = conn.execute("PRAGMA integrity_check").fetchone()
    return bool(row and row[0] == "ok")
