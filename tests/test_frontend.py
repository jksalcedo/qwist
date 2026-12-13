"""Frontend tests for the database-backed Qwist LMS Flet application."""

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
    change_password_view,
    game_view,
    login_view,
    menu_view,
    rbac_view,
    studio_view,
    teacher_view,
    users_view,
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
        self.seed_passwords = {
            "admin.lira": secrets.token_urlsafe(16) + "Aa1!",
            "teacher.ana": secrets.token_urlsafe(16) + "Bb2!",
            "teacher.ben": secrets.token_urlsafe(16) + "Cc3!",
            "student.cy": secrets.token_urlsafe(16) + "Dd4!",
            "auditor.dana": secrets.token_urlsafe(16) + "Ee5!",
        }

        self.environment = patch.dict(
            os.environ,
            {
                "JWT_SECRET": secrets.token_urlsafe(32),
                "AUDIT_KEY": secrets.token_urlsafe(32),
                "FERNET_KEY": Fernet.generate_key().decode("ascii"),
                "QWIST_DB": str(self.db_path),
                "BCRYPT_ROUNDS": "10",
                "LOGIN_MAX_ATTEMPTS": "5",
                "LOGIN_LOCK_MINUTES": "15",
                "PATHRUNNER_SEED_PASSWORD_ADMIN_LIRA": self.seed_passwords["admin.lira"],
                "PATHRUNNER_SEED_PASSWORD_TEACHER_ANA": self.seed_passwords["teacher.ana"],
                "PATHRUNNER_SEED_PASSWORD_TEACHER_BEN": self.seed_passwords["teacher.ben"],
                "PATHRUNNER_SEED_PASSWORD_STUDENT_CY": self.seed_passwords["student.cy"],
                "PATHRUNNER_SEED_PASSWORD_AUDITOR_DANA": self.seed_passwords["auditor.dana"],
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

    def test_prepare_database_seeds_demo_accounts_on_empty_install(self):
        """Packaged builds must seed demo users into a brand-new database."""
        fresh_db = Path(self.tmp_dir.name) / "fresh_install.db"
        with patch.dict(
            os.environ,
            {"QWIST_DB": str(fresh_db), "BCRYPT_ROUNDS": "10"},
        ):
            app_main._prepare_database()

        with db.open_db(fresh_db) as conn:
            usernames = {
                row["username"]
                for row in conn.execute("SELECT username FROM users").fetchall()
            }
            self.assertEqual(
                usernames,
                {
                    "admin.lira",
                    "teacher.ana",
                    "teacher.ben",
                    "student.cy",
                    "auditor.dana",
                },
            )
            session = auth.login(
                conn, "admin.lira", self.seed_passwords["admin.lira"]
            )
            self.assertIn("Admin", session["roles"])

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

        self.assertEqual(page.title, "Qwist")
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
        self.assertEqual(page.run_task.call_count, 2)
        self.assertTrue(
            all(callable(call.args[0]) for call in page.run_task.call_args_list)
        )

    def test_users_view_has_management_and_creation_tabs_for_admin(self):
        app_state = self._authenticated_state("admin_users_ui", "Admin")
        student_id = self._create_user("student_users_ui", "Student")
        view = users_view.build_users_view(app_state, Mock())

        self.assertEqual(
            _find_control(
                view,
                ft.Column,
                lambda control: control.scroll == ft.ScrollMode.AUTO,
            ).scroll,
            ft.ScrollMode.AUTO,
        )
        tab_buttons = [
            control
            for control in _walk_controls(view)
            if isinstance(control, ft.Button)
            and control.content in ("Manage users", "Create user")
        ]
        labels = [button.content for button in tab_buttons]
        self.assertEqual(labels, ["Manage users", "Create user"])

        def contains_text(control, text):
            return any(
                isinstance(child, ft.Text) and child.value == text
                for child in _walk_controls(control)
            )

        manage_content = next(
            control
            for control in _walk_controls(view)
            if isinstance(control, ft.ResponsiveRow)
            and len(control.controls) == 2
            and any(
                isinstance(child, ft.TextField) and child.label == "Search users"
                for child in _walk_controls(control)
            )
        )
        create_content = next(
            control
            for control in _walk_controls(view)
            if isinstance(control, ft.ResponsiveRow)
            and not control.visible
            and contains_text(control, "New account")
        )
        self.assertTrue(manage_content.visible)
        self.assertFalse(create_content.visible)
        tab_buttons[1].on_click(None)
        self.assertFalse(manage_content.visible)
        self.assertTrue(create_content.visible)
        tab_buttons[0].on_click(None)

        search = _find_control(
            view, ft.TextField, lambda control: control.label == "Search users"
        )
        search.value = "student_users_ui"
        search.on_change(None)
        visible_text = [
            control.value
            for control in _walk_controls(view)
            if isinstance(control, ft.Text)
        ]
        self.assertTrue(any("@student_users_ui" in text for text in visible_text))
        self.assertFalse(any("@admin_users_ui" in text for text in visible_text))

        search.value = ""
        search.on_change(None)
        admin_row = next(
            control
            for control in _walk_controls(view)
            if isinstance(control, ft.Container)
            and callable(control.on_click)
            and any(
                isinstance(child, ft.Text) and "@admin_users_ui" in child.value
                for child in _walk_controls(control)
            )
        )
        admin_row.on_click(None)
        visible_text = [
            control.value
            for control in _walk_controls(view)
            if isinstance(control, ft.Text)
        ]
        self.assertIn("@admin_users_ui", visible_text)

        reveal_email = _find_control(
            view,
            ft.OutlinedButton,
            lambda control: control.content == "Reveal email",
        )
        reveal_email.on_click(None)
        visible_text = [
            control.value
            for control in _walk_controls(view)
            if isinstance(control, ft.Text)
        ]
        self.assertIn("Email: admin_users_ui@example.test", visible_text)
        self.assertIn("Create account", visible_text)

        student_row = next(
            control
            for control in _walk_controls(view)
            if isinstance(control, ft.Container)
            and callable(control.on_click)
            and any(
                isinstance(child, ft.Text) and "@student_users_ui" in child.value
                for child in _walk_controls(control)
            )
        )
        student_row.on_click(None)

        profile_name = _find_control(
            view,
            ft.TextField,
            lambda control: control.label == "Display name"
            and control.value == "Student_Users_Ui",
        )
        profile_name.value = "Updated Student"
        _find_control(
            view,
            ft.TextField,
            lambda control: control.label == "Your password to confirm changes",
        ).value = self.password
        _find_control(
            view,
            ft.Button,
            lambda control: control.content == "Save profile",
        ).on_click(None)
        row = self.conn.execute(
            "SELECT display_name FROM users WHERE id = ?", (student_id,)
        ).fetchone()
        self.assertEqual(row["display_name"], "Updated Student")

        teacher_role = next(
            control
            for control in _walk_controls(view)
            if isinstance(control, ft.Checkbox) and control.label == "Teacher"
        )
        teacher_role.value = True
        student_role = next(
            control
            for control in _walk_controls(view)
            if isinstance(control, ft.Checkbox) and control.label == "Student"
        )
        student_role.value = False
        _find_control(
            view,
            ft.TextField,
            lambda control: control.label == "Your password to confirm changes",
        ).value = self.password
        _find_control(
            view,
            ft.Button,
            lambda control: control.content == "Save roles",
        ).on_click(None)
        assigned_roles = self.conn.execute(
            """
            SELECT r.name FROM roles r
            JOIN user_roles ur ON ur.role_id = r.id
            WHERE ur.user_id = ?
            """,
            (student_id,),
        ).fetchall()
        self.assertEqual([role["name"] for role in assigned_roles], ["Teacher"])

        _find_control(
            view,
            ft.TextField,
            lambda control: control.label == "Your password to confirm changes",
        ).value = self.password
        _find_control(
            view,
            ft.OutlinedButton,
            lambda control: control.content == "Deactivate account",
        ).on_click(None)
        row = self.conn.execute(
            "SELECT is_active FROM users WHERE id = ?", (student_id,)
        ).fetchone()
        self.assertEqual(row["is_active"], 0)

        _find_control(
            view, ft.TextField, lambda control: control.label == "New password"
        ).value = "ResetPassword!2026"
        _find_control(
            view,
            ft.TextField,
            lambda control: control.label == "Your password to confirm changes",
        ).value = self.password
        _find_control(
            view,
            ft.Button,
            lambda control: control.content == "Reset password",
        ).on_click(None)
        row = self.conn.execute(
            "SELECT must_change_password FROM users WHERE id = ?", (student_id,)
        ).fetchone()
        self.assertEqual(row["must_change_password"], 1)

    def test_users_view_does_not_list_accounts_without_read_permission(self):
        app_state = self._authenticated_state("student_no_users_ui", "Student")
        with patch("app.views.users_view.api.list_users") as list_users:
            view = users_view.build_users_view(app_state, Mock())

        list_users.assert_not_called()
        self.assertFalse(
            any(isinstance(control, ft.Tabs) for control in _walk_controls(view))
        )
        self.assertIn(
            "Your account does not have permission to view or create users.",
            [
                control.value
                for control in _walk_controls(view)
                if isinstance(control, ft.Text)
            ],
        )

    def test_users_view_create_tab_still_creates_an_account(self):
        app_state = self._authenticated_state("admin_create_ui", "Admin")
        view = users_view.build_users_view(app_state, Mock())
        values = {
            "Username": "created_from_ui",
            "Display name": "Created From UI",
            "Email": "created@example.test",
            "Password for the new account": "CreatePassword!2026",
            "Your admin password": self.password,
        }
        for label, value in values.items():
            _find_control(
                view, ft.TextField, lambda control, label=label: control.label == label
            ).value = value
        role_dropdown = _find_control(
            view, ft.Dropdown, lambda control: control.label == "Account role"
        )
        role_dropdown.value = role_dropdown.options[0].key

        create_button = next(
            control
            for control in _walk_controls(view)
            if isinstance(control, ft.Button)
            and any(
                isinstance(child, ft.Text) and child.value == "Create account"
                for child in _walk_controls(control)
            )
        )
        create_button.on_click(None)

        row = self.conn.execute(
            "SELECT username FROM users WHERE username = ?",
            ("created_from_ui",),
        ).fetchone()
        self.assertIsNotNone(row)

    def test_change_password_view_updates_password_and_session(self):
        app_state = self._authenticated_state("password_change_ui", "Student")
        self.conn.execute(
            "UPDATE users SET must_change_password = 1 WHERE username = ?",
            ("password_change_ui",),
        )
        self.conn.commit()
        old_token = app_state["token"]
        destinations = []
        view = change_password_view.build_change_password_view(
            app_state, destinations.append
        )

        _find_control(
            view, ft.TextField, lambda control: control.label == "Current password"
        ).value = self.password
        _find_control(
            view, ft.TextField, lambda control: control.label == "New password"
        ).value = "Zebra!Orbit#47"
        _find_control(
            view,
            ft.TextField,
            lambda control: control.label == "Confirm new password",
        ).value = "Zebra!Orbit#47"
        _find_control(
            view,
            ft.Button,
            lambda control: control.content == "Change password",
        ).on_click(None)

        row = self.conn.execute(
            "SELECT must_change_password FROM users WHERE username = ?",
            ("password_change_ui",),
        ).fetchone()
        self.assertEqual(row["must_change_password"], 0)
        self.assertNotEqual(app_state["token"], old_token)
        self.assertFalse(app_state["session"]["must_change_password"])
        self.assertEqual(destinations, ["menu"])

    def test_main_redirects_password_reset_sessions_to_change_password(self):
        self._create_user("forced_change_ui", "Student")
        self.conn.execute(
            "UPDATE users SET must_change_password = 1 WHERE username = ?",
            ("forced_change_ui",),
        )
        self.conn.commit()
        token = auth.login(self.conn, "forced_change_ui", self.password)["token"]
        captured = {}

        def fake_login_view(app_state, navigate):
            captured["app_state"] = app_state
            captured["navigate"] = navigate
            return ft.Container()

        page = SimpleNamespace(
            add=Mock(),
            update=Mock(),
            on_disconnect=None,
        )
        with (
            patch.object(app_main, "_prepare_database"),
            patch.object(app_main, "build_login_view", side_effect=fake_login_view),
        ):
            app_main.main(page)
            captured["app_state"]["token"] = token
            captured["navigate"]("menu")
            self.assertTrue(
                captured["app_state"]["session"].get("must_change_password")
            )
            root_slot = page.add.call_args.args[0]
            self.assertIn(
                "Your account must use a new password before you can continue.",
                [
                    control.value
                    for control in _walk_controls(root_slot.content)
                    if isinstance(control, ft.Text)
                ],
            )

        self.addCleanup(page.on_disconnect, None)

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
