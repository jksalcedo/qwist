"""Authentication, sessions, logout, and self-service password changes."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from app import config, db, rbac
from app.errors import AuthenticationError, ConflictError, ValidationError
from app.security import audit, passwords, tokens
from app.serializers import public_user
from app.validation import (
    clean_password,
    clean_username,
    parse_utc,
    utc_now,
)


def _session_from_payload(
    conn: sqlite3.Connection, payload: dict
) -> dict:
    user = rbac.get_user(conn, payload["sub"])
    if user is None or not user["is_active"]:
        raise AuthenticationError()
    if int(payload.get("tv", -1)) != int(user["token_version"]):
        raise AuthenticationError()
    roles = rbac.get_user_roles(conn, user["id"])
    permissions = rbac.get_user_permissions(conn, user["id"])
    return {
        "user": public_user(user, roles),
        "user_id": user["id"],
        "username": user["username"],
        "roles": roles,
        "permissions": sorted(permissions),
        "jti": payload["jti"],
        "expires_at": datetime.fromtimestamp(
            payload["exp"], tz=timezone.utc
        ).isoformat(),
    }


def resolve_session(conn: sqlite3.Connection, token: str) -> dict:
    """Validate a token and load fresh roles/permissions from the database."""

    payload = tokens.decode_token(token)
    if tokens.is_revoked(conn, payload["jti"]):
        raise AuthenticationError()
    return _session_from_payload(conn, payload)


def login(
    conn: sqlite3.Connection,
    username: str,
    password: str,
) -> dict:
    try:
        normalized = clean_username(username)
    except ValidationError:
        passwords.verify_with_dummy(password)
        audit.append_event(
            conn,
            action="LOGIN",
            resource_type="session",
            decision="DENY",
            outcome="FAILURE",
            reason="Invalid credentials",
        )
        raise AuthenticationError() from None

    user = conn.execute(
        "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
        (normalized,),
    ).fetchone()

    if user is None:
        passwords.verify_with_dummy(password)
        audit.append_event(
            conn,
            action="LOGIN",
            resource_type="session",
            decision="DENY",
            outcome="FAILURE",
            reason="Invalid credentials",
        )
        raise AuthenticationError()

    locked_until = user["locked_until"]
    if locked_until and parse_utc(locked_until) > datetime.now(timezone.utc):
        passwords.verify_with_dummy(password)
        audit.append_event(
            conn,
            action="LOGIN",
            resource_type="session",
            resource_id=user["id"],
            actor_user_id=user["id"],
            actor_role=",".join(rbac.get_user_roles(conn, user["id"])) or None,
            decision="DENY",
            outcome="LOCKED",
            reason="Account temporarily locked",
        )
        raise AuthenticationError()

    password_ok = passwords.verify_password(password, user["password_hash"])
    if not user["is_active"] or not password_ok:
        settings = config.get_settings()
        with db.transaction(conn):
            failures = int(user["failed_login_count"]) + 1
            lock_value = None
            if failures >= settings.login_max_attempts:
                lock_value = (
                    datetime.now(timezone.utc)
                    + timedelta(minutes=settings.login_lock_minutes)
                ).replace(microsecond=0).isoformat()
            conn.execute(
                """
                UPDATE users
                SET failed_login_count = ?, locked_until = ?, updated_at = ?
                WHERE id = ?
                """,
                (failures, lock_value, utc_now(), user["id"]),
            )
            audit.append_event(
                conn,
                action="LOGIN",
                resource_type="session",
                resource_id=user["id"],
                actor_user_id=user["id"],
                actor_role=",".join(rbac.get_user_roles(conn, user["id"])) or None,
                decision="DENY",
                outcome="FAILURE",
                reason="Invalid credentials",
            )
        raise AuthenticationError()

    with db.transaction(conn):
        conn.execute(
            """
            UPDATE users
            SET failed_login_count = 0, locked_until = NULL,
                last_login_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (utc_now(), utc_now(), user["id"]),
        )
        audit.append_event(
            conn,
            action="LOGIN",
            resource_type="session",
            resource_id=user["id"],
            actor_user_id=user["id"],
            actor_role=",".join(rbac.get_user_roles(conn, user["id"])) or None,
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Password authentication succeeded",
        )

    issued = tokens.issue_token(user["id"], token_version=user["token_version"])
    session = _session_from_payload(conn, tokens.decode_token(issued["token"]))
    session.update(
        {
            "token": issued["token"],
            "expires_at": issued["expires_at"],
            "must_change_password": bool(user["must_change_password"]),
        }
    )
    return session


def logout(conn: sqlite3.Connection, token: str) -> dict:
    payload = tokens.decode_token(token)
    if tokens.is_revoked(conn, payload["jti"]):
        return {"ok": True, "message": "Session already ended."}
    expires_at = datetime.fromtimestamp(
        payload["exp"], tz=timezone.utc
    ).isoformat()
    with db.transaction(conn):
        tokens.revoke_token(
            conn,
            jti=payload["jti"],
            user_id=payload["sub"],
            expires_at=expires_at,
        )
        audit.append_event(
            conn,
            action="LOGOUT",
            resource_type="session",
            resource_id=payload["jti"],
            actor_user_id=payload["sub"],
            actor_role=",".join(rbac.get_user_roles(conn, payload["sub"])) or None,
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Session terminated by user",
        )
    return {"ok": True, "message": "Signed out."}


def change_password(
    conn: sqlite3.Connection,
    token: str,
    current_password: str,
    new_password: str,
) -> dict:
    session = resolve_session(conn, token)
    user = rbac.get_user(conn, session["user_id"])
    if user is None:
        raise AuthenticationError()
    if not passwords.verify_password(current_password, user["password_hash"]):
        audit.append_event(
            conn,
            action="PASSWORD_CHANGE",
            resource_type="user",
            resource_id=user["id"],
            actor_user_id=user["id"],
            actor_role=",".join(session["roles"]) or None,
            decision="DENY",
            outcome="FAILURE",
            reason="Re-authentication failed",
        )
        raise AuthenticationError()
    clean_password(
        new_password,
        username=user["username"],
        display_name=user["display_name"],
    )
    if passwords.verify_password(new_password, user["password_hash"]):
        raise ConflictError("New password must differ from the current password.")

    new_hash = passwords.hash_password(new_password)
    with db.transaction(conn):
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, must_change_password = 0,
                token_version = token_version + 1, updated_at = ?
            WHERE id = ?
            """,
            (new_hash, utc_now(), user["id"]),
        )
        audit.append_event(
            conn,
            action="PASSWORD_CHANGE",
            resource_type="user",
            resource_id=user["id"],
            actor_user_id=user["id"],
            actor_role=",".join(session["roles"]) or None,
            decision="ALLOW",
            outcome="SUCCESS",
            reason="User changed own password",
        )

    issued = tokens.issue_token(
        user["id"], token_version=int(user["token_version"]) + 1
    )
    return {
        "ok": True,
        "token": issued["token"],
        "expires_at": issued["expires_at"],
        "message": "Password changed. Previous sessions were revoked.",
    }
