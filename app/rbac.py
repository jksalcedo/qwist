"""Central RBAC enforcement.

``has_permission`` is the single source of truth. It joins the live
``user_roles`` -> ``role_permissions`` tables on every call, checks that the
user is still active, and denies anything not explicitly granted. No UI code is
trusted for authorization.
"""

from __future__ import annotations

import sqlite3

from app.errors import AuthorizationError
from app.security import audit


def get_user(conn: sqlite3.Connection, user_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()


def get_user_roles(conn: sqlite3.Connection, user_id: str) -> list[str]:
    rows = conn.execute(
        """
        SELECT r.id
        FROM user_roles ur
        JOIN roles r ON r.id = ur.role_id
        WHERE ur.user_id = ?
        ORDER BY r.id
        """,
        (user_id,),
    ).fetchall()
    return [row["id"] for row in rows]


def get_user_permissions(conn: sqlite3.Connection, user_id: str) -> set[str]:
    rows = conn.execute(
        """
        SELECT DISTINCT p.id
        FROM users u
        JOIN user_roles ur ON ur.user_id = u.id
        JOIN role_permissions rp ON rp.role_id = ur.role_id
        JOIN permissions p ON p.id = rp.permission_id
        WHERE u.id = ? AND u.is_active = 1
        """,
        (user_id,),
    ).fetchall()
    return {row["id"] for row in rows}


def has_permission(
    conn: sqlite3.Connection, user_id: str | None, permission: str
) -> bool:
    if not user_id or not permission:
        return False
    row = conn.execute(
        """
        SELECT 1
        FROM users u
        JOIN user_roles ur ON ur.user_id = u.id
        JOIN role_permissions rp ON rp.role_id = ur.role_id
        JOIN permissions p ON p.id = rp.permission_id
        WHERE u.id = ? AND u.is_active = 1 AND p.id = ?
        LIMIT 1
        """,
        (user_id, permission),
    ).fetchone()
    return row is not None


def require_permission(
    conn: sqlite3.Connection,
    user_id: str,
    permission: str,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    reason: str = "",
) -> None:
    if has_permission(conn, user_id, permission):
        return

    roles = get_user_roles(conn, user_id)
    audit.append_event(
        conn,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_user_id=user_id,
        actor_role=",".join(roles) or None,
        decision="DENY",
        outcome="DENIED",
        reason=reason or f"Missing permission {permission}",
        metadata={"required_permission": permission},
    )
    raise AuthorizationError()


def roles_exist(conn: sqlite3.Connection, role_ids: list[str]) -> bool:
    if not role_ids:
        return False
    rows = conn.execute("SELECT id FROM roles").fetchall()
    known = {row["id"] for row in rows}
    requested = set(role_ids)
    return requested.issubset(known)


def active_admin_count(
    conn: sqlite3.Connection, *, excluding_user_id: str | None = None
) -> int:
    if excluding_user_id:
        row = conn.execute(
            """
            SELECT COUNT(DISTINCT u.id) AS n
            FROM users u
            JOIN user_roles ur ON ur.user_id = u.id
            WHERE u.is_active = 1 AND ur.role_id = 'Admin' AND u.id != ?
            """,
            (excluding_user_id,),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT COUNT(DISTINCT u.id) AS n
            FROM users u
            JOIN user_roles ur ON ur.user_id = u.id
            WHERE u.is_active = 1 AND ur.role_id = 'Admin'
            """
        ).fetchone()
    return int(row["n"])


def is_active_admin(conn: sqlite3.Connection, user_id: str) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM users u
        JOIN user_roles ur ON ur.user_id = u.id
        WHERE u.id = ? AND u.is_active = 1 AND ur.role_id = 'Admin'
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()
    return row is not None
