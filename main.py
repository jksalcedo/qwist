import flet as ft
import store
from app.views.login_view import build_login_view
from app.views.menu_view import build_menu_view
from app.views.game_view import build_game_view
from app.views.teacher_view import build_teacher_view


def main(page: ft.Page):
    page.title = "PathRunner LMS — Qwist"
    page.padding = 0
    page.spacing = 0

    app_state = store.load_state()
    screen_host = ft.Container(expand=True)

    routes = {
        "login": lambda: build_login_view(app_state, navigate),
        "menu": lambda: build_menu_view(app_state, navigate),
        "game": lambda: build_game_view(page, app_state, navigate),
        "teacher": lambda: build_teacher_view(app_state, navigate),
    }

    def navigate(route: str):
        if route != "game":
            page.on_keyboard_event = None
            page.on_resize = None

        builder = routes.get(route, routes["menu"])
        screen_host.content = builder()
        if screen_host.page is not None:
            page.update()

    page.add(screen_host)
    navigate("login")


if __name__ == "__main__":
    ft.run(main)
