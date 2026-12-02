import flet as ft
import store

STUDIO_ALLOWED_ROLES = {"Teacher", "Admin"}


def build_menu_view(app_state: dict, navigate):
    user = store.get_current_user(app_state)
    if not user:
        navigate("login")
        return ft.Container()

    content_col = ft.Column(spacing=16, scroll=ft.ScrollMode.AUTO)
    mounted = False

    def rebuild_ui():
        current = store.get_current_user(app_state)
        if not current:
            navigate("login")
            return

        quiz = store.get_active_quiz(app_state)
        can_open_studio = current.get("role") in STUDIO_ALLOWED_ROLES
        quizzes = app_state.get("quizzes") or []
        audit_entries = (app_state.get("auditLog") or [])[:6]

        actor_dot = ft.Container(
            width=10,
            height=10,
            border_radius=5,
            bgcolor=current.get("dinoColor", "#10b981"),
        )
        actor_pill = ft.Container(
            content=ft.Row(
                [
                    actor_dot,
                    ft.Text(
                        f"{current.get('name')} • {current.get('role')}",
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
            on_click=lambda e: navigate("login"),
        )

        # Course switcher buttons
        quiz_selector_controls = []
        for q in quizzes:
            is_selected = q.get("id") == quiz.get("id")
            q_id = q.get("id")

            def on_select_quiz(e, target_id=q_id):
                app_state["activeQuizId"] = target_id
                app_state["activeFolderId"] = target_id
                store.save_state(app_state)
                rebuild_ui()

            quiz_selector_controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(
                                        q.get("title", "Course"),
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color="#ffffff" if is_selected else "#1a1614",
                                    ),
                                    ft.Text(
                                        f"{len(q.get('questions') or [])} Questions",
                                        size=11,
                                        color="#d4d4d8" if is_selected else "#6b5344",
                                    ),
                                ],
                                spacing=2,
                                tight=True,
                            ),
                            ft.Container(
                                content=ft.Text(
                                    q.get("status", "DRAFT"),
                                    size=10,
                                    weight=ft.FontWeight.BOLD,
                                    color="#065f46" if q.get("status") == "PUBLISHED" else "#92400e",
                                ),
                                bgcolor="#d1fae5" if q.get("status") == "PUBLISHED" else "#fef3c7",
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
                    on_click=on_select_quiz,
                )
            )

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
                                        quiz.get("title", "RBAC Tunnels"),
                                        size=16,
                                        weight=ft.FontWeight.BOLD,
                                        color="#1a1614",
                                    ),
                                    ft.Text(
                                        f"{len(quiz.get('questions') or [])} Questions • {quiz.get('status', 'PUBLISHED')}",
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
                    ft.Column(quiz_selector_controls, spacing=8, tight=True)
                    if quiz_selector_controls
                    else ft.Container(),
                ],
                spacing=12,
                tight=True,
            ),
            bgcolor="#ffffff",
            padding=16,
            border_radius=16,
            border=ft.Border.all(1.5, "#d4d4d8"),
        )

        # Role gate hint
        can_play = store.has_perm(app_state, "quiz:play")
        if not can_play:
            hint_text = (
                f"Note: {current.get('role')} accounts do not have 'quiz:play'. "
                "Entering the cavern will demonstrate an RBAC gate bounce."
            )
        elif quiz.get("status") != "PUBLISHED":
            hint_text = (
                f"\"{quiz.get('title')}\" is {quiz.get('status')} and requires "
                "Administrator approval before playing."
            )
        else:
            hint_text = (
                f"Signed in as {current.get('name')} ({current.get('role')}) • "
                f"Ready for \"{quiz.get('title')}\"."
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
        if can_open_studio:
            action_buttons.append(
                ft.OutlinedButton(
                    "Quiz Studio",
                    height=44,
                    expand=True,
                    on_click=lambda e: navigate("studio"),
                )
            )

        extra_nav_row = ft.Row(
            [
                ft.OutlinedButton(
                    "Teacher Builder",
                    expand=True,
                    on_click=lambda e: navigate("teacher"),
                ),
                ft.OutlinedButton(
                    "RBAC Catalog",
                    expand=True,
                    on_click=lambda e: navigate("rbac"),
                ),
                ft.OutlinedButton(
                    "Audit Log",
                    expand=True,
                    on_click=lambda e: navigate("audit"),
                ),
            ],
            spacing=8,
        )

        # Audit feed rows
        audit_rows = []
        for entry in audit_entries:
            is_allow = entry.get("decision") == "ALLOW"
            audit_rows.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(
                                f"{entry.get('actor', 'Unknown')}: {entry.get('action', '')} ({entry.get('target', '')})",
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

        def handle_reset(e):
            fresh = store.reset_state()
            app_state.clear()
            app_state.update(fresh)
            navigate("login")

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
                        "Reset Demo Data",
                        style=ft.ButtonStyle(color="#dc2626"),
                        on_click=handle_reset,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            ft.Column(audit_rows, spacing=6, tight=True)
            if audit_rows
            else ft.Text("No audit entries yet.", size=12, color="#6b5344"),
        ]
        if mounted:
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