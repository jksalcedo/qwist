"""Input validation and small formatting helpers.

All user-controlled text passes through these helpers before it reaches the
database. SQL itself is always parameterized; validation is about semantic
correctness, length limits, and blocking obvious script payloads.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from datetime import datetime, timezone

from app.errors import ValidationError

USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,31}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MARKUP_RE = re.compile(r"<\s*/?\s*[A-Za-z][^>]*>")
MAX_BCRYPT_BYTES = 72

# A deliberately small offline blocklist for the assignment demonstration.
# Real deployments should use a maintained list such as SecLists.
COMMON_PASSWORDS = frozenset(
    {
        "123456",
        "1234567",
        "12345678",
        "123456789",
        "1234567890",
        "12345678901",
        "123456789012",
        "admin",
        "admin123",
        "admin1234",
        "adminadmin",
        "adminadmin12",
        "administrator",
        "changeme",
        "changeme123",
        "iloveyou",
        "letmein",
        "letmein123",
        "letmein12345",
        "monkey",
        "monkey12345",
        "password",
        "password1",
        "password12",
        "password123",
        "password1234",
        "password12345",
        "password123456",
        "qwerty",
        "qwerty123",
        "qwerty12345",
        "qwertyuiop",
        "secret",
        "secret123",
        "secret12345",
        "summer2025",
        "summer2026",
        "welcome",
        "welcome1",
        "welcome123",
        "welcome12345",
        "winter2025",
        "winter2026",
        "abc123456789",
        "passw0rd",
        "passw0rd123",
        "p@ssw0rd",
        "p@ssw0rd123",
        "trustno1",
        "starwars",
        "football",
        "baseball",
        "dragon",
        "master",
        "shadow",
        "superman",
        "batman",
        "sunshine",
        "princess",
        "freedom",
        "whatever",
        "computer",
        "internet",
        "security",
        "security123",
        "qwist",
        "qwist123",
        "pathrunner",
        "pathrunner123",
    }
)

_COMMON_NORMALIZED = frozenset(
    re.sub(r"[^a-z0-9]", "", item) for item in COMMON_PASSWORDS
)


def utc_now() -> str:
    """UTC timestamp in a sortable ISO-8601 form."""

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def clean_text(
    value: str,
    *,
    field: str = "value",
    min_length: int = 1,
    max_length: int = 200,
    multiline: bool = False,
) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be text.")
    normalized = unicodedata.normalize("NFC", value).strip()
    if len(normalized) < min_length:
        raise ValidationError(f"{field} is required.")
    if len(normalized) > max_length:
        raise ValidationError(f"{field} is too long.")
    if CONTROL_RE.search(normalized):
        raise ValidationError(f"{field} contains disallowed control characters.")
    if not multiline and "\n" in normalized:
        raise ValidationError(f"{field} must be a single line.")
    if MARKUP_RE.search(normalized):
        raise ValidationError(f"{field} must be plain text.")
    return normalized


def clean_username(value: str) -> str:
    if not isinstance(value, str):
        raise ValidationError("Username must be text.")
    normalized = unicodedata.normalize("NFC", value).strip().lower()
    if not USERNAME_RE.fullmatch(normalized):
        raise ValidationError(
            "Username must be 3-32 characters and use letters, numbers, . _ or -."
        )
    return normalized


def clean_email(value: str) -> str:
    if not isinstance(value, str):
        raise ValidationError("Email must be text.")
    normalized = unicodedata.normalize("NFC", value).strip().lower()
    if (
        len(normalized) > 254
        or not EMAIL_RE.fullmatch(normalized)
        or MARKUP_RE.search(normalized)
        or CONTROL_RE.search(normalized)
    ):
        raise ValidationError("Enter a valid email address.")
    return normalized


def clean_password(
    value: str,
    *,
    username: str = "",
    display_name: str = "",
    min_length: int = 12,
) -> str:
    if not isinstance(value, str):
        raise ValidationError("Password must be text.")
    if len(value) < min_length:
        raise ValidationError(f"Password must be at least {min_length} characters.")
    if len(value.encode("utf-8")) > MAX_BCRYPT_BYTES:
        raise ValidationError("Password must not exceed 72 UTF-8 bytes.")

    lowered = value.lower()
    normalized = re.sub(r"[^a-z0-9]", "", lowered)
    if lowered in COMMON_PASSWORDS or normalized in _COMMON_NORMALIZED:
        raise ValidationError("Choose a less common password.")

    if username and username.lower() in lowered:
        raise ValidationError("Password must not contain the username.")
    for token in re.split(r"[^a-z0-9]+", display_name.lower()):
        if len(token) >= 4 and token in lowered:
            raise ValidationError("Password must not contain your display name.")

    classes = sum(
        (
            bool(re.search(r"[a-z]", value)),
            bool(re.search(r"[A-Z]", value)),
            bool(re.search(r"[0-9]", value)),
            bool(re.search(r"[^A-Za-z0-9]", value)),
        )
    )
    if classes < 3:
        raise ValidationError(
            "Password must use at least three of: lowercase, uppercase, digits, symbols."
        )
    return value


def clean_uuid(value: str, *, field: str = "id") -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field} is invalid.")
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError) as exc:
        raise ValidationError(f"{field} is invalid.") from exc


def clean_role_ids(value: list[str]) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValidationError("At least one role is required.")
    cleaned: list[str] = []
    for item in value:
        role = clean_text(item, field="role", max_length=40)
        if role not in cleaned:
            cleaned.append(role)
    if len(cleaned) > 4:
        raise ValidationError("Too many roles selected.")
    return cleaned


def clean_options(value: list[str]) -> list[str]:
    if not isinstance(value, list):
        raise ValidationError("Answer options must be a list.")
    if not 2 <= len(value) <= 6:
        raise ValidationError("Provide between 2 and 6 answer options.")
    options = [
        clean_text(item, field="option", max_length=200) for item in value
    ]
    if len(set(options)) != len(options):
        raise ValidationError("Answer options must be unique.")
    return options


def clean_correct_index(value: int, option_count: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError("Correct answer index is invalid.")
    if not 0 <= value < option_count:
        raise ValidationError("Correct answer index is out of range.")
    return value


def mask_email(email: str) -> str:
    """Return a display-safe representation of an email address."""

    if not email or "@" not in email:
        return "***"
    local, _, domain = email.partition("@")
    domain_name, dot, suffix = domain.partition(".")
    local_part = f"{local[0]}***" if local else "***"
    domain_part = f"{domain_name[0]}***" if domain_name else "***"
    return f"{local_part}@{domain_part}{('.' + suffix) if dot and suffix else ''}"
