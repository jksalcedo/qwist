"""Tamper-evident audit chain using HMAC-SHA256.

Each row's MAC covers the row contents plus the previous row's MAC, forming a
hash chain. ``verify_chain`` recomputes the entire chain and reports the first
break. Metadata is redacted before storage so passwords, tokens, and email
addresses never enter the log.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from typing import Any

from app import config, db
from app.validation import utc_now

GENESIS_HASH = "0" * 64
CHAIN_FIELDS = (
    "id",
    "ts",
    "actor_user_id",
    "actor_role",
    "action",
    "resource_type",
    "resource_id",
    "decision",
    "outcome",
    "reason",
    "metadata_json",
    "prev_hash",
)
SENSITIVE_METADATA_KEYS = {
    "password",
    "password_hash",
    "new_password",
    "current_password",
    "token",
    "jwt",
    "secret",
    "email",
    "email_enc",
    "display_name",
    "username",
    "authorization",
}


def _canonical(event: dict[str, Any]) -> bytes:
    payload = {field: event.get(field) for field in CHAIN_FIELDS}
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _sign(event: dict[str, Any]) -> str:
    key = config.get_settings().audit_key
    return hmac.new(key, _canonical(event), hashlib.sha256).hexdigest()


def _redact_metadata(metadata: dict[str, Any] | None) -> str:
    if not isinstance(metadata, dict) or not metadata:
        return "{}"
    clean: dict[str, Any] = {}
    for key, value in metadata.items():
        key_text = str(key)
        if key_text.lower() in SENSITIVE_METADATA_KEYS:
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            if isinstance(value, str) and len(value) > 120:
                value = value[:120]
            clean[key_text] = value
        elif isinstance(value, (list, tuple)):
            clean[key_text] = [
                item
                for item in value
                if isinstance(item, (str, int, float, bool)) or item is None
            ][:20]
    return json.dumps(clean, sort_keys=True, separators=(",", ":"))


def append_event(
    conn: sqlite3.Connection,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_user_id: str | None = None,
    actor_role: str | None = None,
    decision: str = "ALLOW",
    outcome: str = "SUCCESS",
    reason: str = "",
    metadata: dict[str, Any] | None = None,
) -> int:
    """Append one audit event and return its sequence number.

    If the caller is not already in a transaction this opens one, so the
    previous-hash read and the insert are serialized.
    """

    if not conn.in_transaction:
        with db.transaction(conn):
            return append_event(
                conn,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                decision=decision,
                outcome=outcome,
                reason=reason,
                metadata=metadata,
            )

    if decision not in {"ALLOW", "DENY"}:
        raise ValueError("decision must be ALLOW or DENY")

    previous = conn.execute(
        "SELECT entry_hmac FROM audit_events ORDER BY id DESC LIMIT 1"
    ).fetchone()
    prev_hash = previous["entry_hmac"] if previous else GENESIS_HASH

    next_row = conn.execute(
        "SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM audit_events"
    ).fetchone()
    event_id = int(next_row["next_id"])

    event = {
        "id": event_id,
        "ts": utc_now(),
        "actor_user_id": actor_user_id,
        "actor_role": actor_role,
        "action": action[:80],
        "resource_type": resource_type[:40],
        "resource_id": (str(resource_id)[:80] if resource_id else None),
        "decision": decision,
        "outcome": outcome[:40],
        "reason": reason[:300],
        "metadata_json": _redact_metadata(metadata),
        "prev_hash": prev_hash,
    }
    event["entry_hmac"] = _sign(event)

    conn.execute(
        """
        INSERT INTO audit_events (
            id, ts, actor_user_id, actor_role, action, resource_type,
            resource_id, decision, outcome, reason, metadata_json,
            prev_hash, entry_hmac
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event["id"],
            event["ts"],
            event["actor_user_id"],
            event["actor_role"],
            event["action"],
            event["resource_type"],
            event["resource_id"],
            event["decision"],
            event["outcome"],
            event["reason"],
            event["metadata_json"],
            event["prev_hash"],
            event["entry_hmac"],
        ),
    )
    return event_id


def verify_chain(conn: sqlite3.Connection) -> dict[str, Any]:
    """Recompute the chain and return a machine-readable result."""

    rows = conn.execute(
        """
        SELECT id, ts, actor_user_id, actor_role, action, resource_type,
               resource_id, decision, outcome, reason, metadata_json,
               prev_hash, entry_hmac
        FROM audit_events ORDER BY id ASC
        """
    ).fetchall()

    previous_hash = GENESIS_HASH
    for row in rows:
        event = dict(row)
        if event["prev_hash"] != previous_hash:
            return {
                "ok": False,
                "entries": len(rows),
                "broken_at": event["id"],
                "message": "Audit chain linkage is broken.",
            }
        expected = _sign(event)
        if not hmac.compare_digest(expected, event["entry_hmac"]):
            return {
                "ok": False,
                "entries": len(rows),
                "broken_at": event["id"],
                "message": "Audit entry signature does not match its contents.",
            }
        previous_hash = event["entry_hmac"]

    return {
        "ok": True,
        "entries": len(rows),
        "broken_at": None,
        "message": "Audit chain is intact.",
    }
