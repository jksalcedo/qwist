import flet as ft
from app import db
from app.errors import AppError
from app.services import auth


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


def build_login_view(app_state: dict, navigate):
    heading = ft.Text("Log In", size=28, weight=ft.FontWeight.BOLD, color="#1a1614")
    subtext = ft.Text("Enter your username and password to continue.", size=13, color="#6b5344")

    username_input = ft.TextField(
        label="Username",
        hint_text="Enter your username",
        bgcolor="#ffffff",
        color="#1a1614",
        border_color="#a1a1aa",
    )
    password_input = ft.TextField(
        label="Password",
        hint_text="Enter your password",
        password=True,
        can_reveal_password=True,
        bgcolor="#ffffff",
        color="#1a1614",
        border_color="#a1a1aa",
    )
    error_msg = ft.Text("", size=12, color="#dc2626", weight=ft.FontWeight.W_500, visible=False)
    submit_btn = ft.Button("Log In ->", bgcolor="#18181b", color="#ffffff", height=44)

    def handle_submit(e):
        error_msg.visible = False
        conn = _get_conn(app_state)
        try:
            session = auth.login(
                conn,
                username_input.value or "",
                password_input.value or "",
            )
        except AppError as exc:
            error_msg.value = str(exc) or "Authentication failed."
            error_msg.visible = True
            if error_msg.page is not None:
                error_msg.update()
            return

        app_state["token"] = session["token"]
        app_state["session"] = session
        app_state["current_user"] = session["user"]
        app_state["currentUserId"] = session["user_id"]
        navigate("menu")

    submit_btn.on_click = handle_submit
    username_input.on_submit = handle_submit
    password_input.on_submit = handle_submit

    card = ft.Container(
        content=ft.Column(
            [
                ft.Text(
                    "PATHRUNNER LMS • RBAC CAVERN",
                    size=11,
                    weight=ft.FontWeight.BOLD,
                    color="#6b5344",
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Column([heading, subtext], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4),
                username_input,
                password_input,
                error_msg,
                submit_btn,
            ],
            spacing=12,
            tight=True,
        ),
        width=440,
        padding=24,
        bgcolor="#fbf6ee",
        border_radius=24,
        border=ft.Border.all(2.5, "#1a1614"),
    )

    return ft.Container(
        content=card,
        bgcolor="#f2b082",
        expand=True,
        padding=20,
        alignment=ft.Alignment.CENTER,
    )