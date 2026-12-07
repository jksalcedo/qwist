"""Password hashing and policy enforcement using bcrypt."""

from __future__ import annotations

from functools import lru_cache

import bcrypt

from app import config, validation


def hash_password(password: str, *, rounds: int | None = None) -> str:
    """Hash a password with a fresh per-password bcrypt salt."""

    work_factor = rounds if rounds is not None else config.get_settings().bcrypt_rounds
    salt = bcrypt.gensalt(rounds=work_factor)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password without leaking length or encoding errors."""

    if not isinstance(password, str) or not stored_hash:
        return False
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), stored_hash.encode("ascii")
        )
    except (ValueError, TypeError, UnicodeError):
        return False


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    # Used to spend comparable time when the username does not exist, reducing
    # account-enumeration timing differences.
    return hash_password("not-a-real-password-9F2x!")


def verify_with_dummy(password: str) -> None:
    verify_password(password, _dummy_hash())


def validate_password_policy(
    password: str,
    *,
    username: str = "",
    display_name: str = "",
) -> str:
    return validation.clean_password(
        password,
        username=username,
        display_name=display_name,
        min_length=config.get_settings().password_min_length,
    )
