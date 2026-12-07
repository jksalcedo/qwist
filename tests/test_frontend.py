"""Frontend tests for the PathRunner LMS Flet application."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import flet as ft


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import main as app_main
import store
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
        state_file = Path(self.tmp_dir.name) / "ui_test_state.json"
        state_file_patch = patch.object(store, "STATE_FILE", state_file)
        state_file_patch.start()
        self.addCleanup(state_file_patch.stop)
        self.ui_state = store.get_default_state()

    def test_app_starts_with_login_view(self):
        """Verify the real app entry point mounts its initial login screen."""
        page = SimpleNamespace(
            add=Mock(),
            update=Mock(),
            on_keyboard_event=None,
            on_resize=None,
        )

        app_main.main(page)

        self.assertEqual(page.title, "PathRunner LMS — Qwist")
        page.add.assert_called_once()
        screen_host = page.add.call_args.args[0]
        self.assertIsInstance(screen_host, ft.Container)
        self.assertIsInstance(screen_host.content, ft.Container)
        _find_control(
            screen_host.content,
            ft.TextField,
            lambda control: control.label == "Username / Explorer Name",
        )

    def test_login_view_authenticates_and_navigates(self):
        """Submit valid credentials through the login view callback."""
        created = store.create_account(
            self.ui_state,
            "teacher_ui",
            "Teacher",
            "Pass12345678",
            "Pass12345678",
        )
        self.assertTrue(created["ok"])
        self.ui_state["currentUserId"] = None

        destinations = []
        view = login_view.build_login_view(self.ui_state, destinations.append)
        username = _find_control(
            view,
            ft.TextField,
            lambda control: control.label == "Username / Explorer Name",
        )
        password = _find_control(
            view, ft.TextField, lambda control: control.label == "Password"
        )
        submit = _find_control(
            view, ft.Button, lambda control: control.text == "Log In ->"
        )
        username.value = "teacher_ui"
        password.value = "Pass12345678"

        submit.on_click(None)

        self.assertEqual(destinations, ["menu"])
        self.assertEqual(store.get_current_user(self.ui_state)["name"], "teacher_ui")
        self.assertTrue((Path(self.tmp_dir.name) / "ui_test_state.json").is_file())

    def test_all_flet_views_build_for_an_authenticated_teacher(self):
        """Smoke-test every view builder, including the main game screen."""
        navigate = lambda route: None
        self.assertIsInstance(
            login_view.build_login_view(self.ui_state, navigate), ft.Container
        )
        self.assertIsInstance(
            audit_view.build_audit_view(self.ui_state, navigate), ft.Container
        )
        self.assertIsInstance(
            rbac_view.build_rbac_view(self.ui_state, navigate), ft.Container
        )

        created = store.create_account(
            self.ui_state,
            "teacher_ui",
            "Teacher",
            "Pass12345678",
            "Pass12345678",
        )
        self.assertTrue(created["ok"])
        self.assertIsInstance(
            menu_view.build_menu_view(self.ui_state, navigate), ft.Container
        )
        self.assertIsInstance(
            studio_view.build_studio_view(self.ui_state, navigate), ft.Container
        )
        self.assertIsInstance(
            teacher_view.build_teacher_view(self.ui_state, navigate), ft.Container
        )

        page = SimpleNamespace(
            width=960,
            height=600,
            update=Mock(),
            run_task=Mock(side_effect=lambda task: task.close()),
        )
        game = game_view.build_game_view(page, self.ui_state, navigate)
        self.assertIsInstance(game, ft.Container)
        page.run_task.assert_called_once()

    def test_frontend_role_permissions(self):
        """Check that the legacy UI store applies its role permission table."""
        cases = (
            ("Student", "quiz:play", True),
            ("Student", "quiz:create", False),
            ("Student", "quiz:approve", False),
            ("Teacher", "quiz:create", True),
            ("Teacher", "quiz:approve", False),
            ("Admin", "quiz:approve", True),
            ("Auditor", "audit:read", True),
            ("Auditor", "quiz:create", False),
        )
        for role, permission, expected in cases:
            with self.subTest(role=role, permission=permission):
                state = store.get_default_state()
                created = store.create_account(
                    state,
                    f"user_{role.lower()}",
                    role,
                    "Pass12345678",
                    "Pass12345678",
                )
                self.assertTrue(created["ok"])
                self.assertIs(store.has_perm(state, permission), expected)

    def test_studio_view_enforces_teacher_and_admin_access(self):
        """Verify restricted roles are redirected before the studio is rendered."""
        for role, allowed in (
            ("Student", False),
            ("Teacher", True),
            ("Admin", True),
            ("Auditor", False),
        ):
            with self.subTest(role=role):
                state = store.get_default_state()
                created = store.create_account(
                    state,
                    f"user_{role.lower()}",
                    role,
                    "Pass12345678",
                    "Pass12345678",
                )
                self.assertTrue(created["ok"])
                destinations = []

                view = studio_view.build_studio_view(state, destinations.append)

                self.assertIsInstance(view, ft.Container)
                self.assertEqual(destinations, [] if allowed else ["menu"])
                if not allowed:
                    self.assertEqual(state["auditLog"][0]["decision"], "DENY")


if __name__ == "__main__":
    unittest.main()
