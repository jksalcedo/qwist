from collections.abc import Callable

import flet as ft
from app import api
from app.errors import AppError
from app.utils.layout import safe_area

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


# ---------------------------------------------------------------- style helpers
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


def _styled_dropdown(**kwargs) -> ft.Dropdown:
    """Shared look for dropdowns; falls back to a plain one if a border prop is unsupported."""
    base = dict(
        bgcolor=FIELD_BEIGE,
        color=INK_BLACK,
        text_style=ft.TextStyle(color=INK_BLACK),
        text_size=14,
        **kwargs,
    )
    try:
        return ft.Dropdown(
            border_color=SUBTLE_BORDER,
            focused_border_color=INK_BLACK,
            border_radius=12,
            **base,
        )
    except TypeError:
        return ft.Dropdown(**base)


def _filled_style(bg: str, hover: str) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        bgcolor={
            ft.ControlState.DEFAULT: bg,
            ft.ControlState.HOVERED: hover,
            ft.ControlState.DISABLED: DISABLED_INK,
        },
        color=CARD_WHITE,
        icon_color=CARD_WHITE,
        elevation=0,
        shape=ft.RoundedRectangleBorder(radius=12),
    )


def _outline_style() -> ft.ButtonStyle:
    return ft.ButtonStyle(
        bgcolor={
            ft.ControlState.DEFAULT: CARD_WHITE,
            ft.ControlState.HOVERED: FIELD_BEIGE,
        },
        color=INK_BLACK,
        icon_color=INK_BLACK,
        side=ft.BorderSide(1.5, INK_BLACK),
        shape=ft.RoundedRectangleBorder(radius=12),
    )


def _tab_style(active: bool) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        bgcolor={
            ft.ControlState.DEFAULT: INK_BLACK if active else CARD_WHITE,
            ft.ControlState.HOVERED: HOVER_INK if active else FIELD_BEIGE,
        },
        color=CARD_WHITE if active else INK_BLACK,
        elevation=0,
        side=ft.BorderSide(1.5, INK_BLACK),
        shape=ft.RoundedRectangleBorder(radius=999),
    )


def _active_pill(is_active: bool) -> ft.Container:
    return ft.Container(
        content=ft.Text(
            "Active" if is_active else "Inactive",
            size=11,
            weight=ft.FontWeight.BOLD,
            # Same pairing the menu uses for Published (green) / Draft (amber)
            color=OK_FG if is_active else WARN_FG,
        ),
        bgcolor=OK_BG if is_active else WARN_BG,
        padding=ft.Padding.symmetric(horizontal=10, vertical=3),
        border_radius=999,
    )


def _section_title(text: str) -> ft.Text:
    return ft.Text(text, size=14, weight=ft.FontWeight.BOLD, color=INK_BLACK)


def _panel(content: ft.Control) -> ft.Container:
    """Inner white panel, same look as the menu page's panels."""
    return ft.Container(
        content=content,
        bgcolor=CARD_WHITE,
        padding=18,
        border_radius=18,
        border=ft.Border.all(1.5, SUBTLE_BORDER),
    )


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
    role_dropdown = _styled_dropdown(
        label="Account role",
        disabled=not can_create_user,
    )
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
        autofocus=False,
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
                        ft.Text(
                            label,
                            size=11,
                            color=color if (met or violated) else MUTED_BLACK,
                        ),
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

    # NOTE: none of the filter controls use expand=True; they sit inside
    # ResponsiveRow containers so layout stays bounded.
    user_search = _styled_field(
        label="Search users",
        hint_text="Username, name, masked email, or role",
        prefix_icon=ft.Icons.SEARCH,
        on_change=handle_user_filter_change,
    )
    role_filter = _styled_dropdown(
        label="Role",
        value="all",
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
    )
    sort_filter = _styled_dropdown(
        label="Sort by",
        value="username",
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
    )
    status_filter = _styled_dropdown(
        label="Status",
        value="all",
        options=[
            ft.dropdown.Option(
                value, label, style=ft.ButtonStyle(color=INK_BLACK)
            )
            for value, label in [
                ("all", "All statuses"),
                ("active", "Active"),
                ("inactive", "Inactive"),
            ]
        ],
        on_select=handle_user_filter_change,
    )
    user_count_text = ft.Text("", size=12, color=MUTED_BLACK)
    # Fixed height + own scroll so a long list doesn't push the details panel away.
    user_list_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, height=520)
    user_detail_col = ft.Column(
        spacing=12,
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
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
            is_sel = user_id == selected_id

            user_list_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(
                                ft.Icons.CHECK_CIRCLE
                                if is_sel
                                else ft.Icons.RADIO_BUTTON_UNCHECKED,
                                size=18,
                                color=CARD_WHITE if is_sel else SUBTLE_BORDER,
                            ),
                            ft.Column(
                                [
                                    ft.Text(
                                        display_name,
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color=CARD_WHITE if is_sel else INK_BLACK,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        f"@{username} • {roles_text}",
                                        size=11,
                                        color=SELECTED_MUTED if is_sel else MUTED_BLACK,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        user.get("email") or "No email",
                                        size=11,
                                        color=SELECTED_MUTED if is_sel else HINT_GREY,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                                spacing=2,
                                tight=True,
                                expand=True,
                            ),
                            _active_pill(is_active),
                        ],
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=INK_BLACK if is_sel else FIELD_BEIGE,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                    border_radius=14,
                    border=ft.Border.all(
                        1.5, INK_BLACK if is_sel else SUBTLE_BORDER
                    ),
                    ink=True,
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
                ft.Text(
                    "Select a user to view account details.",
                    size=13,
                    color=MUTED_BLACK,
                )
            ]
            return

        user_id = selected["id"]
        is_self = user_id == actor.get("id")
        roles = selected.get("roles") or []
        role_names = {str(role).casefold() for role in roles}
        email_value = user_state["revealed_email"]
        if email_value is None:
            email_value = selected.get("email") or "No email"
        is_active = bool(selected.get("is_active"))

        details: list[ft.Control] = [
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text("Selected account", size=12, color=MUTED_BLACK),
                            ft.Text(
                                selected.get("display_name")
                                or selected.get("username")
                                or "User",
                                size=18,
                                weight=ft.FontWeight.BOLD,
                                color=INK_BLACK,
                            ),
                            ft.Text(
                                f"@{selected.get('username', '')}",
                                size=12,
                                color=MUTED_BLACK,
                            ),
                        ],
                        spacing=3,
                        tight=True,
                        expand=True,
                    ),
                    _active_pill(is_active),
                ],
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            ft.Divider(height=1, color=SUBTLE_BORDER),
            ft.Text(f"Email: {email_value}", size=12, color=MUTED_BLACK),
            ft.Text(
                f"Roles: {', '.join(roles) or 'No roles'}",
                size=12,
                color=MUTED_BLACK,
            ),
            ft.Text(
                f"Created: {selected.get('created_at') or 'Unknown'}"
                f" • Last login: {selected.get('last_login_at') or 'Never'}",
                size=11,
                color=MUTED_BLACK,
            ),
        ]

        if selected.get("must_change_password"):
            details.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(
                                ft.Icons.WARNING_AMBER_ROUNDED,
                                color=WARN_FG,
                                size=18,
                            ),
                            ft.Text(
                                "Password change required at next sign-in.",
                                size=12,
                                color=WARN_FG,
                                expand=True,
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    bgcolor=WARN_BG,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                    border_radius=12,
                )
            )

        if (
            can_reveal_email
            and selected.get("email_masked", True)
            and user_state["revealed_email"] is None
        ):
            details.append(
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Reveal email",
                            icon=ft.Icons.VISIBILITY_OUTLINED,
                            style=_outline_style(),
                            on_click=handle_reveal_email,
                        )
                    ]
                )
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
            details.extend(
                [
                    ft.Divider(height=1, color=SUBTLE_BORDER),
                    _section_title("Confirm it's you"),
                    action_password_input,
                ]
            )

        if can_update_user:
            profile_display_name_input.value = selected.get("display_name") or ""
            profile_email_input.value = ""
            details.extend(
                [
                    ft.Divider(height=1, color=SUBTLE_BORDER),
                    _section_title("Edit profile"),
                    profile_display_name_input,
                    profile_email_input,
                    ft.Row(
                        [
                            ft.Button(
                                "Save profile",
                                icon=ft.Icons.SAVE_OUTLINED,
                                height=44,
                                style=_filled_style(INK_BLACK, HOVER_INK),
                                on_click=handle_update_profile,
                            )
                        ]
                    ),
                ]
            )

        if can_assign_roles:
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
            details.extend(
                [
                    ft.Divider(height=1, color=SUBTLE_BORDER),
                    _section_title("Roles"),
                    ft.Column(role_check_controls, spacing=2, tight=True)
                    if role_check_controls
                    else ft.Text("No roles available.", size=12, color=MUTED_BLACK),
                    ft.Row(
                        [
                            ft.Button(
                                "Save roles",
                                icon=ft.Icons.SAVE_OUTLINED,
                                height=44,
                                style=_filled_style(INK_BLACK, HOVER_INK),
                                on_click=handle_update_roles,
                                disabled=is_self or not role_check_controls,
                            )
                        ]
                    ),
                ]
            )

        can_toggle = (is_active and can_deactivate_user) or (
            not is_active and can_reactivate_user
        )
        if can_toggle or can_reset_password:
            details.append(ft.Divider(height=1, color=SUBTLE_BORDER))
            details.append(_section_title("Account actions"))
        if can_toggle:
            details.append(
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Deactivate account" if is_active else "Reactivate account",
                            icon=ft.Icons.BLOCK
                            if is_active
                            else ft.Icons.CHECK_CIRCLE_OUTLINE,
                            height=44,
                            style=_outline_style(),
                            on_click=handle_toggle_active,
                            disabled=is_self,
                        )
                    ]
                )
            )
        if can_reset_password:
            details.extend(
                [
                    reset_password_input,
                    ft.Row(
                        [
                            ft.Button(
                                "Reset password",
                                icon=ft.Icons.LOCK_RESET,
                                height=44,
                                style=_filled_style(INK_BLACK, HOVER_INK),
                                on_click=handle_reset_password,
                                disabled=is_self,
                            )
                        ]
                    ),
                    ft.Text(
                        "The user will be required to change this password at next sign-in.",
                        size=11,
                        color=MUTED_BLACK,
                    ),
                ]
            )

        user_detail_col.controls = details

    def handle_refresh_users(e):
        refresh_user_list()
        _refresh()

    refresh_btn = ft.TextButton(
        "Refresh",
        icon=ft.Icons.REFRESH,
        style=ft.ButtonStyle(color=INK_BLACK),
        on_click=handle_refresh_users,
    )

    # --------------------------------------------------------------- manage tab
    # Filters: stacked on phones, 3-across on tablets, stacked again inside the
    # narrow left column on desktop (same trick as the audit page's stat cards).
    filter_col = {"xs": 12, "sm": 4, "lg": 12}
    accounts_panel = _panel(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [_section_title("Accounts"), user_count_text],
                            spacing=2,
                            tight=True,
                        ),
                        refresh_btn,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                user_search,
                ft.ResponsiveRow(
                    [
                        ft.Container(role_filter, col=filter_col),
                        ft.Container(status_filter, col=filter_col),
                        ft.Container(sort_filter, col=filter_col),
                    ],
                    run_spacing=8,
                ),
                ft.Divider(height=1, color=SUBTLE_BORDER),
                user_list_col,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=12,
            tight=True,
        )
    )
    details_panel = _panel(user_detail_col)

    manage_content = ft.ResponsiveRow(
        [
            ft.Container(accounts_panel, col={"xs": 12, "lg": 5}),
            ft.Container(details_panel, col={"xs": 12, "lg": 7}),
        ],
        vertical_alignment=ft.CrossAxisAlignment.START,
        run_spacing=18,
        visible=False,
    )

    if can_read_users:
        refresh_user_list()
        render_user_details()
    else:
        user_list_col.controls = [
            ft.Text("Your account cannot view users.", size=12, color=MUTED_BLACK)
        ]

    # --------------------------------------------------------------- create tab
    create_label = ft.Text(
        "Create account", size=14, weight=ft.FontWeight.BOLD, color=CARD_WHITE
    )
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
        style=_filled_style(INK_BLACK, HOVER_INK),
        on_click=handle_create_user,
    )

    create_form = _panel(
        ft.Column(
            [
                ft.Text(
                    "New account",
                    size=18,
                    weight=ft.FontWeight.BOLD,
                    color=INK_BLACK,
                ),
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
    )

    create_content = ft.ResponsiveRow(
        [
            ft.Container(
                create_form,
                col={"xs": 12, "sm": 10, "md": 8, "lg": 7, "xl": 6},
            )
        ],
        alignment=ft.MainAxisAlignment.CENTER,
        visible=False,
    )

    # ------------------------------------------------------------- tab switcher
    available_tabs: list[tuple[str, str, ft.Control]] = []
    if can_read_users:
        available_tabs.append(("manage", "Manage users", manage_content))
    if can_create_user:
        available_tabs.append(("create", "Create user", create_content))

    tab_buttons: dict[str, ft.Button] = {}
    active_tab = {"key": available_tabs[0][0] if available_tabs else None}

    def apply_tab_state():
        for key, _label, content in available_tabs:
            is_active = key == active_tab["key"]
            content.visible = is_active
            tab_buttons[key].style = _tab_style(is_active)

    def set_tab(key: str):
        if active_tab["key"] == key:
            return
        active_tab["key"] = key
        show_status("")
        apply_tab_state()
        _refresh()

    for key, label, _content in available_tabs:
        tab_buttons[key] = ft.Button(
            label,
            style=_tab_style(False),
            height=40,
            on_click=lambda e, k=key: set_tab(k),
        )
    apply_tab_state()

    tab_switcher = ft.Row(
        list(tab_buttons.values()),
        spacing=8,
        wrap=True,
        run_spacing=8,
        visible=len(available_tabs) > 1,
    )

    no_access_box = ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=WARN_FG, size=18),
                ft.Text(
                    "Your account does not have permission to view or create users.",
                    size=13,
                    color=WARN_FG,
                    expand=True,
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        bgcolor=WARN_BG,
        padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        border_radius=12,
        visible=not available_tabs,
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
        width=36,
        height=36,
        bgcolor=INK_BLACK,
        border_radius=18,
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
                width=36,
                height=36,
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
        style=_outline_style(),
        on_click=lambda e: navigate("menu"),
    )

    title_block = ft.Column(
        [
            ft.Text(
                "User administration",
                size=30,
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

    # Side-by-side on tablet/desktop (md+), stacked cleanly on phones (xs/sm)
    header_section = ft.ResponsiveRow(
        [
            ft.Container(content=title_block, col={"xs": 12, "md": 7}),
            ft.Container(
                content=ft.Row(
                    [user_block, menu_btn],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                col={"xs": 12, "md": 5},
            ),
        ],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        run_spacing=12,
    )

    # ------------------------------------------------------------------ layout
    content_col = ft.Column(
        [
            header_section,
            ft.Divider(height=1, color=SUBTLE_BORDER),
            tab_switcher,
            status_box,
            no_access_box,
            manage_content,
            create_content,
        ],
        spacing=18,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        tight=True,
    )

    card = ft.Container(
        content=content_col,
        padding=ft.Padding.symmetric(horizontal=24, vertical=24),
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

    # Scales across phones (xs=12), tablets (sm/md=11), and desktop/widescreen (lg/xl=10, xxl=9)
    shell = ft.Column(
        [
            ft.ResponsiveRow(
                [
                    ft.Container(
                        content=card,
                        col={"xs": 12, "sm": 11, "md": 11, "lg": 10, "xl": 10, "xxl": 9},
                    )
                ],
                alignment=ft.MainAxisAlignment.CENTER,
            )
        ],
        scroll=ft.ScrollMode.AUTO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        expand=True,
    )

    root_container = ft.Container(
        content=safe_area(shell),
        bgcolor=BG_BEIGE,
        expand=True,
        padding=16,
    )

    # Force the beige/black palette onto Flutter's default Material colors
    # (dropdown popups, checkboxes, hover/focus tints, ripples) so nothing
    # falls back to the default purple/blue theme.
    try:
        root_container.theme = ft.Theme(
            color_scheme=ft.ColorScheme(
                primary=INK_BLACK,
                on_primary=CARD_WHITE,
                secondary=INK_BLACK,
                on_secondary=CARD_WHITE,
                surface=CARD_WHITE,
                on_surface=INK_BLACK,
                outline=SUBTLE_BORDER,
            )
        )
        root_container.theme_mode = ft.ThemeMode.LIGHT
    except (TypeError, AttributeError):
        pass

    return root_container