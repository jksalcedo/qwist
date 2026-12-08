from collections.abc import Callable

import flet as ft
from app import api
from app.errors import AppError

PREFERRED_ROLE_ORDER = ["Student", "Teacher", "Auditor", "Admin"]

# Palette (shared with the login, menu and game views)
BG_BEIGE = "#efe7da"
CARD_WHITE = "#ffffff"
FIELD_BEIGE = "#faf6ef"
INK_BLACK = "#111111"
MUTED_BLACK = "#4a4640"
SUBTLE_BORDER = "#c9bfa9"
HINT_GREY = "#7c756b"
HOVER_INK = "#2e2b27"
SELECTED_MUTED = "#d9d2c3"
DISABLED_INK = "#8c867a"
OK_FG = "#1f5a37"
OK_BG = "#dcebdd"
WARN_FG = "#7a5200"
WARN_BG = "#f6e7c1"
ERROR_FG = "#a62b1f"
ERROR_BG = "#fbece8"
ONLINE_DOT = "#2e8b57"


def _styled_field(**kwargs) -> ft.TextField:
    """Shared look for the text inputs."""
    idle_border = ft.OutlineInputBorder(
        border_radius=12, side=ft.BorderSide(1.5, SUBTLE_BORDER)
    )
    focused_border = ft.OutlineInputBorder(
        border_radius=12, side=ft.BorderSide(2.5, INK_BLACK)
    )
    return ft.TextField(
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        cursor_color=INK_BLACK,
        label_style=ft.TextStyle(color=MUTED_BLACK, size=13),
        hint_style=ft.TextStyle(color=HINT_GREY, size=13),
        text_size=14,
        border={
            ft.ControlState.DEFAULT: idle_border,
            ft.ControlState.FOCUSED: focused_border,
        },
        content_padding=ft.Padding.symmetric(horizontal=14, vertical=14),
        **kwargs,
    )


def _section_title(text: str) -> ft.Text:
    return ft.Text(text, size=14, weight=ft.FontWeight.BOLD, color=INK_BLACK)


def _password_rules(pw: str) -> list[tuple[str, bool, bool]]:
    """Return (label, met, violated) for each password rule.

    This is guidance only; the server stays the authority on what is accepted.
    """
    classes = sum(
        [
            any(c.islower() for c in pw),
            any(c.isupper() for c in pw),
            any(c.isdigit() for c in pw),
            any(not c.isalnum() for c in pw),
        ]
    )
    too_long = len(pw.encode("utf-8")) > 72
    has_text = bool(pw)
    return [
        ("At least 12 characters", has_text and len(pw) >= 12, False),
        (
            "3 or more of: lowercase, uppercase, number, symbol",
            has_text and classes >= 3,
            False,
        ),
        ("72 bytes or fewer", has_text and not too_long, has_text and too_long),
    ]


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
    can_read_users = "user:read" in perms
    can_create_user = "user:create" in perms
    can_reveal_email = "user:read_pii" in perms
    can_update_user = "user:update" in perms
    can_deactivate_user = "user:deactivate" in perms
    can_reactivate_user = "user:reactivate" in perms
    can_reset_password = "user:reset_password" in perms
    can_assign_roles = "role:assign" in perms
    can_revoke_roles = "role:revoke" in perms

    available_roles: list[dict] = []
    if can_read_users or can_create_user or can_assign_roles:
        try:
            raw_roles = api.list_roles(token)
            if isinstance(raw_roles, list):
                available_roles = raw_roles
        except AppError:
            available_roles = []

    def _role_sort_key(role_obj: dict) -> tuple[int, str]:
        r_name = str(role_obj.get("name", role_obj.get("id", ""))).strip()
        try:
            idx = [r.lower() for r in PREFERRED_ROLE_ORDER].index(r_name.lower())
        except ValueError:
            idx = len(PREFERRED_ROLE_ORDER)
        return (idx, r_name.lower())

    roles_to_show = sorted(available_roles, key=_role_sort_key)
    if not roles_to_show and can_create_user:
        roles_to_show = [{"id": r, "name": r} for r in PREFERRED_ROLE_ORDER]

    # ------------------------------------------------------------------ fields
    _dropdown_kwargs = dict(
        label="Account role",
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        text_style=ft.TextStyle(color=INK_BLACK),
        text_size=14,
        disabled=not can_create_user,
    )
    try:
        role_dropdown = ft.Dropdown(
            border_color=SUBTLE_BORDER,
            focused_border_color=INK_BLACK,
            border_radius=12,
            **_dropdown_kwargs,
        )
    except TypeError:
        role_dropdown = ft.Dropdown(**_dropdown_kwargs)

    for r in roles_to_show:
        r_id = str(r.get("id", r.get("role_id", ""))).strip()
        r_name = str(r.get("name", r.get("role_name", r_id))).strip()
        if r_id:
            role_dropdown.options.append(
                ft.dropdown.Option(
                    r_id,
                    r_name.title(),
                    style=ft.ButtonStyle(color=INK_BLACK),
                )
            )

    if role_dropdown.options:
        role_dropdown.value = role_dropdown.options[0].key

    username_input = _styled_field(
        label="Username",
        hint_text="e.g., student.leo",
        prefix_icon=ft.Icons.PERSON_OUTLINE,
        disabled=not can_create_user,
        autofocus=can_create_user,
    )
    display_name_input = _styled_field(
        label="Display name",
        hint_text="e.g., Leo Santos",
        prefix_icon=ft.Icons.BADGE_OUTLINED,
        disabled=not can_create_user,
    )
    email_input = _styled_field(
        label="Email",
        hint_text="e.g., leo.santos@example.edu",
        prefix_icon=ft.Icons.MAIL_OUTLINE,
        keyboard_type=ft.KeyboardType.EMAIL,
        disabled=not can_create_user,
    )

    rules_col = ft.Column(spacing=4, tight=True)

    def _render_rules(pw: str):
        rows = []
        for label, met, violated in _password_rules(pw):
            if violated:
                icon, color = ft.Icons.CANCEL_OUTLINED, ERROR_FG
            elif met:
                icon, color = ft.Icons.CHECK_CIRCLE, OK_FG
            else:
                icon, color = ft.Icons.RADIO_BUTTON_UNCHECKED, HINT_GREY
            rows.append(
                ft.Row(
                    [
                        ft.Icon(icon, size=14, color=color),
                        ft.Text(label, size=11, color=color if (met or violated) else MUTED_BLACK),
                    ],
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )
        rules_col.controls = rows

    def handle_password_change(e):
        _render_rules(password_input.value or "")
        try:
            mounted = rules_col.page is not None
        except RuntimeError:
            return
        if mounted:
            rules_col.update()

    password_input = _styled_field(
        label="Password for the new account",
        hint_text="Enter a strong password",
        prefix_icon=ft.Icons.LOCK_OUTLINE,
        password=True,
        can_reveal_password=True,
        disabled=not can_create_user,
        on_change=handle_password_change,
    )
    actor_password_input = _styled_field(
        label="Your admin password",
        hint_text="Re-enter your password to confirm",
        prefix_icon=ft.Icons.VERIFIED_USER_OUTLINED,
        password=True,
        can_reveal_password=True,
        disabled=not can_create_user,
    )
    _render_rules("")

    # ------------------------------------------------------------------ status
    status_icon = ft.Icon(ft.Icons.ERROR_OUTLINE, size=18, color=ERROR_FG)
    status_text = ft.Text("", size=13, weight=ft.FontWeight.W_600, expand=True)
    status_box = ft.Container(
        content=ft.Row(
            [status_icon, status_text],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        border_radius=12,
        visible=False,
    )

    def show_status(msg: str, is_error: bool = False):
        status_text.value = msg
        status_box.visible = bool(msg)
        if is_error:
            status_box.bgcolor = ERROR_BG
            status_box.border = ft.Border.all(1.5, ERROR_FG)
            status_text.color = ERROR_FG
            status_icon.icon = ft.Icons.ERROR_OUTLINE
            status_icon.color = ERROR_FG
        else:
            status_box.bgcolor = OK_BG
            status_box.border = ft.Border.all(1.5, OK_FG)
            status_text.color = OK_FG
            status_icon.icon = ft.Icons.CHECK_CIRCLE_OUTLINE
            status_icon.color = OK_FG

    def _refresh():
        try:
            mounted = root_container.page is not None
        except RuntimeError:
            return
        if mounted:
            root_container.update()

    def handle_user_filter_change(e):
        render_user_list()
        _refresh()

    user_state = {"items": [], "selected": None, "revealed_email": None}
    user_search = _styled_field(
        label="Search users",
        hint_text="Username, display name, masked email, or role",
        prefix_icon=ft.Icons.SEARCH,
        on_change=handle_user_filter_change,
        expand=True,
    )
    role_filter = ft.Dropdown(
        label="Role",
        value="all",
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        text_style=ft.TextStyle(color=INK_BLACK),
        options=[
            ft.dropdown.Option(
                "all", "All roles", style=ft.ButtonStyle(color=INK_BLACK)
            )
        ]
        + [
            ft.dropdown.Option(
                str(role.get("id")),
                str(role.get("name", role.get("id", ""))),
                style=ft.ButtonStyle(color=INK_BLACK),
            )
            for role in roles_to_show
            if role.get("id") is not None
        ],
        on_select=handle_user_filter_change,
        expand=True,
    )
    sort_filter = ft.Dropdown(
        label="Sort by",
        value="username",
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        text_style=ft.TextStyle(color=INK_BLACK),
        options=[
            ft.dropdown.Option(
                value, label, style=ft.ButtonStyle(color=INK_BLACK)
            )
            for value, label in [
                ("username", "Username A-Z"),
                ("display_name", "Name A-Z"),
                ("created_at", "Oldest first"),
                ("status", "Active first"),
            ]
        ],
        on_select=handle_user_filter_change,
        expand=True,
    )
    status_filter = ft.Dropdown(
        label="Status",
        value="all",
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        text_style=ft.TextStyle(color=INK_BLACK),
        options=[
            ft.dropdown.Option(
                value,
                label,
                style=ft.ButtonStyle(color=INK_BLACK),
            )
            for value, label in [
                ("all", "All statuses"),
                ("active", "Active"),
                ("inactive", "Inactive"),
            ]
        ],
        on_select=handle_user_filter_change,
        expand=True,
    )
    user_count_text = ft.Text("", size=12, color=MUTED_BLACK)
    user_list_col = ft.Column(spacing=8, tight=True)
    user_detail_col = ft.Column(spacing=10, tight=True)
    action_password_input = _styled_field(
        label="Your password to confirm changes",
        hint_text="Required for administrative actions",
        prefix_icon=ft.Icons.VERIFIED_USER_OUTLINED,
        password=True,
        can_reveal_password=True,
    )
    profile_display_name_input = _styled_field(label="Display name")
    profile_email_input = _styled_field(
        label="New email (optional)",
        hint_text="Leave blank to keep the current email",
        keyboard_type=ft.KeyboardType.EMAIL,
    )
    reset_password_input = _styled_field(
        label="New password",
        hint_text="Set a temporary password",
        password=True,
        can_reveal_password=True,
    )
    role_choice_checkboxes: dict[str, ft.Checkbox] = {}

    def render_user_list():
        term = (user_search.value or "").strip().casefold()
        role_id = role_filter.value or "all"
        status_value = status_filter.value or "all"
        sort_value = sort_filter.value or "username"
        users = []
        role_names_by_id = {
            str(role.get("id")): str(role.get("name", ""))
            for role in roles_to_show
        }
        for user in user_state["items"]:
            roles = user.get("roles") or []
            searchable = " ".join(
                [
                    str(user.get("username") or ""),
                    str(user.get("display_name") or ""),
                    str(user.get("email") or ""),
                    " ".join(str(role) for role in roles),
                ]
            ).casefold()
            if term and term not in searchable:
                continue
            if role_id != "all" and role_names_by_id.get(role_id) not in roles:
                continue
            if status_value == "active" and not user.get("is_active"):
                continue
            if status_value == "inactive" and user.get("is_active"):
                continue
            users.append(user)

        if sort_value == "display_name":
            users.sort(key=lambda user: str(user.get("display_name") or "").casefold())
        elif sort_value == "created_at":
            users.sort(key=lambda user: str(user.get("created_at") or ""))
        elif sort_value == "status":
            users.sort(
                key=lambda user: (
                    not bool(user.get("is_active")),
                    str(user.get("username") or "").casefold(),
                )
            )
        else:
            users.sort(key=lambda user: str(user.get("username") or "").casefold())

        user_count_text.value = f"{len(users)} account{'s' if len(users) != 1 else ''}"
        user_list_col.controls.clear()
        if not users:
            user_list_col.controls.append(
                ft.Text(
                    "No accounts match these filters.",
                    size=12,
                    color=MUTED_BLACK,
                )
            )
            return

        selected_id = (user_state["selected"] or {}).get("id")
        for user in users:
            user_id = user["id"]
            username = user.get("username") or "Unknown user"
            display_name = user.get("display_name") or username
            roles_text = ", ".join(user.get("roles") or []) or "No roles"
            is_active = bool(user.get("is_active"))
            user_list_col.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(
                                        display_name,
                                        size=14,
                                        weight=ft.FontWeight.BOLD,
                                        color=INK_BLACK,
                                        expand=True,
                                    ),
                                    ft.Text(
                                        "Active" if is_active else "Inactive",
                                        size=11,
                                        weight=ft.FontWeight.BOLD,
                                        color=OK_FG if is_active else ERROR_FG,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                            ft.Text(f"@{username}", size=12, color=MUTED_BLACK),
                            ft.Text(roles_text, size=11, color=MUTED_BLACK),
                            ft.Text(
                                user.get("email") or "No email",
                                size=11,
                                color=MUTED_BLACK,
                            ),
                        ],
                        spacing=4,
                        tight=True,
                    ),
                    bgcolor=SELECTED_MUTED if user_id == selected_id else CARD_WHITE,
                    padding=12,
                    border_radius=12,
                    border=ft.Border.all(
                        1.5 if user_id == selected_id else 1,
                        INK_BLACK if user_id == selected_id else SUBTLE_BORDER,
                    ),
                    on_click=lambda e, selected_user_id=user_id: select_user(
                        selected_user_id
                    ),
                )
            )

    def refresh_user_list():
        if not can_read_users:
            return
        try:
            user_state["items"] = api.list_users(token)
        except AppError as exc:
            user_state["items"] = []
            show_status(f"Could not load users: {exc}", is_error=True)
        render_user_list()

    def refresh_selected_user(user_id: str):
        try:
            selected = api.get_user(token, user_id)
        except AppError as exc:
            user_state["selected"] = None
            user_state["revealed_email"] = None
            role_choice_checkboxes.clear()
            render_user_list()
            user_detail_col.controls = [
                ft.Text(f"Could not load account: {exc}", color=ERROR_FG, size=12)
            ]
            return
        reset_password_input.value = ""
        user_state["selected"] = selected
        user_state["revealed_email"] = None
        render_user_details()
        render_user_list()

    def select_user(user_id: str):
        show_status("")
        refresh_selected_user(user_id)
        _refresh()

    def _run_selected_action(
        action: Callable[[str, str], dict], success_message: str
    ) -> bool:
        selected = user_state["selected"]
        if not selected:
            show_status("Select a user first.", is_error=True)
            _refresh()
            return False
        password = action_password_input.value or ""
        if not password:
            show_status("Enter your password to confirm this action.", is_error=True)
            _refresh()
            return False
        try:
            action(selected["id"], password)
        except AppError as exc:
            action_password_input.value = ""
            show_status(str(exc), is_error=True)
            _refresh()
            return False
        action_password_input.value = ""
        show_status(success_message)
        refresh_user_list()
        refresh_selected_user(selected["id"])
        _refresh()
        return True

    def handle_update_profile(e):
        selected = user_state["selected"]
        if not selected or not can_update_user:
            return
        display_name = (profile_display_name_input.value or "").strip()
        email = (profile_email_input.value or "").strip()
        if not display_name and not email:
            show_status("Enter a display name or a new email.", is_error=True)
            _refresh()
            return

        def update_profile(user_id: str, actor_password: str):
            api.update_user(
                token,
                user_id,
                display_name=display_name or None,
                email=email or None,
                actor_password=actor_password,
            )

        if _run_selected_action(update_profile, "User profile updated."):
            profile_email_input.value = ""

    def handle_update_roles(e):
        selected = user_state["selected"]
        if not selected or not can_assign_roles:
            return
        role_ids = [
            role_id
            for role_id, checkbox in role_choice_checkboxes.items()
            if checkbox.value
        ]
        current_role_names = {
            str(role).casefold() for role in (selected.get("roles") or [])
        }
        current_role_ids = {
            str(role.get("id"))
            for role in roles_to_show
            if str(role.get("name", role.get("id", ""))).casefold()
            in current_role_names
        }
        if current_role_ids - set(role_ids) and not can_revoke_roles:
            show_status("Your account cannot remove user roles.", is_error=True)
            _refresh()
            return

        def update_roles(user_id: str, actor_password: str):
            api.set_user_roles(
                token,
                user_id,
                role_ids=role_ids,
                actor_password=actor_password,
            )

        _run_selected_action(update_roles, "User roles updated.")

    def handle_toggle_active(e):
        selected = user_state["selected"]
        if not selected:
            return
        new_active = not bool(selected.get("is_active"))
        if new_active and not can_reactivate_user:
            show_status("Your account cannot reactivate users.", is_error=True)
            _refresh()
            return
        if not new_active and not can_deactivate_user:
            show_status("Your account cannot deactivate users.", is_error=True)
            _refresh()
            return

        def toggle_active(user_id: str, actor_password: str):
            api.set_user_active(
                token,
                user_id,
                active=new_active,
                actor_password=actor_password,
            )

        _run_selected_action(
            toggle_active,
            "User account reactivated." if new_active else "User account deactivated.",
        )

    def handle_reset_password(e):
        selected = user_state["selected"]
        if not selected or not can_reset_password:
            return
        new_password = reset_password_input.value or ""
        if not new_password:
            show_status("Enter a new password.", is_error=True)
            _refresh()
            return

        def reset_account_password(user_id: str, actor_password: str):
            api.reset_password(
                token,
                user_id,
                new_password=new_password,
                actor_password=actor_password,
            )

        if _run_selected_action(
            reset_account_password,
            "Password reset. The user must change it at next sign-in.",
        ):
            reset_password_input.value = ""

    def handle_reveal_email(e):
        selected = user_state["selected"]
        if not selected or not can_reveal_email:
            return
        try:
            email_data = api.reveal_email(token, selected["id"])
        except AppError as exc:
            show_status(str(exc), is_error=True)
        else:
            user_state["revealed_email"] = email_data.get("email") or ""
            show_status(
                "Email revealed. This access is recorded in the audit log.",
                is_error=False,
            )
        render_user_details()
        _refresh()

    def render_user_details():
        selected = user_state["selected"]
        role_choice_checkboxes.clear()
        if not selected:
            user_detail_col.controls = [
                ft.Text("Select a user to view account details.", size=13, color=MUTED_BLACK)
            ]
            return

        user_id = selected["id"]
        is_self = user_id == actor.get("id")
        roles = selected.get("roles") or []
        role_names = {str(role).casefold() for role in roles}
        email_value = user_state["revealed_email"]
        if email_value is None:
            email_value = selected.get("email") or "No email"

        details = [
            ft.Text(
                selected.get("display_name") or selected.get("username") or "User",
                size=20,
                weight=ft.FontWeight.BOLD,
                color=INK_BLACK,
            ),
            ft.Text(f"Username: {selected.get('username', '')}", size=12, color=MUTED_BLACK),
            ft.Text(f"Email: {email_value}", size=12, color=MUTED_BLACK),
            ft.Text(
                f"Roles: {', '.join(roles) or 'No roles'}",
                size=12,
                color=MUTED_BLACK,
            ),
            ft.Text(
                f"Status: {'Active' if selected.get('is_active') else 'Inactive'}"
                f" • Created: {selected.get('created_at') or 'Unknown'}"
                f" • Last login: {selected.get('last_login_at') or 'Never'}",
                size=11,
                color=MUTED_BLACK,
            ),
            ft.Text(
                "Password change required at next sign-in"
                if selected.get("must_change_password")
                else "Password change not required",
                size=11,
                color=WARN_FG if selected.get("must_change_password") else MUTED_BLACK,
            ),
        ]

        if (
            can_reveal_email
            and selected.get("email_masked", True)
            and user_state["revealed_email"] is None
        ):
            details.append(
                ft.TextButton(
                    "Reveal email",
                    icon=ft.Icons.VISIBILITY_OUTLINED,
                    on_click=handle_reveal_email,
                )
            )

        action_controls = []
        if can_update_user:
            profile_display_name_input.value = selected.get("display_name") or ""
            profile_email_input.value = ""
            action_controls.extend(
                [
                    _section_title("Edit profile"),
                    profile_display_name_input,
                    profile_email_input,
                    ft.Button("Save profile", on_click=handle_update_profile),
                ]
            )

        if can_assign_roles:
            role_choice_checkboxes.clear()
            role_check_controls = []
            for role in roles_to_show:
                role_id = str(role.get("id", ""))
                role_name = str(role.get("name", role_id))
                if not role_id:
                    continue
                checkbox = ft.Checkbox(
                    label=role_name,
                    value=role_name.casefold() in role_names,
                    label_style=ft.TextStyle(color=INK_BLACK, size=12),
                    check_color=CARD_WHITE,
                    fill_color=INK_BLACK,
                    disabled=is_self
                    or (role_name.casefold() in role_names and not can_revoke_roles),
                )
                role_choice_checkboxes[role_id] = checkbox
                role_check_controls.append(checkbox)
            action_controls.extend(
                [
                    _section_title("Roles"),
                    ft.Column(role_check_controls, spacing=2, tight=True)
                    if role_check_controls
                    else ft.Text("No roles available.", size=12, color=MUTED_BLACK),
                    ft.Button(
                        "Save roles",
                        on_click=handle_update_roles,
                        disabled=is_self or not role_check_controls,
                    ),
                ]
            )

        if can_deactivate_user or can_reactivate_user or can_reset_password:
            if (selected.get("is_active") and can_deactivate_user) or (
                not selected.get("is_active") and can_reactivate_user
            ):
                action_controls.append(
                    ft.Button(
                        "Deactivate account"
                        if selected.get("is_active")
                        else "Reactivate account",
                        on_click=handle_toggle_active,
                        disabled=is_self,
                    )
                )
            if can_reset_password:
                action_controls.extend(
                    [
                        _section_title("Reset password"),
                        reset_password_input,
                        ft.Button(
                            "Reset password",
                            on_click=handle_reset_password,
                            disabled=is_self,
                        ),
                        ft.Text(
                            "The user will be required to change this password at next sign-in.",
                            size=11,
                            color=MUTED_BLACK,
                        ),
                    ]
                )

        requires_confirmation = (
            can_update_user
            or can_assign_roles
            or can_deactivate_user
            or can_reactivate_user
            or can_reset_password
        )
        if requires_confirmation:
            action_password_input.value = ""
            details.append(action_password_input)
        details.extend(action_controls)
        user_detail_col.controls = details

    def handle_refresh_users(e):
        refresh_user_list()
        _refresh()

    manage_panel = ft.Column(
        [
            ft.Row(
                [
                    user_search,
                    ft.Button(
                        "Refresh",
                        icon=ft.Icons.REFRESH,
                        on_click=handle_refresh_users,
                    ),
                ],
                spacing=8,
                wrap=True,
            ),
            ft.ResponsiveRow(
                [
                    ft.Column([role_filter], col={"xs": 12, "sm": 4}),
                    ft.Column([status_filter], col={"xs": 12, "sm": 4}),
                    ft.Column([sort_filter], col={"xs": 12, "sm": 4}),
                ],
                run_spacing=8,
            ),
            user_count_text,
            ft.ResponsiveRow(
                [
                    ft.Column(
                        [user_list_col],
                        col={"xs": 12, "lg": 5},
                    ),
                    ft.Column(
                        [user_detail_col],
                        col={"xs": 12, "lg": 7},
                    ),
                ],
                run_spacing=12,
            ),
        ],
        spacing=10,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
    if can_read_users:
        refresh_user_list()
    else:
        user_list_col.controls = [
            ft.Text("Your account cannot view users.", size=12, color=MUTED_BLACK)
        ]

    # ------------------------------------------------------------------ button
    create_label = ft.Text("Create account", size=14, weight=ft.FontWeight.BOLD, color=CARD_WHITE)
    create_icon = ft.Icon(ft.Icons.PERSON_ADD_ALT_1, size=18, color=CARD_WHITE)
    create_spinner = ft.ProgressRing(
        width=16, height=16, stroke_width=2, color=CARD_WHITE, visible=False
    )

    def _set_busy(busy: bool):
        create_spinner.visible = busy
        create_icon.visible = not busy
        create_label.value = "Creating…" if busy else "Create account"
        create_btn.disabled = busy or not can_create_user

    def handle_create_user(e):
        if not can_create_user:
            show_status("Access denied: your account cannot create users.", is_error=True)
            _refresh()
            return

        username = (username_input.value or "").strip()
        display_name = (display_name_input.value or "").strip()
        email = (email_input.value or "").strip()
        new_password = password_input.value or ""
        admin_password = actor_password_input.value or ""
        selected_role_id = (role_dropdown.value or "").strip()

        if (
            not username
            or not display_name
            or not email
            or not new_password
            or not admin_password
            or not selected_role_id
        ):
            show_status(
                "Fill out the username, display name, email, role, new password, and your admin password.",
                is_error=True,
            )
            _refresh()
            return

        role_ids = [int(selected_role_id)] if selected_role_id.isdigit() else [selected_role_id]

        show_status("")
        _set_busy(True)
        _refresh()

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
            _set_busy(False)
            show_status(str(exc) or "Could not create user.", is_error=True)
            _refresh()
            return
        except Exception:
            _set_busy(False)
            _refresh()
            raise

        _set_busy(False)
        created_name = created.get("username") if isinstance(created, dict) else username
        username_input.value = ""
        display_name_input.value = ""
        email_input.value = ""
        password_input.value = ""
        actor_password_input.value = ""
        _render_rules("")
        if can_read_users:
            refresh_user_list()
        show_status(
            f"Account created for '{created_name}' ({selected_role_id}).",
            is_error=False,
        )
        _refresh()

    create_btn = ft.Button(
        content=ft.Row(
            [create_icon, create_spinner, create_label],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
            tight=True,
        ),
        height=48,
        disabled=not can_create_user,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: INK_BLACK,
                ft.ControlState.HOVERED: HOVER_INK,
                ft.ControlState.DISABLED: DISABLED_INK,
            },
            color=CARD_WHITE,
            elevation=0,
            shape=ft.RoundedRectangleBorder(radius=12),
        ),
        on_click=handle_create_user,
    )

    # ------------------------------------------------------------------ header
    display_name = actor.get("display_name") or actor.get("username") or "User"
    avatar = ft.Container(
        content=ft.Text(
            display_name[:1].upper(),
            size=14,
            weight=ft.FontWeight.BOLD,
            color=CARD_WHITE,
        ),
        width=34,
        height=34,
        bgcolor=INK_BLACK,
        border_radius=17,
        alignment=ft.Alignment.CENTER,
    )
    user_block = ft.Row(
        [
            ft.Stack(
                [
                    avatar,
                    ft.Container(
                        width=10,
                        height=10,
                        border_radius=5,
                        bgcolor=ONLINE_DOT,
                        border=ft.Border.all(2, CARD_WHITE),
                        right=0,
                        bottom=0,
                    ),
                ],
                width=34,
                height=34,
            ),
            ft.Column(
                [
                    ft.Text(
                        display_name,
                        size=13,
                        weight=ft.FontWeight.BOLD,
                        color=INK_BLACK,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Text(roles_label, size=11, color=MUTED_BLACK),
                ],
                spacing=0,
                tight=True,
            ),
        ],
        spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        tight=True,
    )
    menu_btn = ft.OutlinedButton(
        "Menu",
        icon=ft.Icons.ARROW_BACK,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: CARD_WHITE,
                ft.ControlState.HOVERED: FIELD_BEIGE,
            },
            color=INK_BLACK,
            icon_color=INK_BLACK,
            side=ft.BorderSide(1.5, INK_BLACK),
            shape=ft.RoundedRectangleBorder(radius=12),
        ),
        on_click=lambda e: navigate("menu"),
    )
    top_bar = ft.Row(
        [menu_btn, user_block],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        wrap=True,
        run_spacing=8,
    )

    title_block = ft.Column(
        [
            ft.Text(
                "User administration",
                size=28,
                weight=ft.FontWeight.BOLD,
                color=INK_BLACK,
            ),
            ft.Text(
                "View accounts, manage access, or create a new account.",
                size=13,
                color=MUTED_BLACK,
            ),
        ],
        spacing=4,
        tight=True,
    )

    # ---------------------------------------------------------------- sections
    form_column = ft.Column(
        [
            ft.Divider(height=1, color=SUBTLE_BORDER),
            _section_title("Account details"),
            role_dropdown,
            username_input,
            display_name_input,
            email_input,
            ft.Divider(height=1, color=SUBTLE_BORDER),
            _section_title("Password"),
            password_input,
            rules_col,
            ft.Divider(height=1, color=SUBTLE_BORDER),
            _section_title("Confirm it's you"),
            actor_password_input,
            ft.Text("Required to create accounts.", size=11, color=MUTED_BLACK),
            create_btn,
        ],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        spacing=14,
        tight=True,
    )

    card = ft.Container(
        content=form_column,
        padding=ft.Padding.symmetric(horizontal=28, vertical=28),
        bgcolor=CARD_WHITE,
        border_radius=24,
        border=ft.Border.all(2, INK_BLACK),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=0,
            color=INK_BLACK,
            offset=ft.Offset(6, 6),
        ),
    )

    tab_headers = []
    tab_views = []
    if can_read_users:
        tab_headers.append(ft.Tab(label="Manage users"))
        tab_views.append(
            ft.Container(
                content=manage_panel,
                padding=ft.Padding.symmetric(vertical=16),
                expand=True,
            )
        )
    if can_create_user:
        tab_headers.append(ft.Tab(label="Create user"))
        tab_views.append(
            ft.Container(
                content=ft.ResponsiveRow(
                    [
                        ft.Container(
                            content=card,
                            col={"xs": 12, "sm": 10, "md": 8, "lg": 7, "xl": 6},
                        )
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                padding=ft.Padding.symmetric(vertical=16),
                expand=True,
            )
        )

    if len(tab_headers) > 1:
        page_content = ft.Tabs(
            length=len(tab_headers),
            expand=True,
            content=ft.Column(
                [
                    ft.TabBar(
                        tabs=tab_headers,
                        label_color=INK_BLACK,
                        unselected_label_color=MUTED_BLACK,
                        indicator_color=INK_BLACK,
                    ),
                    ft.TabBarView(controls=tab_views, expand=True),
                ],
                expand=True,
            ),
        )
    elif tab_views:
        page_content = tab_views[0]
    else:
        page_content = ft.Container(
            content=ft.Text(
                "Your account does not have permission to view or create users.",
                size=13,
                color=WARN_FG,
            ),
            bgcolor=WARN_BG,
            padding=16,
            border_radius=12,
        )

    shell = ft.Column(
        [top_bar, title_block, status_box, page_content],
        spacing=14,
        expand=True,
        scroll=ft.ScrollMode.AUTO,
    )

    root_container = ft.Container(
        content=shell,
        bgcolor=BG_BEIGE,
        expand=True,
        padding=20,
    )
    return root_container