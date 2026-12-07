"""Automated frontend & Flet UI tests for PathRunner LMS (Qwist)."""
import copy
import sys
from pathlib import Path
import pytest

# Ensure repo root is on Python path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

store = pytest.importorskip("store", reason="store.py not found yet")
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
    """Provide an isolated frontend state without modifying real files."""
    monkeypatch.setattr(store, "STATE_FILE", tmp_path / "ui_test_state.json")
    return copy.deepcopy(store.get_default_state())


def test_all_flet_views_load_without_errors(ui_state):
    """Verify every Flet view builder constructs its UI container cleanly."""
    noop_nav = lambda route: None

    assert login_view.build_login_view(ui_state, noop_nav) is not None
    assert audit_view.build_audit_view(ui_state, noop_nav) is not None
    assert rbac_view.build_rbac_view(ui_state, noop_nav) is not None

    # Log in as Teacher so authenticated views render
    store.create_account(ui_state, "teacher_ui", "Teacher", "Pass12345678", "Pass12345678")
    assert menu_view.build_menu_view(ui_state, noop_nav) is not None
    assert studio_view.build_studio_view(ui_state, noop_nav) is not None
    assert teacher_view.build_teacher_view(ui_state, noop_nav) is not None


@pytest.mark.parametrize(
    "role, perm, expected",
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
def test_frontend_role_permissions(ui_state, role, perm, expected):
    """Verify frontend role gates match expected UI access."""
    store.create_account(ui_state, f"user_{role.lower()}", role, "Pass12345678", "Pass12345678")
    assert store.has_perm(ui_state, perm) is expected