import flet as ft
import store


def build_login_view(app_state: dict, navigate):
    mode = {"value": "login"}  # "login" | "signup"

    heading = ft.Text("Log In", size=28, weight=ft.FontWeight.BOLD, color="#1a1614")
    subtext = ft.Text("Enter your username and password to continue.", size=13, color="#6b5344")

    name_input = ft.TextField(
        label="Username / Explorer Name",
        hint_text="Enter your username",
        bgcolor="#ffffff",
        color="#1a1614",
        border_color="#a1a1aa",
    )
    role_select = ft.Dropdown(
        label="Select Role",
        visible=False,
        bgcolor="#ffffff",
        color="#1a1614",
        border_color="#a1a1aa",
        options=[
            ft.dropdown.Option("Student", "Student — Play published courses"),
            ft.dropdown.Option("Teacher", "Teacher — Create & append questions"),
            ft.dropdown.Option("Admin", "Admin — Approve drafts & manage catalog"),
            ft.dropdown.Option("Auditor", "Auditor — Inspect RBAC audit logs"),
        ],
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
    confirm_password_input = ft.TextField(
        label="Confirm Password",
        hint_text="Re-enter your password",
        password=True,
        can_reveal_password=True,
        visible=False,
        bgcolor="#ffffff",
        color="#1a1614",
        border_color="#a1a1aa",
    )
    error_msg = ft.Text("", size=12, color="#dc2626", weight=ft.FontWeight.W_500, visible=False)

    tab_login = ft.Button("Log In", bgcolor="#18181b", color="#ffffff", expand=True)
    tab_signup = ft.OutlinedButton("Create Account", expand=True)
    submit_btn = ft.Button("Log In ->", bgcolor="#18181b", color="#ffffff", height=44)

    def set_mode(next_mode: str):
        mode["value"] = next_mode
        error_msg.visible = False
        password_input.value = ""
        confirm_password_input.value = ""

        if next_mode == "login":
            tab_login.bgcolor = "#18181b"
            tab_login.color = "#ffffff"
            tab_signup.bgcolor = "#ffffff"
            tab_signup.color = "#1a1614"
            heading.value = "Log In"
            subtext.value = "Enter your username and password to continue."
            submit_btn.text = "Log In ->"
            role_select.visible = False
            role_select.value = None
            password_input.label = "Password"
            password_input.hint_text = "Enter your password"
            confirm_password_input.visible = False
        else:
            tab_signup.bgcolor = "#18181b"
            tab_signup.color = "#ffffff"
            tab_login.bgcolor = "#ffffff"
            tab_login.color = "#1a1614"
            heading.value = "Create Account"
            subtext.value = "Choose a username, role, and password."
            submit_btn.text = "Create Account ->"
            role_select.visible = True
            password_input.label = "Create Password"
            password_input.hint_text = "Create a password"
            confirm_password_input.visible = True

        card.update()

    def handle_submit(e):
        if mode["value"] == "signup":
            res = store.create_account(
                app_state,
                name_input.value or "",
                role_select.value or "",
                password_input.value or "",
                confirm_password_input.value or "",
            )
        else:
            res = store.login_account(
                app_state,
                name_input.value or "",
                password_input.value or "",
            )

        if not res.get("ok"):
            error_msg.value = res.get("error", "Authentication failed.")
            error_msg.visible = True
            error_msg.update()
            return

        navigate("menu")

    tab_login.on_click = lambda e: set_mode("login")
    tab_signup.on_click = lambda e: set_mode("signup")
    submit_btn.on_click = handle_submit
    name_input.on_submit = handle_submit
    password_input.on_submit = handle_submit
    confirm_password_input.on_submit = handle_submit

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
                ft.Row([tab_login, tab_signup], spacing=8),
                name_input,
                role_select,
                password_input,
                confirm_password_input,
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