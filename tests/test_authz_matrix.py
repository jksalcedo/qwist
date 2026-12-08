"""SQLite-backed authorization tests for PathRunner LMS."""

import os
import secrets
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

from app import db, rbac
from app.errors import AuthenticationError, ConflictError, NotFoundError
from app.security import audit, crypto, passwords
from app.services import auth, courses, identity
from app.validation import utc_now


PASSWORD = secrets.token_urlsafe(16)
ROLE_PERMISSIONS = {
    "Student": {"course:read", "course:play", "question:read"},
    "Teacher": {
        "course:read",
        "course:create",
        "course:update",
        "course:delete",
        "course:play",
        "question:read",
        "question:create",
        "question:update",
        "question:delete",
    },
    "Admin": {
        "course:read",
        "course:create",
        "course:update",
        "course:delete",
        "course:approve",
        "course:play",
        "question:read",
        "question:create",
        "question:update",
        "question:delete",
        "user:read",
        "user:read_pii",
        "user:create",
        "user:update",
        "user:delete",
        "user:deactivate",
        "user:reactivate",
        "user:reset_password",
        "role:assign",
        "role:revoke",
        "audit:read",
        "audit:verify",
    },
    "Auditor": {
        "course:read",
        "question:read",
        "user:read",
        "audit:read",
        "audit:verify",
    },
}


class TestQwistSQLiteRBAC(unittest.TestCase):
    """Exercise authorization through the real SQLite-backed app services."""

    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {
                "JWT_SECRET": secrets.token_urlsafe(32),
                "AUDIT_KEY": secrets.token_urlsafe(32),
                "FERNET_KEY": Fernet.generate_key().decode("ascii"),
                "BCRYPT_ROUNDS": "10",
                "LOGIN_MAX_ATTEMPTS": "5",
                "LOGIN_LOCK_MINUTES": "15",
            },
        )
        self.environment.start()
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_qwist.db"
        db.init_db(self.db_path)
        self.conn = db.connect(self.db_path)

        password_hash = passwords.hash_password(PASSWORD)
        self.user_ids = {}
        users = (
            ("admin", "Admin"),
            ("second_admin", "Admin"),
            ("teacher", "Teacher"),
            ("other_teacher", "Teacher"),
            ("student", "Student"),
            ("auditor", "Auditor"),
        )
        for username, role in users:
            user_id = str(uuid.uuid4())
            now = utc_now()
            self.conn.execute(
                """
                INSERT INTO users (
                    id, username, display_name, email_enc, password_hash,
                    is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    user_id,
                    username,
                    username,
                    crypto.encrypt_field(f"{username}@example.test"),
                    password_hash,
                    now,
                    now,
                ),
            )
            self.conn.execute(
                """
                INSERT INTO user_roles (user_id, role_id, granted_at)
                VALUES (?, ?, ?)
                """,
                (user_id, role, now),
            )
            self.user_ids[username] = user_id

    def tearDown(self):
        self.conn.close()
        self.tmp_dir.cleanup()
        self.environment.stop()

    def _login(self, username):
        return auth.login(self.conn, username, PASSWORD)["token"]

    def test_full_role_permission_matrix(self):
        """Check every persisted permission for every role, including denials."""
        self.assertEqual(
            {row["name"] for row in self.conn.execute("SELECT name FROM roles")},
            set(ROLE_PERMISSIONS),
        )
        permissions = {
            row["id"] for row in self.conn.execute("SELECT id FROM permissions")
        }
        self.assertEqual(permissions, set.union(*ROLE_PERMISSIONS.values()))

        users_by_role = {
            "Student": "student",
            "Teacher": "teacher",
            "Admin": "admin",
            "Auditor": "auditor",
        }
        for role, username in users_by_role.items():
            user_id = self.user_ids[username]
            for permission in permissions:
                with self.subTest(role=role, permission=permission):
                    self.assertEqual(
                        rbac.has_permission(self.conn, user_id, permission),
                        permission in ROLE_PERMISSIONS[role],
                    )
            self.assertFalse(rbac.has_permission(self.conn, user_id, "unknown:permission"))

    def test_login_failures_are_generic_and_lock_the_account(self):
        """Check generic errors and configured lockout through the auth service."""
        with self.assertRaises(AuthenticationError) as missing_user:
            auth.login(self.conn, "missing_user", "WrongPass123!")
        with self.assertRaises(AuthenticationError) as wrong_password:
            auth.login(self.conn, "student", "WrongPass123!")
        self.assertEqual(str(missing_user.exception), str(wrong_password.exception))

        for _ in range(4):
            with self.assertRaises(AuthenticationError):
                auth.login(self.conn, "student", "WrongPass123!")

        with self.assertRaises(AuthenticationError):
            auth.login(self.conn, "student", PASSWORD)
        row = self.conn.execute(
            "SELECT failed_login_count, locked_until FROM users WHERE id = ?",
            (self.user_ids["student"],),
        ).fetchone()
        self.assertEqual(row["failed_login_count"], 5)
        self.assertIsNotNone(row["locked_until"])

    def test_deactivation_immediately_revokes_active_access(self):
        """Verify deactivation invalidates both permissions and existing JWTs."""
        teacher_token = self._login("teacher")
        admin_token = self._login("admin")
        teacher_id = self.user_ids["teacher"]
        self.assertTrue(rbac.has_permission(self.conn, teacher_id, "course:create"))

        identity.set_user_active(
            self.conn,
            admin_token,
            teacher_id,
            active=False,
            actor_password=PASSWORD,
        )

        self.assertFalse(rbac.has_permission(self.conn, teacher_id, "course:create"))
        with self.assertRaises(AuthenticationError):
            auth.resolve_session(self.conn, teacher_token)

    def test_course_approval_separation_and_draft_ownership(self):
        """Verify authors cannot approve drafts and other users cannot read them."""
        admin_token = self._login("admin")
        second_admin_token = self._login("second_admin")
        student_token = self._login("student")
        teacher_token = self._login("teacher")
        other_teacher_token = self._login("other_teacher")

        admin_draft = courses.create_course(
            self.conn, admin_token, title="Admin-authored course"
        )
        with self.assertRaises(ConflictError):
            courses.approve_course(self.conn, admin_token, admin_draft["id"])
        published = courses.approve_course(
            self.conn, second_admin_token, admin_draft["id"]
        )
        self.assertEqual(published["status"], "PUBLISHED")
        self.assertEqual(
            courses.get_course(self.conn, student_token, admin_draft["id"])["status"],
            "PUBLISHED",
        )

        teacher_draft = courses.create_course(
            self.conn, teacher_token, title="Teacher draft"
        )
        self.assertEqual(
            courses.get_course(self.conn, teacher_token, teacher_draft["id"])["status"],
            "DRAFT",
        )
        for token in (other_teacher_token, student_token):
            with self.subTest(token=token[:8]):
                with self.assertRaises(NotFoundError):
                    courses.get_course(self.conn, token, teacher_draft["id"])

    def test_audit_chain_detects_modified_event(self):
        """Verify audit events and detect content tampering in the HMAC chain."""
        auth.login(self.conn, "student", PASSWORD)
        with self.assertRaises(AuthenticationError):
            auth.login(self.conn, "student", "WrongPass123!")

        valid_chain = audit.verify_chain(self.conn)
        self.assertTrue(valid_chain["ok"])
        self.assertEqual(valid_chain["entries"], 2)

        self.conn.execute("DROP TRIGGER trg_audit_no_update")
        self.conn.execute(
            "UPDATE audit_events SET outcome = 'SUCCESS' WHERE id = 2"
        )
        tampered_chain = audit.verify_chain(self.conn)
        self.assertFalse(tampered_chain["ok"])
        self.assertEqual(tampered_chain["broken_at"], 2)


if __name__ == "__main__":
    unittest.main()
