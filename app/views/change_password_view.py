import flet as ft

from app import api
from app.errors import AppError
from app.utils.layout import safe_area


BG_BEIGE = "#efe7da"
CARD_WHITE = "#ffffff"
FIELD_BEIGE = "#faf6ef"
INK_BLACK = "#111111"
MUTED_BLACK = "#4a4640"
SUBTLE_BORDER = "#c9bfa9"
ERROR_FG = "#a62b1f"
ERROR_BG = "#fbece8"
OK_FG = "#1f5a37"
OK_BG = "#dcebdd"


def build_change_password_view(app_state: dict, navigate):
    token = app_state.get("token") or ""
    if not token:
        navigate("login")
        return ft.Container()

    try:
        session = api.me(token)
    except AppError:
        navigate("login")
        return ft.Container()

    required = bool(session.get("must_change_password"))
    user = session.get("user") or {}

    current_password = ft.TextField(
        label="Current password",
        password=True,
        can_reveal_password=True,
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        expand=True,
    )
    new_password = ft.TextField(
        label="New password",
        password=True,
        can_reveal_password=True,
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        expand=True,
    )
    confirm_password = ft.TextField(
        label="Confirm new password",
        password=True,
        can_reveal_password=True,
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        expand=True,
    )
    status_text = ft.Text("", size=12, weight=ft.FontWeight.W_600)
    status_box = ft.Container(
        content=status_text,
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        border_radius=12,
        visible=False,
    )

    def show_status(message: str, is_error: bool = False):
        status_text.value = message
        status_text.color = ERROR_FG if is_error else OK_FG
        status_box.bgcolor = ERROR_BG if is_error else OK_BG
        status_box.border = ft.Border.all(
            1.5, ERROR_FG if is_error else OK_FG
        )
        status_box.visible = bool(message)

    def refresh():
        try:
            mounted = root_container.page is not None
        except RuntimeError:
            return
        if mounted:
            root_container.update()

    change_button = ft.Button(
        "Change password",
        bgcolor=INK_BLACK,
        color=CARD_WHITE,
        height=46,
    )

    def handle_change_password(e):
        old_value = current_password.value or ""
        new_value = new_password.value or ""
        confirmation = confirm_password.value or ""
        if not old_value or not new_value or not confirmation:
            show_status("Complete all password fields.", is_error=True)
            refresh()
            return
        if new_value != confirmation:
            show_status("The new passwords do not match.", is_error=True)
            refresh()
            return

        change_button.disabled = True
        show_status("")
        refresh()
        try:
            result = api.change_password(token, old_value, new_value)
        except AppError as exc:
            change_button.disabled = False
            show_status(str(exc), is_error=True)
            refresh()
            return

        app_state["token"] = result["token"]
        updated_session = dict(session)
        updated_user = dict(updated_session["user"])
        updated_user["must_change_password"] = False
        updated_session.update(
            {
                "user": updated_user,
                "token": result["token"],
                "expires_at": result["expires_at"],
            }
        )
        updated_session["must_change_password"] = False
        app_state["session"] = updated_session
        app_state["current_user"] = updated_session["user"]
        app_state["currentUserId"] = updated_session["user_id"]
        current_password.value = ""
        new_password.value = ""
        confirm_password.value = ""
        navigate("menu")

    change_button.on_click = handle_change_password
    current_password.on_submit = handle_change_password
    new_password.on_submit = handle_change_password
    confirm_password.on_submit = handle_change_password

    def handle_sign_out(e):
        try:
            api.logout(token)
        except AppError as exc:
            show_status(str(exc), is_error=True)
            refresh()
            return
        app_state.pop("token", None)
        app_state["session"] = None
        app_state["current_user"] = None
        app_state["currentUserId"] = None
        navigate("login")

    name = user.get("display_name") or user.get("username") or "your account"
    header_controls = [
        ft.Text(
            "Change your password",
            size=26,
            weight=ft.FontWeight.BOLD,
            color=INK_BLACK,
        ),
        ft.Text(f"Signed in as {name}", size=12, color=MUTED_BLACK),
    ]
    if required:
        header_controls.append(
            ft.Container(
                content=ft.Text(
                    "Your account must use a new password before you can continue.",
                    size=12,
                    color=INK_BLACK,
                ),
                bgcolor="#f6e7c1",
                padding=12,
                border_radius=10,
            )
        )

    menu_button = ft.OutlinedButton(
        "Menu",
        on_click=lambda e: navigate("menu"),
        visible=not required,
    )
    sign_out_button = ft.TextButton(
        "Sign out",
        icon=ft.Icons.LOGOUT,
        on_click=handle_sign_out,
    )
    form = ft.Column(
        [
            *header_controls,
            status_box,
            current_password,
            new_password,
            confirm_password,
            ft.Text(
                "Use at least 12 characters with at least 3 of: lowercase, uppercase, number, symbol. "
                "Passwords are limited to 72 bytes.",
                size=11,
                color=MUTED_BLACK,
            ),
            ft.Row([change_button, menu_button, sign_out_button], wrap=True),
        ],
        spacing=14,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        tight=True,
    )
    card = ft.Container(
        content=form,
        padding=24,
        bgcolor=CARD_WHITE,
        border_radius=20,
        border=ft.Border.all(2, INK_BLACK),
    )
    root_container = ft.Container(
        content=safe_area(
            ft.Column(
                [
                    ft.ResponsiveRow(
                        [
                            ft.Container(
                                content=card,
                                col={"xs": 12, "sm": 10, "md": 8, "lg": 6, "xl": 5},
                            )
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                    )
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                expand=True,
                scroll=ft.ScrollMode.AUTO,
            )
        ),
        bgcolor=BG_BEIGE,
        expand=True,
        padding=20,
    )
    return root_container
