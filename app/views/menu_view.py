import flet as ft
from app import db
from app.errors import AppError
from app.services import audit as audit_service
from app.services import auth, courses


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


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

    content_col = ft.Column(spacing=16, scroll=ft.ScrollMode.AUTO)
    mounted = False

    def rebuild_ui():
        try:
            active_session = auth.resolve_session(conn, app_state.get("token") or "")
        except AppError:
            navigate("login")
            return

        user = active_session["user"]
        roles_str = ", ".join(active_session.get("roles") or []) or "User"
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
            navigate("login")

        actor_dot = ft.Container(
            width=10,
            height=10,
            border_radius=5,
            bgcolor="#10b981",
        )
        actor_pill = ft.Container(
            content=ft.Row(
                [
                    actor_dot,
                    ft.Text(
                        f"{user.get('display_name') or user.get('username')} • {roles_str}",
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

        switch_user_btn = ft.OutlinedButton(
            "Switch User",
            on_click=handle_switch_user,
        )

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
                            ft.Column(
                                [
                                    ft.Text(
                                        c.get("title", "Course"),
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color="#ffffff" if is_selected else "#1a1614",
                                    ),
                                    ft.Text(
                                        c.get("description") or "Course module",
                                        size=11,
                                        color="#d4d4d8" if is_selected else "#6b5344",
                                    ),
                                ],
                                spacing=2,
                                tight=True,
                            ),
                            ft.Container(
                                content=ft.Text(
                                    c.get("status", "DRAFT"),
                                    size=10,
                                    weight=ft.FontWeight.BOLD,
                                    color="#065f46" if c.get("status") == "PUBLISHED" else "#92400e",
                                ),
                                bgcolor="#d1fae5" if c.get("status") == "PUBLISHED" else "#fef3c7",
                                padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                                border_radius=12,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    bgcolor="#18181b" if is_selected else "#ffffff",
                    padding=12,
                    border_radius=14,
                    border=ft.Border.all(2, "#1a1614"),
                    on_click=on_select_course,
                )
            )

        c_title = selected_course.get("title", "No Course Selected") if selected_course else "No Course Selected"
        c_status = selected_course.get("status", "DRAFT") if selected_course else "DRAFT"

        course_summary = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(
                                        "SELECTED COURSE",
                                        size=10,
                                        weight=ft.FontWeight.BOLD,
                                        color="#6b5344",
                                    ),
                                    ft.Text(
                                        c_title,
                                        size=16,
                                        weight=ft.FontWeight.BOLD,
                                        color="#1a1614",
                                    ),
                                    ft.Text(
                                        f"{len(q_list)} Questions • {c_status}",
                                        size=12,
                                        color="#52525b",
                                    ),
                                ],
                                spacing=2,
                                tight=True,
                            ),
                            ft.Column(
                                [
                                    ft.Text("High Score", size=11, color="#6b5344"),
                                    ft.Text(
                                        f"{app_state.get('highScore', 0)} pts",
                                        size=18,
                                        weight=ft.FontWeight.BOLD,
                                        color="#1a1614",
                                    ),
                                ],
                                horizontal_alignment=ft.CrossAxisAlignment.END,
                                spacing=2,
                                tight=True,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Column(course_selector_controls, spacing=8, tight=True)
                    if course_selector_controls
                    else ft.Text("No courses visible for this account.", size=12, color="#6b5344"),
                ],
                spacing=12,
                tight=True,
            ),
            bgcolor="#ffffff",
            padding=16,
            border_radius=16,
            border=ft.Border.all(1.5, "#d4d4d8"),
        )

        can_play = "course:play" in perms
        if not can_play:
            hint_text = (
                f"Note: {roles_str} accounts do not have 'course:play'. "
                "Entering the cavern will demonstrate an RBAC gate check."
            )
        elif not selected_course or c_status != "PUBLISHED":
            hint_text = (
                f'"{c_title}" is {c_status} and requires '
                "Administrator approval before playing."
            )
        else:
            hint_text = (
                f"Signed in as {user.get('username')} ({roles_str}) • "
                f'Ready for "{c_title}".'
            )

        action_buttons = [
            ft.Button(
                "Start Cavern Run",
                bgcolor="#18181b",
                color="#ffffff",
                height=44,
                expand=True,
                on_click=lambda e: navigate("game"),
            )
        ]

        extra_nav_buttons = []
        if "user:create" in perms:
            extra_nav_buttons.append(
                ft.OutlinedButton(
                    "Create User",
                    expand=True,
                    on_click=lambda e: navigate("users"),
                )
            )
        if "course:create" in perms or "question:create" in perms:
            extra_nav_buttons.append(
                ft.OutlinedButton(
                    "Teacher Builder",
                    expand=True,
                    on_click=lambda e: navigate("teacher"),
                )
            )
        if "course:approve" in perms or "course:create" in perms:
            extra_nav_buttons.append(
                ft.OutlinedButton(
                    "Quiz Studio",
                    expand=True,
                    on_click=lambda e: navigate("studio"),
                )
            )
        if "audit:read" in perms or "audit:verify" in perms:
            extra_nav_buttons.append(
                ft.OutlinedButton(
                    "Audit Log",
                    expand=True,
                    on_click=lambda e: navigate("audit"),
                )
            )

        extra_nav_row = ft.Row(extra_nav_buttons, spacing=8, wrap=True) if extra_nav_buttons else ft.Container()

        audit_rows = []
        for entry in audit_entries:
            is_allow = entry.get("decision") == "ALLOW"
            actor_label = entry.get("actor_user_id") or entry.get("actor_role") or "System"
            target_label = entry.get("resource_id") or entry.get("resource_type") or ""
            audit_rows.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(
                                f"{actor_label}: {entry.get('action', '')} ({target_label})",
                                size=12,
                                color="#27272a",
                                expand=True,
                            ),
                            ft.Text(
                                entry.get("decision", ""),
                                size=11,
                                weight=ft.FontWeight.BOLD,
                                color="#047857" if is_allow else "#dc2626",
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        spacing=8,
                    ),
                    bgcolor="#ffffff",
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    border_radius=12,
                    border=ft.Border.all(1, "#e4e4e7"),
                )
            )

        content_col.controls = [
            ft.Row([actor_pill, switch_user_btn], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Column(
                [
                    ft.Text(
                        "2D CAVERN QUIZ RUNNER",
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color="#6b5344",
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        "PathRunner LMS",
                        size=32,
                        weight=ft.FontWeight.BOLD,
                        color="#1a1614",
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        "Sprint through subterranean caverns, leap onto stone ledges, and enter the safe answer tunnel—or face deadly traps.",
                        size=13,
                        color="#6b5344",
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=4,
                tight=True,
            ),
            course_summary,
            ft.Text(hint_text, size=12, color="#57534e", text_align=ft.TextAlign.CENTER),
            ft.Row(action_buttons, spacing=10),
            extra_nav_row,
            ft.Divider(height=1, color="#d4d4d8"),
            ft.Row(
                [
                    ft.Text("Recent RBAC Activity", size=12, weight=ft.FontWeight.BOLD, color="#1a1614"),
                    ft.TextButton(
                        "Refresh",
                        on_click=lambda e: rebuild_ui(),
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            ft.Column(audit_rows, spacing=6, tight=True)
            if audit_rows
            else ft.Text("No audit entries visible.", size=12, color="#6b5344"),
        ]
        if mounted and getattr(content_col, "page", None) is not None:
            content_col.update()

    rebuild_ui()
    mounted = True

    card = ft.Container(
        content=content_col,
        width=560,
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