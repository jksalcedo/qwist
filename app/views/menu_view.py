import flet as ft
from app import db
from app.errors import AppError
from app.services import audit as audit_service
from app.services import auth, courses
from app.utils.layout import safe_area

# Palette (shared with the login view)
BG_BEIGE = "#efe7da"
CARD_WHITE = "#ffffff"
FIELD_BEIGE = "#faf6ef"
INK_BLACK = "#111111"
MUTED_BLACK = "#4a4640"
SUBTLE_BORDER = "#c9bfa9"
HOVER_INK = "#2e2b27"
SELECTED_MUTED = "#d9d2c3"

# Status colors (always paired with an icon or label, never color alone)
OK_FG = "#1f5a37"
OK_BG = "#dcebdd"
WARN_FG = "#7a5200"
WARN_BG = "#f6e7c1"
DENY_FG = "#a62b1f"
DENY_BG = "#fbece8"
MOSS = "#2f5d46"
MOSS_HOVER = "#3b7156"
ONLINE_DOT = "#2e8b57"


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


def _filled_style(bg: str, hover: str) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        bgcolor={ft.ControlState.DEFAULT: bg, ft.ControlState.HOVERED: hover},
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


def _status_pill(status: str) -> ft.Container:
    published = status == "PUBLISHED"
    return ft.Container(
        content=ft.Text(
            str(status).title(),
            size=11,
            weight=ft.FontWeight.BOLD,
            color=OK_FG if published else WARN_FG,
        ),
        bgcolor=OK_BG if published else WARN_BG,
        padding=ft.Padding.symmetric(horizontal=10, vertical=3),
        border_radius=999,
    )


def _section_title(text: str) -> ft.Text:
    return ft.Text(text, size=14, weight=ft.FontWeight.BOLD, color=INK_BLACK)


def build_menu_view(app_state: dict, navigate):
    conn = _get_conn(app_state)
    token = app_state.get("token") or ""
    if not token:
        navigate("login")
        return ft.Container()

    try:
        session = auth.resolve_session(conn, token)
    except AppError:
        app_state.pop("token", None)
        navigate("login")
        return ft.Container()

    app_state["session"] = session
    app_state["current_user"] = session["user"]
    app_state["currentUserId"] = session["user_id"]

    content_col = ft.Column(
        spacing=20,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        tight=True,
    )
    mounted = False

    def rebuild_ui():
        try:
            active_session = auth.resolve_session(conn, app_state.get("token") or "")
        except AppError:
            navigate("login")
            return

        user = active_session["user"]
        roles_list = active_session.get("roles") or []
        roles_str = ", ".join(roles_list) or "User"
        roles_lower = {str(r).strip().lower() for r in roles_list}
        is_teacher = "teacher" in roles_lower
        is_admin = "admin" in roles_lower
        perms = set(active_session.get("permissions") or [])

        try:
            course_list = courses.list_courses(conn, app_state["token"])
        except AppError:
            course_list = []

        selected_id = app_state.get("activeQuizId") or app_state.get("activeFolderId")
        selected_course = next(
            (c for c in course_list if c.get("id") == selected_id),
            course_list[0] if course_list else None,
        )
        if selected_course:
            app_state["activeQuizId"] = selected_course["id"]
            app_state["activeFolderId"] = selected_course["id"]
            app_state["active_course"] = selected_course

        try:
            q_list = (
                courses.list_questions(conn, app_state["token"], selected_course["id"])
                if selected_course
                else []
            )
        except AppError:
            q_list = []

        try:
            audit_entries = audit_service.list_events(conn, app_state["token"], limit=6)
        except AppError:
            audit_entries = []

        def handle_switch_user(e):
            try:
                auth.logout(conn, app_state.get("token") or "")
            except AppError:
                pass
            app_state.pop("token", None)
            app_state.pop("session", None)
            app_state.pop("current_user", None)
            app_state.pop("currentUserId", None)
            navigate("login")

        # ---------------------------------------------- responsive header
        display_name = user.get("display_name") or user.get("username") or "User"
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
                        ft.Text(roles_str, size=11, color=MUTED_BLACK),
                    ],
                    spacing=0,
                    tight=True,
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            tight=True,
        )
        switch_user_btn = ft.OutlinedButton(
            "Switch user",
            icon=ft.Icons.SWAP_HORIZ,
            on_click=handle_switch_user,
            style=_outline_style(),
        )

        title_block = ft.Column(
            [
                ft.Text(
                    "QWIST LMS",
                    size=30,
                    weight=ft.FontWeight.BOLD,
                    color=INK_BLACK,
                ),
                ft.Text(
                    "Steer underground to the right apple for each question.",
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
                ft.Container(
                    content=title_block,
                    col={"xs": 12, "md": 7},
                ),
                ft.Container(
                    content=ft.Row(
                        [user_block, switch_user_btn],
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

        # ------------------------------------------------------- courses
        c_title = (
            selected_course.get("title", "No course selected")
            if selected_course
            else "No course selected"
        )
        c_status = selected_course.get("status", "DRAFT") if selected_course else "DRAFT"

        course_selector_controls = []
        for c in course_list:
            c_id = c.get("id")
            is_selected = selected_course is not None and c_id == selected_course.get("id")

            def on_select_course(e, target_id=c_id):
                app_state["activeQuizId"] = target_id
                app_state["activeFolderId"] = target_id
                rebuild_ui()

            course_selector_controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(
                                ft.Icons.CHECK_CIRCLE
                                if is_selected
                                else ft.Icons.RADIO_BUTTON_UNCHECKED,
                                size=18,
                                color=CARD_WHITE if is_selected else SUBTLE_BORDER,
                            ),
                            ft.Column(
                                [
                                    ft.Text(
                                        c.get("title", "Course"),
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color=CARD_WHITE if is_selected else INK_BLACK,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        c.get("description") or "Course module",
                                        size=11,
                                        color=SELECTED_MUTED if is_selected else MUTED_BLACK,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                                spacing=2,
                                tight=True,
                                expand=True,
                            ),
                            _status_pill(c.get("status", "DRAFT")),
                        ],
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=INK_BLACK if is_selected else FIELD_BEIGE,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                    border_radius=14,
                    border=ft.Border.all(
                        1.5, INK_BLACK if is_selected else SUBTLE_BORDER
                    ),
                    ink=True,
                    on_click=on_select_course,
                )
            )

        course_summary = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text("Selected course", size=12, color=MUTED_BLACK),
                                    ft.Text(
                                        c_title,
                                        size=18,
                                        weight=ft.FontWeight.BOLD,
                                        color=INK_BLACK,
                                    ),
                                    ft.Row(
                                        [
                                            ft.Text(
                                                f"{len(q_list)} "
                                                f"{'question' if len(q_list) == 1 else 'questions'}",
                                                size=12,
                                                color=MUTED_BLACK,
                                            ),
                                            _status_pill(c_status),
                                        ],
                                        spacing=8,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    ),
                                ],
                                spacing=3,
                                tight=True,
                                expand=True,
                            ),
                            ft.Container(
                                content=ft.Column(
                                    [
                                        ft.Text("High score", size=11, color=MUTED_BLACK),
                                        ft.Text(
                                            f"{app_state.get('highScore', 0)} pts",
                                            size=20,
                                            weight=ft.FontWeight.BOLD,
                                            color=INK_BLACK,
                                        ),
                                    ],
                                    horizontal_alignment=ft.CrossAxisAlignment.END,
                                    spacing=0,
                                    tight=True,
                                ),
                                padding=ft.Padding.only(left=12),
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.Divider(height=1, color=SUBTLE_BORDER),
                    ft.Column(course_selector_controls, spacing=8, tight=True)
                    if course_selector_controls
                    else ft.Text(
                        "No courses are visible to this account.",
                        size=12,
                        color=MUTED_BLACK,
                    ),
                ],
                spacing=12,
                tight=True,
            ),
            bgcolor=CARD_WHITE,
            padding=18,
            border_radius=18,
            border=ft.Border.all(1.5, SUBTLE_BORDER),
        )

        # ---------------------------------------------------- hint note
        can_play = "course:play" in perms
        if not can_play:
            hint_icon, hint_fg, hint_bg = ft.Icons.WARNING_AMBER_ROUNDED, WARN_FG, WARN_BG
            hint_text = (
                f"Note: {roles_str} accounts do not have 'course:play'. "
                "Entering the cavern will demonstrate an RBAC gate check."
            )
        elif not selected_course or c_status != "PUBLISHED":
            hint_icon, hint_fg, hint_bg = ft.Icons.WARNING_AMBER_ROUNDED, WARN_FG, WARN_BG
            hint_text = (
                f'"{c_title}" is {str(c_status).lower()} and requires '
                "Administrator approval before playing."
            )
        else:
            hint_icon, hint_fg, hint_bg = ft.Icons.CHECK_CIRCLE_OUTLINE, OK_FG, OK_BG
            hint_text = (
                f"Signed in as {user.get('username')} ({roles_str}). "
                f'Ready for "{c_title}".'
            )

        hint_box = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(hint_icon, color=hint_fg, size=18),
                    ft.Text(hint_text, size=12, color=hint_fg, expand=True),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            bgcolor=hint_bg,
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            border_radius=12,
        )

        # ------------------------------------------------------ actions
        primary_actions = [
            ft.Button(
                "Start cavern run",
                icon=ft.Icons.PLAY_ARROW_ROUNDED,
                height=48,
                expand=True,
                style=_filled_style(INK_BLACK, HOVER_INK),
                on_click=lambda e: navigate("game"),
            )
        ]

        secondary_actions = [
            ft.OutlinedButton(
                "Change password",
                icon=ft.Icons.LOCK_OUTLINE,
                style=_outline_style(),
                on_click=lambda e: navigate("change_password"),
            )
        ]
        if "user:create" in perms or "user:read" in perms or is_admin:
            secondary_actions.append(
                ft.OutlinedButton(
                    "Manage users",
                    icon=ft.Icons.GROUP_OUTLINED,
                    style=_outline_style(),
                    on_click=lambda e: navigate("users"),
                )
            )
        if "course:approve" in perms or "course:create" in perms or is_teacher or is_admin:
            secondary_actions.append(
                ft.OutlinedButton(
                    "Quiz studio",
                    icon=ft.Icons.EDIT_NOTE,
                    style=_outline_style(),
                    on_click=lambda e: navigate("studio"),
                )
            )
        if "audit:read" in perms or "audit:verify" in perms:
            secondary_actions.append(
                ft.OutlinedButton(
                    "Audit log",
                    icon=ft.Icons.FACT_CHECK_OUTLINED,
                    style=_outline_style(),
                    on_click=lambda e: navigate("audit"),
                )
            )

        secondary_row = (
            ft.Row(secondary_actions, spacing=8, run_spacing=8, wrap=True)
            if secondary_actions
            else ft.Container(visible=False)
        )

        actions_block = ft.Column(
            [
                hint_box,
                ft.Row(primary_actions, spacing=10),
                secondary_row,
            ],
            spacing=12,
            tight=True,
        )

        # ----------------------------------------------------- activity
        audit_rows = []
        for entry in audit_entries:
            is_allow = entry.get("decision") == "ALLOW"
            actor_label = entry.get("actor_user_id") or entry.get("actor_role") or "System"
            target_label = entry.get("resource_id") or entry.get("resource_type") or ""
            action_label = entry.get("action", "")
            detail = f"{action_label} ({target_label})" if target_label else action_label
            audit_rows.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(
                                ft.Icons.CHECK_CIRCLE_OUTLINE
                                if is_allow
                                else ft.Icons.BLOCK,
                                size=16,
                                color=OK_FG if is_allow else DENY_FG,
                            ),
                            ft.Column(
                                [
                                    ft.Text(
                                        str(actor_label),
                                        size=12,
                                        weight=ft.FontWeight.BOLD,
                                        color=INK_BLACK,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(
                                        detail,
                                        size=11,
                                        color=MUTED_BLACK,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                                spacing=1,
                                tight=True,
                                expand=True,
                            ),
                            ft.Container(
                                content=ft.Text(
                                    "Allowed" if is_allow else "Denied",
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color=OK_FG if is_allow else DENY_FG,
                                ),
                                bgcolor=OK_BG if is_allow else DENY_BG,
                                padding=ft.Padding.symmetric(horizontal=10, vertical=3),
                                border_radius=999,
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    bgcolor=FIELD_BEIGE,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                    border_radius=12,
                    border=ft.Border.all(1, SUBTLE_BORDER),
                )
            )

        activity_panel = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            _section_title("Recent RBAC activity"),
                            ft.TextButton(
                                "Refresh",
                                icon=ft.Icons.REFRESH,
                                style=ft.ButtonStyle(color=INK_BLACK),
                                on_click=lambda e: rebuild_ui(),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Column(audit_rows, spacing=8, tight=True)
                    if audit_rows
                    else ft.Text(
                        "No recent activity to show for this account.",
                        size=12,
                        color=MUTED_BLACK,
                    ),
                ],
                spacing=10,
                tight=True,
            ),
            bgcolor=CARD_WHITE,
            padding=18,
            border_radius=18,
            border=ft.Border.all(1.5, SUBTLE_BORDER),
        )

        # Two-column layout on tablet/desktop (md+), single-column stack on mobile (xs/sm)
        main_workspace = ft.ResponsiveRow(
            [
                ft.Container(
                    content=ft.Column(
                        [course_summary, actions_block],
                        spacing=16,
                        tight=True,
                    ),
                    col={"xs": 12, "md": 7},
                ),
                ft.Container(
                    content=activity_panel,
                    col={"xs": 12, "md": 5},
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.START,
            run_spacing=18,
        )

        content_col.controls = [
            header_section,
            ft.Divider(height=1, color=SUBTLE_BORDER),
            main_workspace,
        ]
        if mounted and getattr(content_col, "page", None) is not None:
            content_col.update()

    rebuild_ui()
    mounted = True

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

    # Keep the beige background full-bleed, but inset the card away from the
    # system status bar / notch so it no longer renders underneath them.
    return ft.Container(
        content=safe_area(shell),
        bgcolor=BG_BEIGE,
        expand=True,
        padding=16,
    )