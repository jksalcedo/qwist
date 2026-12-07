from __future__ import annotations

import sys
import uuid
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import db
from app.security import crypto, passwords
from app.services import auth
from data.seed_demo import DEMO_PASSWORD, seed_demo


def test_force_seed_restores_demo_login_without_removing_other_users(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("PATHRUNNER_DB", str(tmp_path / "seed.db"))
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-" + "x" * 32)
    monkeypatch.setenv("AUDIT_KEY", "test-audit-key-" + "y" * 32)
    monkeypatch.setenv("FERNET_KEY", Fernet.generate_key().decode("ascii"))
    monkeypatch.setenv("BCRYPT_ROUNDS", "10")

    db.init_db()
    with db.open_db() as conn:
        assert len(seed_demo(conn)) == 5
        assert seed_demo(conn) == []

        conn.execute(
            """
            INSERT INTO users (
                id, username, display_name, email_enc, password_hash,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'now', 'now')
            """,
            (
                str(uuid.uuid4()),
                "local.user",
                "Local User",
                crypto.encrypt_field("local.user@example.test"),
                passwords.hash_password("Unrelated-Password-987!"),
            ),
        )
        conn.execute(
            "INSERT INTO user_roles (user_id, role_id, granted_at) "
            "SELECT id, 'Student', 'now' FROM users WHERE username = 'local.user'"
        )
        conn.execute(
            """
            UPDATE users
            SET password_hash = 'invalid-hash', is_active = 0,
                must_change_password = 1, failed_login_count = 3,
                locked_until = '2999-01-01T00:00:00+00:00'
            WHERE username = 'admin.lira'
            """
        )

        assert seed_demo(conn) == []
        assert len(seed_demo(conn, force=True)) == 5

        admin = conn.execute(
            "SELECT * FROM users WHERE username = 'admin.lira'"
        ).fetchone()
        assert passwords.verify_password(
            DEMO_PASSWORD["Admin"], admin["password_hash"]
        )
        assert admin["is_active"] == 1
        assert admin["must_change_password"] == 0
        assert admin["failed_login_count"] == 0
        assert admin["locked_until"] is None
        assert conn.execute(
            "SELECT COUNT(*) FROM users WHERE username = 'local.user'"
        ).fetchone()[0] == 1

        session = auth.login(conn, "admin.lira", DEMO_PASSWORD["Admin"])
        assert session["username"] == "admin.lira"
