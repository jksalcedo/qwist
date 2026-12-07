"""Frontend tests for the database-backed PathRunner LMS Flet application."""

import os
import secrets
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from cryptography.fernet import Fernet
import flet as ft


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import main as app_main
from app import db
from app.security import crypto, passwords
from app.services import auth
from app.validation import utc_now
from app.views import (
    audit_view,
    game_view,
    login_view,
    menu_view,
    rbac_view,
    studio_view,
    teacher_view,
)


def _walk_controls(root):
    pending = [root]
    while pending:
        control = pending.pop()
        yield control
        content = getattr(control, "content", None)
        if content is not None:
            pending.append(content)
        pending.extend(reversed(getattr(control, "controls", []) or []))


def _find_control(root, control_type, predicate):
    return next(
        control
        for control in _walk_controls(root)
        if isinstance(control, control_type) and predicate(control)
    )


class TestFrontend(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.db_path = Path(self.tmp_dir.name) / "frontend_test.db"
        self.password = secrets.token_urlsafe(16) + "Aa1!"

        self.environment = patch.dict(
            os.environ,
            {
                "JWT_SECRET": secrets.token_urlsafe(32),
                "AUDIT_KEY": secrets.token_urlsafe(32),
                "FERNET_KEY": Fernet.generate_key().decode("ascii"),
                "PATHRUNNER_DB": str(self.db_path),
                "BCRYPT_ROUNDS": "10",
                "LOGIN_MAX_ATTEMPTS": "5",
                "LOGIN_LOCK_MINUTES": "15",
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

        db.init_db(self.db_path)
        self.conn = db.connect(self.db_path)
        self.addCleanup(self.conn.close)

    def _create_user(self, username, role):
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
                username.title(),
                crypto.encrypt_field(f"{username}@example.test"),
                passwords.hash_password(self.password),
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
        return user_id

    def _authenticated_state(self, username, role):
        self._create_user(username, role)
        session = auth.login(self.conn, username, self.password)
        return {
            "conn": self.conn,
            "db_conn": self.conn,
            "token": session["token"],
            "session": session,
            "current_user": session["user"],
            "currentUserId": session["user_id"],
        }

    def test_app_starts_with_the_current_login_screen(self):
        """Verify app startup loads the current username/password form."""
        controls = []
        page = SimpleNamespace(
            add=Mock(side_effect=controls.append),
            update=Mock(),
            on_disconnect=None,
        )

        app_main.main(page)
        self.addCleanup(page.on_disconnect, None)

        self.assertIn("PathRunner LMS", page.title)
        page.add.assert_called_once()
        self.assertEqual(len(controls), 1)
        root_slot = controls[0]
        self.assertIsInstance(root_slot, ft.Container)
        self.assertIsInstance(root_slot.content, ft.Container)
        self.assertIsInstance(
            _find_control(
                root_slot.content,
                ft.TextField,
                lambda control: control.label == "Username",
            ),
            ft.TextField,
        )
        _find_control(
            root_slot.content,
            ft.TextField,
            lambda control: control.label == "Password",
        )

    def test_login_form_authenticates_and_navigates_to_the_menu(self):
        """Submit valid credentials through the current login view."""
        self._create_user("teacher_ui", "Teacher")
        app_state = {"conn": self.conn}
        destinations = []
        view = login_view.build_login_view(app_state, destinations.append)

        username = _find_control(
            view, ft.TextField, lambda control: control.label == "Username"
        )
        password = _find_control(
            view, ft.TextField, lambda control: control.label == "Password"
        )
        submit = _find_control(
            view,
            ft.Button,
            lambda control: callable(control.on_click),
        )
        username.value = "teacher_ui"
        password.value = self.password

        submit.on_click(None)

        self.assertEqual(destinations, ["menu"])
        self.assertEqual(app_state["current_user"]["username"], "teacher_ui")
        self.assertTrue(auth.resolve_session(self.conn, app_state["token"]))

    def test_authenticated_views_build_with_the_database_session(self):
        """Smoke-test views used by the current authenticated application."""
        app_state = self._authenticated_state("admin_ui", "Admin")
        navigate = Mock()

        views = (
            login_view.build_login_view(app_state, navigate),
            audit_view.build_audit_view(app_state, navigate),
            rbac_view.build_rbac_view(app_state, navigate),
            menu_view.build_menu_view(app_state, navigate),
            studio_view.build_studio_view(app_state, navigate),
            teacher_view.build_teacher_view(app_state, navigate),
        )
        for view in views:
            with self.subTest(view_type=type(view).__name__):
                self.assertIsInstance(view, ft.Container)

        page = SimpleNamespace(
            width=960,
            height=600,
            update=Mock(),
            run_task=Mock(),
        )
        game = game_view.build_game_view(page, app_state, navigate)
        self.assertIsInstance(game, ft.Stack)
        page.run_task.assert_called_once()
        self.assertTrue(callable(page.run_task.call_args.args[0]))

    def test_studio_view_redirects_users_without_authoring_permission(self):
        """Ensure students are redirected while authorized teachers can open Studio."""
        student_state = self._authenticated_state("student_ui", "Student")
        student_destinations = []
        student_view = studio_view.build_studio_view(
            student_state, student_destinations.append
        )
        self.assertIsInstance(student_view, ft.Container)
        self.assertEqual(student_destinations, ["menu"])

        teacher_state = self._authenticated_state("teacher_ui", "Teacher")
        teacher_destinations = []
        teacher_view_result = studio_view.build_studio_view(
            teacher_state, teacher_destinations.append
        )
        self.assertIsInstance(teacher_view_result, ft.Container)
        self.assertEqual(teacher_destinations, [])


if __name__ == "__main__":
    unittest.main()
