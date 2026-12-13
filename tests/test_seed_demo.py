"""Tests for environment-backed secret handling in data/seed_demo.py."""

import contextlib
import io
import os
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

from app import db
from app.errors import ValidationError
from app.security import passwords
from data import seed_demo

SEED_ENV_VARS = {
    "admin.lira": "PATHRUNNER_SEED_PASSWORD_ADMIN_LIRA",
    "teacher.ana": "PATHRUNNER_SEED_PASSWORD_TEACHER_ANA",
    "teacher.ben": "PATHRUNNER_SEED_PASSWORD_TEACHER_BEN",
    "student.cy": "PATHRUNNER_SEED_PASSWORD_STUDENT_CY",
    "auditor.dana": "PATHRUNNER_SEED_PASSWORD_AUDITOR_DANA",
}


def _generate_seed_passwords() -> dict[str, str]:
    """Generate five distinct policy-compliant passwords in memory."""
    return {
        env_var: f"{secrets.token_urlsafe(18)}Aa1!"
        for env_var in SEED_ENV_VARS.values()
    }


class TestSeedDemoSecretHandling(unittest.TestCase):
    """Verify seed_demo validates per-user env passwords and never leaks secrets."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)

        self.db_path = Path(self.tmp_dir.name) / "test_seed_demo.db"
        self.seed_passwords = _generate_seed_passwords()

        env_values = {
            "JWT_SECRET": secrets.token_urlsafe(32),
            "AUDIT_KEY": secrets.token_urlsafe(32),
            "FERNET_KEY": Fernet.generate_key().decode("ascii"),
            "BCRYPT_ROUNDS": "10",
            "PATHRUNNER_DB": str(self.db_path),
            **self.seed_passwords,
        }
        self.environment = patch.dict(os.environ, env_values)
        self.environment.start()
        self.addCleanup(self.environment.stop)

        db.init_db(self.db_path)
        self.conn = db.connect(self.db_path)
        self.addCleanup(self.conn.close)

    def _table_counts(self) -> dict[str, int]:
        tables = ("users", "courses", "questions", "audit_events")
        return {
            table: int(
                self.conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
            )
            for table in tables
        }

    def test_missing_seed_password_fails_before_any_demo_rows_are_written(self):
        """Empty seed password raises ValidationError naming the variable without leaking secrets."""
        target_var = SEED_ENV_VARS["teacher.ben"]
        os.environ[target_var] = ""

        with self.assertRaises(ValidationError) as ctx:
            seed_demo.seed_demo(self.conn)

        error_msg = str(ctx.exception)
        self.assertIn(target_var, error_msg)
        for secret_val in self.seed_passwords.values():
            if secret_val:
                self.assertNotIn(secret_val, error_msg)

        self.assertEqual(
            self._table_counts(),
            {"users": 0, "courses": 0, "questions": 0, "audit_events": 0},
        )

    def test_placeholder_seed_password_is_rejected_before_writes(self):
        """Unchanged .env.example placeholder is rejected before any rows are written."""
        target_var = SEED_ENV_VARS["student.cy"]
        os.environ[target_var] = "REPLACE_ME_BEFORE_SEED"

        with self.assertRaises(ValidationError) as ctx:
            seed_demo.seed_demo(self.conn)

        self.assertIn(target_var, str(ctx.exception))
        self.assertEqual(
            self._table_counts(),
            {"users": 0, "courses": 0, "questions": 0, "audit_events": 0},
        )

    def test_policy_invalid_seed_password_is_rejected_before_writes(self):
        """Weak password failing policy aborts before any database writes occur."""
        target_var = SEED_ENV_VARS["auditor.dana"]
        os.environ[target_var] = "short"

        with self.assertRaises(ValidationError) as ctx:
            seed_demo.seed_demo(self.conn)

        self.assertIn(target_var, str(ctx.exception))
        self.assertEqual(
            self._table_counts(),
            {"users": 0, "courses": 0, "questions": 0, "audit_events": 0},
        )

    def test_valid_seed_passwords_create_users_with_hashes(self):
        """Valid per-user seed passwords create expected rows and verifiable hashes."""
        result = seed_demo.seed_demo(self.conn)

        self.assertEqual(len(result), 5)
        self.assertEqual(
            {item["username"] for item in result},
            set(SEED_ENV_VARS.keys()),
        )
        self.assertEqual(
            self._table_counts(),
            {"users": 5, "courses": 4, "questions": 5, "audit_events": 1},
        )

        for username, env_var in SEED_ENV_VARS.items():
            supplied = self.seed_passwords[env_var]
            row = self.conn.execute(
                "SELECT password_hash FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            self.assertIsNotNone(row)
            stored_hash = row["password_hash"]
            self.assertNotEqual(stored_hash, supplied)
            self.assertTrue(passwords.verify_password(supplied, stored_hash))

    def test_existing_users_skip_seeding_without_seed_passwords(self):
        """When users already exist and force=False, seeder skips before loading env vars."""
        seed_demo.seed_demo(self.conn)
        saved_counts = self._table_counts()

        for env_var in SEED_ENV_VARS.values():
            os.environ[env_var] = ""

        result = seed_demo.seed_demo(self.conn, force=False)
        self.assertEqual(result, [])
        self.assertEqual(self._table_counts(), saved_counts)

    def test_force_reseed_updates_passwords_and_increments_token_versions(self):
        """Force reseed preserves user IDs, rotates hashes, and increments token_version."""
        seed_demo.seed_demo(self.conn)

        before = {}
        for username in SEED_ENV_VARS:
            row = self.conn.execute(
                "SELECT id, password_hash, token_version FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            before[username] = {
                "id": row["id"],
                "password_hash": row["password_hash"],
                "token_version": int(row["token_version"]),
            }

        second_passwords = _generate_seed_passwords()
        os.environ.update(second_passwords)

        seed_demo.seed_demo(self.conn, force=True)

        counts = self._table_counts()
        self.assertEqual(counts["users"], 5)
        self.assertEqual(counts["courses"], 4)

        for username, env_var in SEED_ENV_VARS.items():
            row = self.conn.execute(
                "SELECT id, password_hash, token_version FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            self.assertEqual(row["id"], before[username]["id"])
            self.assertEqual(
                int(row["token_version"]),
                before[username]["token_version"] + 1,
            )
            self.assertNotEqual(row["password_hash"], before[username]["password_hash"])
            self.assertTrue(
                passwords.verify_password(
                    second_passwords[env_var], row["password_hash"]
                )
            )
            self.assertFalse(
                passwords.verify_password(
                    self.seed_passwords[env_var], row["password_hash"]
                )
            )

    def test_seed_cli_does_not_print_seed_passwords(self):
        """seed_demo.main() outputs usernames and roles but never any supplied password."""
        self.conn.close()
        self.db_path.unlink(missing_ok=True)

        stdout_buffer = io.StringIO()
        with patch.object(sys, "argv", ["seed_demo.py"]):
            with contextlib.redirect_stdout(stdout_buffer):
                seed_demo.main()

        output = stdout_buffer.getvalue()
        for username in SEED_ENV_VARS:
            self.assertIn(username, output)
        for secret_val in self.seed_passwords.values():
            self.assertNotIn(secret_val, output)


if __name__ == "__main__":
    unittest.main()