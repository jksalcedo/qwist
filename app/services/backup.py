"""Consistent SQLite backup and restore with audit-chain validation."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from app import config
from app.errors import ConflictError, NotFoundError
from app.security.audit import verify_chain


def _readonly_connection(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def backup_database(
    destination: str | Path,
    *,
    source: str | Path | None = None,
) -> dict:
    source_path = Path(source) if source else config.db_path()
    if not source_path.is_file():
        raise NotFoundError()
    destination = Path(destination).expanduser().resolve()
    if source_path.resolve() == destination:
        raise ConflictError("Backup destination must differ from the live database.")
    destination.parent.mkdir(parents=True, exist_ok=True)

    src = sqlite3.connect(str(source_path), timeout=15)
    src.row_factory = sqlite3.Row
    try:
        src.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        dst = sqlite3.connect(str(destination))
        try:
            src.backup(dst)
            dst.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            dst.close()
        check = src.execute("PRAGMA integrity_check").fetchone()
        chain = verify_chain(src)
    finally:
        src.close()

    if not check or check[0] != "ok":
        raise ConflictError("Backup integrity check failed.")
    if not chain["ok"]:
        raise ConflictError("Refusing to certify a backup with a broken audit chain.")
    try:
        os.chmod(destination, 0o600)
    except OSError:
        pass
    return {
        "ok": True,
        "backup": str(destination),
        "bytes": destination.stat().st_size,
        "audit_entries": chain["entries"],
        "integrity": "ok",
    }


def restore_database(
    source: str | Path,
    *,
    destination: str | Path | None = None,
) -> dict:
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_file():
        raise NotFoundError()
    destination_path = (
        Path(destination).expanduser().resolve()
        if destination
        else config.db_path()
    )
    if source_path == destination_path:
        raise ConflictError("Restore source must differ from the live database.")

    src = _readonly_connection(source_path)
    try:
        check = src.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise ConflictError("Restore source failed the integrity check.")
        chain = verify_chain(src)
        if not chain["ok"]:
            raise ConflictError("Restore source has a broken audit chain.")

        destination_path.parent.mkdir(parents=True, exist_ok=True)
        dst = sqlite3.connect(str(destination_path))
        try:
            src.backup(dst)
            dst.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            dst.close()
    finally:
        src.close()

    verify = _readonly_connection(destination_path)
    try:
        restored_chain = verify_chain(verify)
        restored_check = verify.execute("PRAGMA integrity_check").fetchone()
    finally:
        verify.close()

    if not restored_check or restored_check[0] != "ok" or not restored_chain["ok"]:
        raise ConflictError("Restored database failed validation.")
    try:
        os.chmod(destination_path, 0o600)
    except OSError:
        pass
    return {
        "ok": True,
        "restored_to": str(destination_path),
        "audit_entries": restored_chain["entries"],
        "integrity": "ok",
    }
