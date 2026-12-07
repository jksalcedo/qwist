"""Runtime configuration loaded from environment variables.

Secrets never live in source control. The repository ships ``.env.example``
with fake values only; production/demo deployments supply real values through
the environment. Settings are read lazily so tests can override the
environment per test.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet

from app.errors import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "pathrunner.db"
_DOTENV_LOADED = False


def _load_dotenv() -> None:
    """Load a local ``.env`` file without overwriting real environment values.

    The file is optional. Parsing is intentionally minimal (KEY=VALUE) so the
    project does not need another dependency just to run locally.
    """

    global _DOTENV_LOADED
    if _DOTENV_LOADED:
        return
    _DOTENV_LOADED = True

    path = PROJECT_ROOT / ".env"
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _required(name: str, minimum_length: int = 1) -> str:
    value = os.environ.get(name, "")
    if len(value) < minimum_length:
        raise ConfigError(
            f"{name} is missing or too short; set it in the environment "
            f"(minimum {minimum_length} characters)."
        )
    return value


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer.") from exc
    if not minimum <= value <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}.")
    return value


def db_path() -> Path:
    """Return the SQLite database path.

    ``PATHRUNNER_DB`` wins over ``DB_PATH`` so automated tests can isolate
    themselves without clobbering a demo database.
    """

    raw = os.environ.get("PATHRUNNER_DB") or os.environ.get("DB_PATH")
    if raw:
        return Path(raw).expanduser().resolve()
    return DEFAULT_DB_PATH


@dataclass(frozen=True)
class Settings:
    db_path: Path
    jwt_secret: bytes
    jwt_ttl_seconds: int
    jwt_issuer: str
    audit_key: bytes
    fernet_key: bytes
    bcrypt_rounds: int
    login_max_attempts: int
    login_lock_minutes: int
    password_min_length: int


def get_settings() -> Settings:
    _load_dotenv()

    jwt_secret = _required("JWT_SECRET", 32).encode("utf-8")
    audit_key = _required("AUDIT_KEY", 32).encode("utf-8")
    if jwt_secret == audit_key:
        raise ConfigError("JWT_SECRET and AUDIT_KEY must be different values.")
    fernet_raw = _required("FERNET_KEY")
    try:
        Fernet(fernet_raw.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise ConfigError(
            "FERNET_KEY must be a valid Fernet key. Generate one with: "
            "python -c \"from cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())\""
        ) from exc

    return Settings(
        db_path=db_path(),
        jwt_secret=jwt_secret,
        jwt_ttl_seconds=_int_env("JWT_TTL_SECONDS", 900, 60, 3600),
        jwt_issuer=os.environ.get("JWT_ISSUER", "pathrunner-lms"),
        audit_key=audit_key,
        fernet_key=fernet_raw.encode("ascii"),
        bcrypt_rounds=_int_env("BCRYPT_ROUNDS", 12, 10, 16),
        login_max_attempts=_int_env("LOGIN_MAX_ATTEMPTS", 5, 3, 20),
        login_lock_minutes=_int_env("LOGIN_LOCK_MINUTES", 15, 1, 1440),
        password_min_length=_int_env("PASSWORD_MIN_LENGTH", 12, 12, 128),
    )
