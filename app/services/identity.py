"""Identity lifecycle: create, list, update, deactivate, roles, resets.

Sensitive operations require the administrator's password again. The last
active Admin cannot be deactivated or demoted, and an administrator cannot
change their own roles (no self-escalation).
"""

from __future__ import annotations

import sqlite3
import uuid

from app import db, rbac
from app.errors import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.security import audit, crypto, passwords
from app.serializers import public_user
from app.services import auth
from app.validation import (
    clean_email,
    clean_password,
    clean_role_ids,
    clean_text,
    clean_username,
    clean_uuid,
    utc_now,
)


def _roles(conn: sqlite3.Connection, user_id: str) -> list[str]:
    return rbac.get_user_roles(conn, user_id)


def _actor_role(session: dict) -> str | None:
    return ",".join(session["roles"]) or None


def _deny(
    conn: sqlite3.Connection,
    session: dict,
    *,
    action: str,
    resource_id: str | None,
    reason: str,
) -> None:
    audit.append_event(
        conn,
        action=action,
        resource_type="user",
        resource_id=resource_id,
        actor_user_id=session["user_id"],
        actor_role=_actor_role(session),
        decision="DENY",
        outcome="DENIED",
        reason=reason,
    )


def _confirm_actor_password(
    conn: sqlite3.Connection,
    session: dict,
    actor_password: str,
    *,
    action: str,
) -> None:
    actor = rbac.get_user(conn, session["user_id"])
    if actor is None or not passwords.verify_password(
        actor_password or "", actor["password_hash"]
    ):
        audit.append_event(
            conn,
            action=action,
            resource_type="user",
            resource_id=session["user_id"],
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="DENY",
            outcome="FAILURE",
            reason="Re-authentication failed",
        )
        raise AuthenticationError()


def list_roles(conn: sqlite3.Connection, token: str) -> list[dict]:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "user:read",
        action="ROLE_LIST",
        resource_type="role",
    )
    rows = conn.execute(
        "SELECT id, name, description FROM roles ORDER BY id"
    ).fetchall()
    return [dict(row) for row in rows]


def list_users(conn: sqlite3.Connection, token: str) -> list[dict]:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "user:read",
        action="USER_LIST",
        resource_type="user",
    )
    rows = conn.execute("SELECT * FROM users ORDER BY username").fetchall()
    return [
        public_user(row, _roles(conn, row["id"]), reveal_pii=False)
        for row in rows
    ]


def get_user(conn: sqlite3.Connection, token: str, user_id: str) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "user:read",
        action="USER_READ",
        resource_type="user",
        resource_id=user_id,
    )
    user_id = clean_uuid(user_id, field="user id")
    row = rbac.get_user(conn, user_id)
    if row is None:
        raise NotFoundError()
    return public_user(row, _roles(conn, user_id), reveal_pii=False)


def reveal_email(conn: sqlite3.Connection, token: str, user_id: str) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "user:read_pii",
        action="USER_PII_READ",
        resource_type="user",
        resource_id=user_id,
    )
    user_id = clean_uuid(user_id, field="user id")
    row = rbac.get_user(conn, user_id)
    if row is None:
        raise NotFoundError()
    with db.transaction(conn):
        audit.append_event(
            conn,
            action="USER_PII_READ",
            resource_type="user",
            resource_id=user_id,
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Confidential field revealed",
        )
    return {
        "id": user_id,
        "email": crypto.decrypt_field(row["email_enc"]),
        "classification": "Confidential",
    }


def create_user(
    conn: sqlite3.Connection,
    token: str,
    *,
    username: str,
    display_name: str,
    email: str,
    password: str,
    role_ids: list[str],
    actor_password: str,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "user:create",
        action="USER_CREATE",
        resource_type="user",
    )
    _confirm_actor_password(conn, session, actor_password, action="USER_CREATE")

    username = clean_username(username)
    display_name = clean_text(display_name, field="display name", max_length=80)
    email = clean_email(email)
    password = clean_password(
        password, username=username, display_name=display_name
    )
    role_ids = clean_role_ids(role_ids)
    if not rbac.roles_exist(conn, role_ids):
        raise ValidationError("Unknown role selected.")

    existing = conn.execute(
        "SELECT 1 FROM users WHERE username = ? COLLATE NOCASE", (username,)
    ).fetchone()
    if existing:
        raise ConflictError("That username is already in use.")

    user_id = str(uuid.uuid4())
    now = utc_now()
    try:
        with db.transaction(conn):
            conn.execute(
                """
                INSERT INTO users (
                    id, username, display_name, email_enc, password_hash,
                    is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    user_id,
                    username,
                    display_name,
                    crypto.encrypt_field(email),
                    passwords.hash_password(password),
                    now,
                    now,
                ),
            )
            for role_id in role_ids:
                conn.execute(
                    "INSERT INTO user_roles (user_id, role_id, granted_at) VALUES (?, ?, ?)",
                    (user_id, role_id, now),
                )
            audit.append_event(
                conn,
                action="USER_CREATE",
                resource_type="user",
                resource_id=user_id,
                actor_user_id=session["user_id"],
                actor_role=_actor_role(session),
                decision="ALLOW",
                outcome="SUCCESS",
                reason="User account created",
                metadata={"roles": role_ids},
            )
    except sqlite3.IntegrityError as exc:
        raise ConflictError("That username is already in use.") from exc

    row = rbac.get_user(conn, user_id)
    if row is None:
        raise NotFoundError()
    return public_user(row, _roles(conn, user_id), reveal_pii=True)


def update_user(
    conn: sqlite3.Connection,
    token: str,
    user_id: str,
    *,
    display_name: str | None = None,
    email: str | None = None,
    actor_password: str,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "user:update",
        action="USER_UPDATE",
        resource_type="user",
        resource_id=user_id,
    )
    _confirm_actor_password(conn, session, actor_password, action="USER_UPDATE")

    user_id = clean_uuid(user_id, field="user id")
    row = rbac.get_user(conn, user_id)
    if row is None:
        raise NotFoundError()

    clean_display = (
        clean_text(display_name, field="display name", max_length=80)
        if display_name is not None
        else None
    )
    clean_mail = clean_email(email) if email is not None else None
    if clean_display is None and clean_mail is None:
        raise ValidationError("No changes were supplied.")

    now = utc_now()
    with db.transaction(conn):
        if clean_display is not None:
            conn.execute(
                "UPDATE users SET display_name = ?, updated_at = ? WHERE id = ?",
                (clean_display, now, user_id),
            )
        if clean_mail is not None:
            conn.execute(
                "UPDATE users SET email_enc = ?, updated_at = ? WHERE id = ?",
                (crypto.encrypt_field(clean_mail), now, user_id),
            )
        audit.append_event(
            conn,
            action="USER_UPDATE",
            resource_type="user",
            resource_id=user_id,
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="User profile updated",
        )
    updated = rbac.get_user(conn, user_id)
    if updated is None:
        raise NotFoundError()
    return public_user(updated, _roles(conn, user_id), reveal_pii=True)

def delete_user(
    conn: sqlite3.Connection,
    token: str,
    user_id: str,
    *,
    actor_password: str,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "user:delete",
        action="USER_DELETE",
        resource_type="user",
        resource_id=user_id,
    )
    _confirm_actor_password(conn, session, actor_password, action="USER_DELETE")

    user_id = clean_uuid(user_id, field="user id")
    if user_id == session["user_id"]:
        _deny(
            conn,
            session,
            action="USER_DELETE",
            resource_id=user_id,
            reason="Self-deletion blocked",
        )
    row = rbac.get_user(conn, user_id)
    if row is None:
        raise NotFoundError()

    with db.transaction(conn):
        try:
            conn.execute(
                "DELETE FROM users WHERE id = ?",
                (user_id,),
            )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                "User owns courses or questions and cannot be deleted; deactivate instead"
            ) from exc
        audit.append_event(
            conn,
            action="USER_DELETE",
            resource_type="user",
            resource_id=user_id,
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="User deleted",
        )
    return {"id": row["id"], "username": row["username"], "deleted": True}

def set_user_active(
    conn: sqlite3.Connection,
    token: str,
    user_id: str,
    *,
    active: bool,
    actor_password: str,
) -> dict:
    session = auth.resolve_session(conn, token)
    permission = "user:reactivate" if active else "user:deactivate"
    action = "USER_REACTIVATE" if active else "USER_DEACTIVATE"
    rbac.require_permission(
        conn,
        session["user_id"],
        permission,
        action=action,
        resource_type="user",
        resource_id=user_id,
    )
    _confirm_actor_password(conn, session, actor_password, action=action)

    user_id = clean_uuid(user_id, field="user id")
    if user_id == session["user_id"]:
        _deny(
            conn,
            session,
            action=action,
            resource_id=user_id,
            reason="Self account-status change blocked",
        )
        raise ConflictError("You cannot change your own account status.")
    target = rbac.get_user(conn, user_id)
    if target is None:
        raise NotFoundError()

    if not active and rbac.is_active_admin(conn, user_id):
        if rbac.active_admin_count(conn, excluding_user_id=user_id) == 0:
            _deny(
                conn,
                session,
                action=action,
                resource_id=user_id,
                reason="Last active Admin cannot be deactivated",
            )
            raise ConflictError("The last active Admin cannot be deactivated.")

    with db.transaction(conn):
        conn.execute(
            """
            UPDATE users
            SET is_active = ?, token_version = token_version + 1, updated_at = ?
            WHERE id = ?
            """,
            (1 if active else 0, utc_now(), user_id),
        )
        audit.append_event(
            conn,
            action=action,
            resource_type="user",
            resource_id=user_id,
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Account activated" if active else "Account deactivated",
        )
    updated = rbac.get_user(conn, user_id)
    if updated is None:
        raise NotFoundError()
    return public_user(updated, _roles(conn, user_id), reveal_pii=True)


def set_user_roles(
    conn: sqlite3.Connection,
    token: str,
    user_id: str,
    *,
    role_ids: list[str],
    actor_password: str,
) -> dict:
    session = auth.resolve_session(conn, token)
    user_id = clean_uuid(user_id, field="user id")
    role_ids = clean_role_ids(role_ids)

    target = rbac.get_user(conn, user_id)
    if target is None:
        raise NotFoundError()
    if not rbac.roles_exist(conn, role_ids):
        raise ValidationError("Unknown role selected.")

    current = set(_roles(conn, user_id))
    requested = set(role_ids)
    added = sorted(requested - current)
    removed = sorted(current - requested)

    # Authorization comes before the no-op shortcut: even a request that
    # happens to match current roles must pass the role:assign check.
    rbac.require_permission(
        conn,
        session["user_id"],
        "role:assign",
        action="ROLE_ASSIGN",
        resource_type="user",
        resource_id=user_id,
    )
    if removed:
        rbac.require_permission(
            conn,
            session["user_id"],
            "role:revoke",
            action="ROLE_REVOKE",
            resource_type="user",
            resource_id=user_id,
        )

    if user_id == session["user_id"]:
        _deny(
            conn,
            session,
            action="ROLE_CHANGE",
            resource_id=user_id,
            reason="Self role change blocked",
        )
        raise ConflictError("You cannot change your own roles.")
    if not added and not removed:
        return {
            "ok": True,
            "user": public_user(target, _roles(conn, user_id), reveal_pii=False),
            "message": "Roles unchanged.",
        }

    _confirm_actor_password(conn, session, actor_password, action="ROLE_CHANGE")

    if (
        target["is_active"]
        and "Admin" in current
        and "Admin" not in requested
        and rbac.active_admin_count(conn, excluding_user_id=user_id) == 0
    ):
        _deny(
            conn,
            session,
            action="ROLE_CHANGE",
            resource_id=user_id,
            reason="Last active Admin cannot be demoted",
        )
        raise ConflictError("The last active Admin cannot be demoted.")

    now = utc_now()
    with db.transaction(conn):
        conn.execute("DELETE FROM user_roles WHERE user_id = ?", (user_id,))
        for role_id in role_ids:
            conn.execute(
                "INSERT INTO user_roles (user_id, role_id, granted_at) VALUES (?, ?, ?)",
                (user_id, role_id, now),
            )
        conn.execute(
            "UPDATE users SET updated_at = ? WHERE id = ?", (now, user_id)
        )
        audit.append_event(
            conn,
            action="ROLE_CHANGE",
            resource_type="user",
            resource_id=user_id,
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="User roles replaced",
            metadata={"added": added, "removed": removed},
        )
    updated = rbac.get_user(conn, user_id)
    if updated is None:
        raise NotFoundError()
    return public_user(updated, _roles(conn, user_id), reveal_pii=False)


def reset_password(
    conn: sqlite3.Connection,
    token: str,
    user_id: str,
    *,
    new_password: str,
    actor_password: str,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "user:reset_password",
        action="PASSWORD_RESET",
        resource_type="user",
        resource_id=user_id,
    )
    _confirm_actor_password(conn, session, actor_password, action="PASSWORD_RESET")

    user_id = clean_uuid(user_id, field="user id")
    if user_id == session["user_id"]:
        _deny(
            conn,
            session,
            action="PASSWORD_RESET",
            resource_id=user_id,
            reason="Use self-service password change for own account",
        )
        raise ConflictError("Use the self-service password change for your own account.")
    target = rbac.get_user(conn, user_id)
    if target is None:
        raise NotFoundError()

    clean_password(
        new_password,
        username=target["username"],
        display_name=target["display_name"],
    )
    with db.transaction(conn):
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, must_change_password = 1,
                failed_login_count = 0, locked_until = NULL,
                token_version = token_version + 1, updated_at = ?
            WHERE id = ?
            """,
            (passwords.hash_password(new_password), utc_now(), user_id),
        )
        audit.append_event(
            conn,
            action="PASSWORD_RESET",
            resource_type="user",
            resource_id=user_id,
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Administrator reset the account password",
        )
    response = {
        "ok": True,
        "user_id": user_id,
        "message": "Password reset. Existing sessions were revoked.",
    }
    response["must_change_password"] = True
    return response
