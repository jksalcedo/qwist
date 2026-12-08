import flet as ft
from app import api
from app.errors import AppError


def build_users_view(app_state: dict, navigate):
    token = app_state.get("token") or ""
    if not token:
        navigate("login")
        return ft.Container()

    try:
        me_data = api.me(token)
    except AppError:
        navigate("login")
        return ft.Container()

    actor = me_data.get("user") or {}
    roles_list = me_data.get("roles") or []
    roles_label = ", ".join(roles_list) or "User"
    perms = set(me_data.get("permissions") or [])
    can_create_user = "user:create" in perms

    available_roles: list[dict] = []
    if can_create_user:
        try:
            raw_roles = api.list_roles(token)
            if isinstance(raw_roles, list):
                available_roles = raw_roles
        except AppError:
            available_roles = []

    role_dropdown = ft.Dropdown(
        label="Account Role",
        bgcolor="#ffffff",
        color="#1a1614",
        disabled=not can_create_user,
    )

    student_or_teacher_roles = [
        r
        for r in available_roles
        if str(r.get("name", r.get("role_name", ""))).strip().lower() in ("student", "teacher")
    ]
    roles_to_show = student_or_teacher_roles if student_or_teacher_roles else available_roles

    for r in roles_to_show:
        r_id = str(r.get("id", r.get("role_id", "")))
        r_name = str(r.get("name", r.get("role_name", r_id)))
        if r_id:
            role_dropdown.options.append(ft.dropdown.Option(r_id, r_name.title()))

    if role_dropdown.options:
        role_dropdown.value = role_dropdown.options[0].key

    username_input = ft.TextField(
        label="Username",
        hint_text="e.g., student.leo or teacher.rei",
        bgcolor="#ffffff",
        color="#1a1614",
        disabled=not can_create_user,
    )
    display_name_input = ft.TextField(
        label="Display Name",
        hint_text="e.g., Leo Santos",
        bgcolor="#ffffff",
        color="#1a1614",
        disabled=not can_create_user,
    )
    email_input = ft.TextField(
        label="Email",
        hint_text="e.g., leo.santos@example.edu",
        bgcolor="#ffffff",
        color="#1a1614",
        disabled=not can_create_user,
    )
    password_input = ft.TextField(
        label="New Account Password (12+ chars, 3+ char classes)",
        hint_text="Enter strong password for new user",
        password=True,
        can_reveal_password=True,
        bgcolor="#ffffff",
        color="#1a1614",
        disabled=not can_create_user,
    )
    actor_password_input = ft.TextField(
        label="Your Admin Password (Required)",
        hint_text="Re-enter your admin password to confirm",
        password=True,
        can_reveal_password=True,
        bgcolor="#ffffff",
        color="#1a1614",
        disabled=not can_create_user,
    )

    status_text = ft.Text("", size=12, weight=ft.FontWeight.W_600, visible=False)
    status_box = ft.Container(
        content=status_text,
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        border_radius=14,
        visible=False,
    )

    def show_status(msg: str, is_error: bool = False):
        status_text.value = msg
        status_text.visible = bool(msg)
        status_box.visible = bool(msg)
        if is_error:
            status_box.bgcolor = "#fee2e2"
            status_text.color = "#991b1b"
        else:
            status_box.bgcolor = "#d1fae5"
            status_text.color = "#065f46"

    def handle_create_user(e):
        if not can_create_user:
            show_status("Access denied: your account cannot create users.", is_error=True)
            if getattr(root_container, "page", None) is not None:
                root_container.update()
            return

        username = (username_input.value or "").strip()
        display_name = (display_name_input.value or "").strip()
        email = (email_input.value or "").strip()
        new_password = password_input.value or ""
        admin_password = actor_password_input.value or ""
        selected_role_id = role_dropdown.value

        if (
            not username
            or not display_name
            or not email
            or not new_password
            or not admin_password
            or not selected_role_id
        ):
            show_status(
                "Please fill out username, display name, email, role, new password, and your admin password.",
                is_error=True,
            )
            if getattr(root_container, "page", None) is not None:
                root_container.update()
            return

        role_ids = [int(selected_role_id)] if selected_role_id.isdigit() else [selected_role_id]

        try:
            created = api.create_user(
                token,
                username=username,
                display_name=display_name,
                email=email,
                password=new_password,
                role_ids=role_ids,
                actor_password=admin_password,
            )
        except AppError as exc:
            show_status(str(exc) or "Could not create user.", is_error=True)
            if getattr(root_container, "page", None) is not None:
                root_container.update()
            return

        created_name = created.get("username") if isinstance(created, dict) else username
        username_input.value = ""
        display_name_input.value = ""
        email_input.value = ""
        password_input.value = ""
        actor_password_input.value = ""
        show_status(f"Account created for '{created_name}'.", is_error=False)
        if getattr(root_container, "page", None) is not None:
            root_container.update()

    create_btn = ft.Button(
        "Create Account",
        bgcolor="#18181b",
        color="#ffffff",
        height=44,
        disabled=not can_create_user,
        on_click=handle_create_user,
    )

    actor_pill = ft.Container(
        content=ft.Row(
            [
                ft.Container(width=10, height=10, border_radius=5, bgcolor="#10b981"),
                ft.Text(
                    f"{actor.get('display_name') or actor.get('username')} • {roles_label}",
                    size=12,
                    weight=ft.FontWeight.W_600,
                    color="#1a1614",
                ),
            ],
            spacing=8,
            tight=True,
        ),
        bgcolor="#ffffff",
        padding=ft.Padding.symmetric(horizontal=14, vertical=6),
        border_radius=20,
        border=ft.Border.all(2, "#1a1614"),
    )

    card = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.OutlinedButton("<- Menu", on_click=lambda e: navigate("menu")),
                        actor_pill,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Column(
                    [
                        ft.Text(
                            "ADMIN IDENTITY MANAGEMENT",
                            size=11,
                            weight=ft.FontWeight.BOLD,
                            color="#6b5344",
                        ),
                        ft.Text(
                            "Create Student or Teacher Account",
                            size=24,
                            weight=ft.FontWeight.BOLD,
                            color="#1a1614",
                        ),
                        ft.Text(
                            "Passwords must be 12+ characters (max 72 bytes) with at least 3 character classes.",
                            size=12,
                            color="#6b5344",
                        ),
                    ],
                    spacing=4,
                    tight=True,
                ),
                role_dropdown,
                username_input,
                display_name_input,
                email_input,
                password_input,
                actor_password_input,
                status_box,
                create_btn,
            ],
            spacing=12,
            tight=True,
        ),
        width=520,
        padding=24,
        bgcolor="#fbf6ee",
        border_radius=24,
        border=ft.Border.all(2.5, "#1a1614"),
    )

    root_container = ft.Container(
        content=card,
        bgcolor="#f2b082",
        expand=True,
        padding=20,
        alignment=ft.Alignment.CENTER,
    )
    return root_container