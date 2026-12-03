import flet as ft
import store
from app.views.login_view import build_login_view
from app.views.menu_view import build_menu_view
from app.views.game_view import build_game_view
from app.views.studio_view import build_studio_view
from app.views.teacher_view import build_teacher_view
from app.views.rbac_view import build_rbac_view
from app.views.audit_view import build_audit_view


def main(page: ft.Page):
    page.title = "PathRunner LMS — Qwist"
    page.padding = 0
    page.spacing = 0

    app_state = store.load_state()
    screen_host = ft.Container(expand=True)

    def navigate(route: str):
        if route != "game":
            page.on_keyboard_event = None
            page.on_resize = None

        if route == "login":
            screen_host.content = build_login_view(app_state, navigate)
        elif route == "menu":
            screen_host.content = build_menu_view(app_state, navigate)
        elif route == "game":
            screen_host.content = build_game_view(page, app_state, navigate)
        elif route == "studio":
            screen_host.content = build_studio_view(app_state, navigate)
        elif route == "teacher":
            screen_host.content = build_teacher_view(app_state, navigate)
        elif route == "rbac":
            screen_host.content = build_rbac_view(app_state, navigate)
        elif route == "audit":
            screen_host.content = build_audit_view(app_state, navigate)
        else:
            screen_host.content = build_menu_view(app_state, navigate)

        page.update()

    page.add(screen_host)
    navigate("login")


if __name__ == "__main__":
    ft.run(main)