"""Audit retrieval and chain verification services."""

from __future__ import annotations

import sqlite3

from app import db, rbac
from app.security import audit
from app.serializers import public_audit
from app.services import auth


def list_events(
    conn: sqlite3.Connection,
    token: str,
    *,
    limit: int = 100,
    decision: str | None = None,
    action: str | None = None,
) -> list[dict]:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "audit:read",
        action="AUDIT_READ",
        resource_type="audit",
    )
    try:
        bounded_limit = max(1, min(int(limit), 500))
    except (TypeError, ValueError):
        bounded_limit = 100
    decision_filter = decision if decision in {"ALLOW", "DENY"} else None
    action_filter = action if action else None

    rows = conn.execute(
        """
        SELECT * FROM audit_events
        WHERE (? IS NULL OR decision = ?)
          AND (? IS NULL OR action = ?)
        ORDER BY id DESC
        LIMIT ?
        """,
        (decision_filter, decision_filter, action_filter, action_filter, bounded_limit),
    ).fetchall()
    return [public_audit(row) for row in rows]


def verify(conn: sqlite3.Connection, token: str) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "audit:verify",
        action="AUDIT_VERIFY",
        resource_type="audit",
    )
    result = audit.verify_chain(conn)
    with db.transaction(conn):
        audit.append_event(
            conn,
            action="AUDIT_VERIFY",
            resource_type="audit",
            actor_user_id=session["user_id"],
            actor_role=",".join(session["roles"]) or None,
            decision="ALLOW",
            outcome="INTACT" if result["ok"] else "TAMPERED",
            reason=result["message"],
            metadata={"entries": result["entries"], "broken_at": result["broken_at"]},
        )
    return result
