"""Frontend tests for the PathRunner LMS Flet application."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import flet as ft
import pytest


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


@pytest.fixture()
def ui_state(tmp_path, monkeypatch):
    """Keep frontend persistence inside the pytest temporary directory."""
    monkeypatch.setattr(store, "STATE_FILE", tmp_path / "ui_test_state.json")
    return store.get_default_state()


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


def test_app_starts_with_login_view(ui_state):
    """Verify the real app entry point mounts its initial login screen."""
    page = SimpleNamespace(
        add=Mock(),
        update=Mock(),
        on_keyboard_event=None,
        on_resize=None,
    )

    app_main.main(page)

    assert page.title == "PathRunner LMS — Qwist"
    page.add.assert_called_once()
    screen_host = page.add.call_args.args[0]
    assert isinstance(screen_host, ft.Container)
    assert isinstance(screen_host.content, ft.Container)
    _find_control(
        screen_host.content,
        ft.TextField,
        lambda control: control.label == "Username / Explorer Name",
    )


def test_login_view_authenticates_and_navigates(ui_state, tmp_path):
    """Submit valid credentials through the login view callback."""
    created = store.create_account(
        ui_state, "teacher_ui", "Teacher", "Pass12345678", "Pass12345678"
    )
    assert created["ok"]
    ui_state["currentUserId"] = None

    destinations = []
    view = login_view.build_login_view(ui_state, destinations.append)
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

    assert destinations == ["menu"]
    assert store.get_current_user(ui_state)["name"] == "teacher_ui"
    assert (tmp_path / "ui_test_state.json").is_file()


def test_all_flet_views_build_for_an_authenticated_teacher(ui_state):
    """Smoke-test every view builder, including the main game screen."""
    navigate = lambda route: None
    assert isinstance(login_view.build_login_view(ui_state, navigate), ft.Container)
    assert isinstance(audit_view.build_audit_view(ui_state, navigate), ft.Container)
    assert isinstance(rbac_view.build_rbac_view(ui_state, navigate), ft.Container)

    created = store.create_account(
        ui_state, "teacher_ui", "Teacher", "Pass12345678", "Pass12345678"
    )
    assert created["ok"]
    assert isinstance(menu_view.build_menu_view(ui_state, navigate), ft.Container)
    assert isinstance(studio_view.build_studio_view(ui_state, navigate), ft.Container)
    assert isinstance(teacher_view.build_teacher_view(ui_state, navigate), ft.Container)

    page = SimpleNamespace(
        width=960,
        height=600,
        update=Mock(),
        run_task=Mock(side_effect=lambda task: task.close()),
    )
    assert isinstance(game_view.build_game_view(page, ui_state, navigate), ft.Container)
    page.run_task.assert_called_once()


@pytest.mark.parametrize(
    "role, permission, expected",
    [
        ("Student", "quiz:play", True),
        ("Student", "quiz:create", False),
        ("Student", "quiz:approve", False),
        ("Teacher", "quiz:create", True),
        ("Teacher", "quiz:approve", False),
        ("Admin", "quiz:approve", True),
        ("Auditor", "audit:read", True),
        ("Auditor", "quiz:create", False),
    ],
)
def test_frontend_role_permissions(ui_state, role, permission, expected):
    """Check that the legacy UI store applies its role permission table."""
    created = store.create_account(
        ui_state, f"user_{role.lower()}", role, "Pass12345678", "Pass12345678"
    )
    assert created["ok"]
    assert store.has_perm(ui_state, permission) is expected


@pytest.mark.parametrize(
    "role, allowed",
    [("Student", False), ("Teacher", True), ("Admin", True), ("Auditor", False)],
)
def test_studio_view_enforces_teacher_and_admin_access(ui_state, role, allowed):
    """Verify restricted roles are redirected before the studio is rendered."""
    created = store.create_account(
        ui_state, f"user_{role.lower()}", role, "Pass12345678", "Pass12345678"
    )
    assert created["ok"]
    destinations = []

    view = studio_view.build_studio_view(ui_state, destinations.append)

    assert isinstance(view, ft.Container)
    assert destinations == ([] if allowed else ["menu"])
    if not allowed:
        assert ui_state["auditLog"][0]["decision"] == "DENY"
