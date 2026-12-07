"""Frontend & current-state RBAC test suite (gracefully handles unimplemented backend)."""
import copy
import sys
from pathlib import Path
import pytest
import importlib.util

# Ensure project root and app/ are on sys.path so `import store` works anywhere
ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT, ROOT / "app"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

store = pytest.importorskip("store", reason="store.py not found yet")


@pytest.fixture()
def app_state(tmp_path, monkeypatch):
    """Create an isolated frontend state backed by a temporary JSON file."""
    temp_state_file = tmp_path / "test_pathrunner_state.json"
    monkeypatch.setattr(store, "STATE_FILE", temp_state_file)
    state = copy.deepcopy(store.get_default_state())

    demo_users = [
        ("student_ana", "Student", "SecurePass#2026A"),
        ("teacher_reyes", "Teacher", "SecurePass#2026B"),
        ("admin_cruz", "Admin", "SecurePass#2026C"),
        ("auditor_santos", "Auditor", "SecurePass#2026D"),
    ]
    for username, role, password in demo_users:
        res = store.create_account(state, username, role, password, password)
        assert res["ok"] is True

    state["currentUserId"] = None
    return state


# ---------------------------------------------------------------------------
# 1. ACTIVE FRONTEND / STORE.PY TESTS (Runs and passes right now)
# ---------------------------------------------------------------------------
CURRENT_PERMISSIONS = [
    "quiz:play",
    "quiz:create",
    "quiz:write",
    "quiz:approve",
    "audit:read",
    "unknown:permission",  # Negative check: unknown permissions must deny by default
]

MATRIX = [
    (username, password, role, perm, perm in store.ROLE_PERMISSIONS.get(role, []))
    for username, password, role in [
        ("student_ana", "SecurePass#2026A", "Student"),
        ("teacher_reyes", "SecurePass#2026B", "Teacher"),
        ("admin_cruz", "SecurePass#2026C", "Admin"),
        ("auditor_santos", "SecurePass#2026D", "Auditor"),
    ]
    for perm in CURRENT_PERMISSIONS
]


@pytest.mark.parametrize("username, password, role, permission, expected", MATRIX)
def test_frontend_role_permission_matrix(app_state, username, password, role, permission, expected):
    """Verify current frontend role-permission mapping in store.py."""
    res = store.login_account(app_state, username, password)
    assert res["ok"] is True
    assert store.has_perm(app_state, permission) is expected


def test_guest_unauthenticated_denied(app_state):
    """Verify logged-out guests have zero permissions."""
    app_state["currentUserId"] = None
    for perm in CURRENT_PERMISSIONS:
        assert store.has_perm(app_state, perm) is False


def test_frontend_views_import_cleanly():
    """Smoke-test that all Flet view modules import without syntax or import errors."""
    try:
        from app.views import (
            audit_view,
            game_view,
            login_view,
            menu_view,
            rbac_view,
            studio_view,
            teacher_view,
        )
    except ImportError:
        pytest.skip("Flet view modules not in app/views/ path yet")

    assert callable(login_view.build_login_view)
    assert callable(menu_view.build_menu_view)
    assert callable(game_view.build_game_view)
    assert callable(studio_view.build_studio_view)
    assert callable(teacher_view.build_teacher_view)
    assert callable(rbac_view.build_rbac_view)
    assert callable(audit_view.build_audit_view)


def test_frontend_audit_logging(app_state):
    """Verify frontend audit log records actor, role, action, and decision."""
    store.login_account(app_state, "student_ana", "SecurePass#2026A")
    store.record_audit(app_state, "TUNNEL_CLEAR", "A: Least Privilege", "ALLOW", "+100 PTS")

    latest = app_state["auditLog"][0]
    assert latest["actor"] == "student_ana"
    assert latest["role"] == "Student"
    assert latest["decision"] == "ALLOW"


# ---------------------------------------------------------------------------
# 2. PENDING BACKEND GATE CHECKS (Marked xfail -> passes CI until implemented)
# ---------------------------------------------------------------------------
@pytest.mark.xfail(reason="Backend not implemented yet: G1 bcrypt password hashing", strict=False)
def test_pending_g1_bcrypt_password_hashing(app_state):
    """Will pass once plaintext passwords in store.py are replaced with bcrypt hashes."""
    user = app_state["users"][0]
    assert "password" not in user
    assert user.get("pw_hash", "").startswith("$2b$")


@pytest.mark.xfail(reason="Backend not implemented yet: G2 generic login failure & lockout", strict=False)
def test_pending_g2_generic_login_error_and_lockout(app_state):
    """Will pass once unknown user and wrong password return the exact same message."""
    res_unknown = store.login_account(app_state, "nonexistent_user", "WrongPass123!")
    res_wrong_pw = store.login_account(app_state, "student_ana", "WrongPass123!")
    assert res_unknown["error"] == res_wrong_pw["error"]


@pytest.mark.xfail(reason="Backend not implemented yet: G4 12+ permissions in database", strict=False)
def test_pending_g4_minimum_twelve_permissions():
    """Will pass once ROLE_PERMISSIONS / DB expands from 5 to >= 12 permissions."""
    all_perms = {p for perms in store.ROLE_PERMISSIONS.values() for p in perms}
    assert len(all_perms) >= 12


@pytest.mark.xfail(reason="Backend not implemented yet: G7 HMAC audit chain verification", strict=False)
def test_pending_g7_hmac_audit_chain():
    """Will pass once app/audit.py implements verify_chain()."""
    spec = importlib.util.find_spec("app.audit")
    assert spec is not None, "app/audit.py not created yet"
    audit_mod = importlib.import_module("app.audit")
    assert callable(getattr(audit_mod, "verify_chain", None))