"""Field-level encryption helpers (Fernet / AES-128-CBC + HMAC)."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from app import config
from app.errors import AppError


class FieldDecryptionError(AppError):
    code = "field_decryption_error"
    public_message = "Protected field could not be read."


def _fernet() -> Fernet:
    return Fernet(config.get_settings().fernet_key)


def encrypt_field(plaintext: str | None) -> str | None:
    """Encrypt a confidential/restricted field before it reaches SQLite."""

    if plaintext is None:
        return None
    if not isinstance(plaintext, str):
        raise TypeError("plaintext must be text")
    if plaintext == "":
        return ""
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_field(ciphertext: str | None) -> str | None:
    if ciphertext is None or ciphertext == "":
        return "" if ciphertext == "" else None
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError, UnicodeError) as exc:
        raise FieldDecryptionError() from exc
