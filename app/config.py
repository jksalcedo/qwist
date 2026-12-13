"""Runtime configuration loaded from environment variables.

Secrets never live in source control. The repository ships ``.env.example``
with fake values only; production/demo deployments supply real values through
the environment. Settings are read lazily so tests can override the
environment per test.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet

from app.errors import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "qwist.db"
_DOTENV_LOADED = False
_DOTENV_VALUES: dict[str, str] = {}


def _load_dotenv() -> None:
    """Load a local ``.env`` file without overwriting real environment values.

    The file is optional. Parsing is intentionally minimal (KEY=VALUE) so the
    project does not need another dependency just to run locally.
    """

    global _DOTENV_LOADED
    if not _DOTENV_LOADED:
        _DOTENV_LOADED = True
        path = PROJECT_ROOT / ".env"
        if path.is_file():
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                lines = []
            for raw in lines:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key:
                    _DOTENV_VALUES[key] = value

    for key, value in _DOTENV_VALUES.items():
        os.environ.setdefault(key, value)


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

    ``QWIST_DB`` wins over ``DB_PATH`` so automated tests can isolate
    themselves without clobbering a demo database.
    """

    _load_dotenv()
    raw = os.environ.get("QWIST_DB") or os.environ.get("DB_PATH")
    if raw:
        return Path(raw).expanduser().resolve()
    flet_data = os.environ.get("FLET_APP_STORAGE_DATA")
    if flet_data:
        return (Path(flet_data) / "qwist.db").expanduser().resolve()
    return DEFAULT_DB_PATH


def _ensure_local_secrets(secrets_dir: Path) -> None:
    """Generate and persist device-local secrets when env vars are unset.

    Packaged desktop/mobile builds (Android APK, Windows) cannot rely on
    developers setting environment variables before launch.
    """

    keys = ("JWT_SECRET", "AUDIT_KEY", "FERNET_KEY")
    if all(os.environ.get(k) for k in keys):
        return

    secrets_file = secrets_dir / ".qwist_secrets.env"
    stored: dict[str, str] = {}
    if secrets_file.is_file():
        try:
            for raw in secrets_file.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    stored[k.strip()] = v.strip()
        except OSError:
            pass

    changed = False
    for key in ("JWT_SECRET", "AUDIT_KEY"):
        if not os.environ.get(key) and not stored.get(key):
            stored[key] = secrets.token_urlsafe(32)
            changed = True
    if not os.environ.get("FERNET_KEY") and not stored.get("FERNET_KEY"):
        stored["FERNET_KEY"] = Fernet.generate_key().decode("ascii")
        changed = True

    if changed:
        try:
            secrets_dir.mkdir(parents=True, exist_ok=True)
            content = "\n".join(f"{k}={v}" for k, v in stored.items()) + "\n"
            secrets_file.write_text(content, encoding="utf-8")
        except OSError:
            pass

    for key in keys:
        if key in stored:
            os.environ.setdefault(key, stored[key])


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
    target_db = db_path()
    _ensure_local_secrets(target_db.parent)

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
        jwt_issuer=os.environ.get("JWT_ISSUER", "qwist-lms"),
        audit_key=audit_key,
        fernet_key=fernet_raw.encode("ascii"),
        bcrypt_rounds=_int_env("BCRYPT_ROUNDS", 12, 10, 16),
        login_max_attempts=_int_env("LOGIN_MAX_ATTEMPTS", 5, 3, 20),
        login_lock_minutes=_int_env("LOGIN_LOCK_MINUTES", 15, 1, 1440),
        password_min_length=_int_env("PASSWORD_MIN_LENGTH", 12, 12, 128),
    )
