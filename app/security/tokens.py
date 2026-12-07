"""Short-lived JWT issuance and revocation.

Tokens contain only the user ID plus standard claims. Roles and permissions are
re-read from the database on every request, so role changes and deactivations
take effect immediately.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

import jwt

from app import config
from app.errors import AuthenticationError
from app.validation import utc_now


def issue_token(
    user_id: str,
    *,
    token_version: int = 0,
    ttl_seconds: int | None = None,
) -> dict[str, str]:
    settings = config.get_settings()
    ttl = ttl_seconds if ttl_seconds is not None else settings.jwt_ttl_seconds
    now = datetime.now(timezone.utc).replace(microsecond=0)
    expires = now + timedelta(seconds=ttl)
    jti = uuid.uuid4().hex
    payload = {
        "sub": user_id,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "iss": settings.jwt_issuer,
        "jti": jti,
        "tv": int(token_version),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
    return {
        "token": token,
        "jti": jti,
        "issued_at": now.isoformat(),
        "expires_at": expires.isoformat(),
    }


def decode_token(token: str) -> dict:
    """Validate signature, issuer, expiry, and required claims."""

    if not isinstance(token, str) or not token:
        raise AuthenticationError()
    settings = config.get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            options={
                "require": ["sub", "iat", "exp", "iss", "jti", "tv"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_iss": True,
            },
        )
    except jwt.PyJWTError as exc:
        raise AuthenticationError() from exc
    if not isinstance(payload.get("sub"), str) or not payload["sub"]:
        raise AuthenticationError()
    if not isinstance(payload.get("jti"), str) or not payload["jti"]:
        raise AuthenticationError()
    return payload


def revoke_token(
    conn: sqlite3.Connection,
    *,
    jti: str,
    user_id: str,
    expires_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO revoked_tokens (jti, user_id, expires_at, revoked_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(jti) DO NOTHING
        """,
        (jti, user_id, expires_at, utc_now()),
    )


def is_revoked(conn: sqlite3.Connection, jti: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM revoked_tokens WHERE jti = ? LIMIT 1", (jti,)
    ).fetchone()
    return row is not None
