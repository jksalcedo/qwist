from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import flet as ft
from app import config, db
from app.errors import AppError
from app.services import auth
from app.views.audit_view import build_audit_view
from app.views.change_password_view import build_change_password_view
from app.views.game_view import build_game_view
from app.views.login_view import build_login_view
from app.views.menu_view import build_menu_view
from app.views.rbac_view import build_rbac_view
from app.views.studio_view import build_studio_view
from app.views.teacher_view import build_teacher_view
from app.views.users_view import build_users_view

PROTECTED_ROUTES = {
    "menu",
    "game",
    "studio",
    "teacher",
    "rbac",
    "audit",
    "users",
    "change_password",
}


def _prepare_database() -> None:
    target_db = config.db_path()
    db.init_db(target_db)

    # Packaged builds start with an empty database, so seed the fictional demo
    # accounts here. ``seed_demo`` is idempotent and skips databases that
    # already contain users.
    try:
        from data.seed_demo import seed_demo
    except ImportError:
        # Seeding is optional; the login screen can still serve accounts that
        # were created through the admin UI.
        return
    with db.open_db(target_db) as conn:
        seed_demo(conn)


def main(page: ft.Page):
    page.title = "Qwist"
    page.padding = 0
    page.bgcolor = "#f2b082"

    target_db = config.db_path()
    _prepare_database()
    conn = db.connect(target_db)

    app_state = {
        "conn": conn,
        "db_conn": conn,
        "session": None,
        "current_user": None,
        "currentUserId": None,
        "activeQuizId": None,
        "activeFolderId": None,
        "highScore": 0,
        "lastScore": 0,
    }

    root_slot = ft.Container(expand=True)
    page.add(root_slot)

    def _has_valid_session() -> bool:
        token = app_state.get("token")
        if not token:
            return False
        try:
            session = auth.resolve_session(conn, token)
            app_state["session"] = session
            app_state["current_user"] = session["user"]
            app_state["currentUserId"] = session["user_id"]
            return True
        except AppError:
            app_state["token"] = None
            app_state["session"] = None
            app_state["current_user"] = None
            app_state["currentUserId"] = None
            return False

    def navigate(route: str):
        target = (route or "login").strip().lower()
        has_session = bool(app_state.get("token")) and _has_valid_session()
        if target in PROTECTED_ROUTES and not has_session:
            target = "login"
        elif has_session and app_state["session"].get("must_change_password"):
            if target != "change_password":
                target = "change_password"

        if target == "login":
            view = build_login_view(app_state, navigate)
        elif target == "change_password":
            view = build_change_password_view(app_state, navigate)
        elif target == "menu":
            view = build_menu_view(app_state, navigate)
        elif target == "game":
            view = build_game_view(page, app_state, navigate)
        elif target == "studio":
            view = build_studio_view(app_state, navigate)
        elif target == "teacher":
            view = build_teacher_view(app_state, navigate)
        elif target == "rbac":
            view = build_rbac_view(app_state, navigate)
        elif target == "audit":
            view = build_audit_view(app_state, navigate)
        elif target == "users":
            view = build_users_view(app_state, navigate)
        else:
            view = build_login_view(app_state, navigate)

        root_slot.content = view
        if getattr(page, "controls", None) is not None:
            page.update()

    def on_disconnect(e):
        conn.close()

    page.on_disconnect = on_disconnect
    navigate("login")


if __name__ == "__main__":
    ft.run(main)