from datetime import datetime
import flet as ft
import store

MIN_TUNNELS = 3
MAX_TUNNELS = 4
LETTERS = ["A", "B", "C", "D"]
SAMPLE_PLACEHOLDERS = ["ECB Mode", "AES-GCM", "CBC Mode", "CTR Mode"]


def build_rbac_view(app_state: dict, navigate):
    app_state.setdefault("users", [])

    quizzes = app_state.setdefault("quizzes", [])
    if not quizzes:
        quizzes.extend(store.get_default_state()["quizzes"])

    actor_dot = ft.Container(width=10, height=10, border_radius=5, bgcolor="#f59e0b")
    actor_badge = ft.Text("Guest • No User", size=12, weight=ft.FontWeight.W_600, color="#1a1614")
    actor_pill = ft.Container(
        content=ft.Row([actor_dot, actor_badge], spacing=8, tight=True),
        bgcolor="#ffffff",
        padding=ft.Padding.symmetric(horizontal=14, vertical=6),
        border_radius=20,
        border=ft.Border.all(2, "#1a1614"),
    )

    role_buttons_row = ft.Row(wrap=True, spacing=8, run_spacing=8)

    course_title_input = ft.TextField(
        label="Course Title",
        hint_text="Encryption Caverns",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    existing_courses_chips = ft.Row(wrap=True, spacing=6, run_spacing=6)

    tunnel_count_select = ft.Dropdown(
        label="Tunnels (Min 3, Max 4)",
        value="3",
        bgcolor="#ffffff",
        color="#1a1614",
        width=200,
        options=[
            ft.dropdown.Option("3", "3 Tunnels (A-C)"),
            ft.dropdown.Option("4", "4 Tunnels (A-D)"),
        ],
    )
    question_prompt_input = ft.TextField(
        label="Question Prompt",
        hint_text="Which cipher mode provides authenticated encryption?",
        bgcolor="#ffffff",
        color="#1a1614",
    )
    tunnel_fields_col = ft.Column(spacing=8, tight=True)
    correct_tunnel_select = ft.Dropdown(
        label="Correct Answer",
        value="0",
        bgcolor="#ffffff",
        color="#1a1614",
        width=180,
    )
    save_question_btn = ft.Button(
        "Save Question to Catalog",
        bgcolor="#18181b",
        color="#ffffff",
        height=42,
    )
    clear_prompt_btn = ft.OutlinedButton("Clear Question", height=42)

    toast_text = ft.Text("", size=12, weight=ft.FontWeight.W_500, color="#ffffff")
    toast_banner = ft.Container(
        content=toast_text,
        bgcolor="#18181b",
        padding=ft.Padding.symmetric(horizontal=16, vertical=10),
        border_radius=20,
        visible=False,
    )

    catalog_list_col = ft.Column(spacing=12, tight=True)

    def show_toast(msg: str, kind: str = "info"):
        toast_text.value = msg
        toast_banner.visible = bool(msg)
        if kind == "err":
            toast_banner.bgcolor = "#dc2626"
        elif kind == "ok":
            toast_banner.bgcolor = "#047857"
        else:
            toast_banner.bgcolor = "#18181b"

    def clamp_tunnel_count(val) -> int:
        try:
            n = int(val)
        except (TypeError, ValueError):
            return MIN_TUNNELS
        return min(MAX_TUNNELS, max(MIN_TUNNELS, n))

    def can_write_quiz() -> bool:
        return store.has_perm(app_state, "quiz:create") or store.has_perm(app_state, "quiz:write")

    def can_approve_quiz() -> bool:
        return store.has_perm(app_state, "quiz:approve")

    def refresh_top_and_roles():
        user_list = app_state.get("users") or []
        actor = store.get_current_user(app_state)
        if actor:
            actor_dot.bgcolor = actor.get("dinoColor", "#f59e0b")
            actor_badge.value = f"{actor.get('name')} • {actor.get('role')}"
        else:
            actor_dot.bgcolor = "#a1a1aa"
            actor_badge.value = "Guest • No User"

        role_buttons_row.controls.clear()
        if not user_list:
            role_buttons_row.controls.append(
                ft.Text("No users created yet. Create an account on the login screen.", size=12, color="#71717a")
            )
            return

        for u in user_list:
            is_selected = app_state.get("currentUserId") == u.get("id")

            def on_switch_role(e, target_user=u):
                app_state["currentUserId"] = target_user["id"]
                store.record_audit(
                    app_state,
                    "ROLE_SWITCH",
                    f"{target_user.get('name')} ({target_user.get('role')})",
                    "ALLOW",
                    "Switched active role",
                )
                store.save_state(app_state)
                refresh_all()
                show_toast(f"Switched role to {target_user.get('name')} ({target_user.get('role')})", "info")
                if root_container.page:
                    root_container.update()

            role_buttons_row.controls.append(
                ft.Button(
                    f"{u.get('name')} ({u.get('role')})",
                    bgcolor="#18181b" if is_selected else "#ffffff",
                    color="#ffffff" if is_selected else "#1a1614",
                    on_click=on_switch_role,
                )
            )

    def rebuild_tunnel_inputs(e=None, update_ui: bool = True):
        count = clamp_tunnel_count(tunnel_count_select.value)
        tunnel_count_select.value = str(count)

        prev_values = [
            tf.value or ""
            for tf in tunnel_fields_col.controls
            if isinstance(tf, ft.TextField)
        ]
        prev_correct = int(correct_tunnel_select.value or 0)

        tunnel_fields_col.controls.clear()
        correct_tunnel_select.options = []

        for i in range(count):
            letter = LETTERS[i]
            tunnel_fields_col.controls.append(
                ft.TextField(
                    label=f"Tunnel {letter}",
                    hint_text=SAMPLE_PLACEHOLDERS[i] if i < len(SAMPLE_PLACEHOLDERS) else f"Option {letter}",
                    value=prev_values[i] if i < len(prev_values) else "",
                    bgcolor="#ffffff",
                    color="#1a1614",
                )
            )
            correct_tunnel_select.options.append(ft.dropdown.Option(str(i), f"Tunnel {letter}"))

        correct_tunnel_select.value = str(min(prev_correct, count - 1))
        if update_ui and root_container.page:
            tunnel_fields_col.update()
            correct_tunnel_select.update()

    def refresh_catalog():
        course_list = app_state.get("quizzes") or []
        actor = store.get_current_user(app_state) or {"name": "Guest"}
        admin_allowed = can_approve_quiz()

        existing_courses_chips.controls.clear()
        for q in course_list:
            title_val = q.get("title", "")

            def on_pick_title(e, t=title_val):
                course_title_input.value = t
                course_title_input.update()

            existing_courses_chips.controls.append(
                ft.OutlinedButton(title_val, on_click=on_pick_title)
            )

        catalog_list_col.controls.clear()
        for quiz in course_list:
            q_id = quiz.get("id")
            is_published = quiz.get("status") == "PUBLISHED"
            is_draft = not is_published
            is_active = app_state.get("activeQuizId") == q_id
            q_questions = quiz.setdefault("questions", [])
            q_count = len(q_questions)

            action_controls = []

            def on_add_q_to_course(e, title_str=quiz.get("title", "")):
                course_title_input.value = title_str
                show_toast(f'Adding next question to "{title_str}"', "info")
                if root_container.page:
                    root_container.update()

            action_controls.append(ft.OutlinedButton("+ Add Q", on_click=on_add_q_to_course))

            if is_draft and admin_allowed:
                def on_approve(e, target_quiz=quiz):
                    target_quiz["status"] = "PUBLISHED"
                    store.record_audit(
                        app_state,
                        "QUIZ_APPROVE",
                        target_quiz.get("title", "Course"),
                        "ALLOW",
                        f"Approved by {actor.get('name')}",
                    )
                    store.save_state(app_state)
                    refresh_catalog()
                    show_toast(f'Approved "{target_quiz.get("title")}"!', "ok")
                    if root_container.page:
                        root_container.update()

                action_controls.append(
                    ft.Button(
                        "Approve",
                        bgcolor="#059669",
                        color="#ffffff",
                        on_click=on_approve,
                    )
                )

            if is_draft:
                def on_delete_draft(e, target_id=q_id, target_title=quiz.get("title", "Draft")):
                    idx = next((i for i, item in enumerate(course_list) if item.get("id") == target_id), -1)
                    if idx == -1:
                        return
                    course_list.pop(idx)
                    if app_state.get("activeQuizId") == target_id and course_list:
                        app_state["activeQuizId"] = course_list[0]["id"]
                    store.record_audit(
                        app_state,
                        "DRAFT_DELETE",
                        target_title,
                        "ALLOW",
                        "Deleted unapproved draft",
                    )
                    store.save_state(app_state)
                    refresh_catalog()
                    show_toast(f'Deleted unapproved draft "{target_title}"', "info")
                    if root_container.page:
                        root_container.update()

                action_controls.append(
                    ft.OutlinedButton(
                        "Delete Draft",
                        style=ft.ButtonStyle(color="#dc2626"),
                        on_click=on_delete_draft,
                    )
                )

            def on_select_course(e, target_id=q_id, target_title=quiz.get("title", "Course")):
                app_state["activeQuizId"] = target_id
                app_state["activeFolderId"] = target_id
                store.save_state(app_state)
                refresh_catalog()
                show_toast(f'Selected "{target_title}"', "info")
                if root_container.page:
                    root_container.update()

            action_controls.append(
                ft.Button(
                    "Selected" if is_active else "Select",
                    bgcolor="#18181b" if is_active else "#ffffff",
                    color="#ffffff" if is_active else "#1a1614",
                    on_click=on_select_course,
                )
            )

            question_rows = []
            for q_idx, q in enumerate(q_questions):
                q_tunnels = q.get("tunnels") or q.get("options") or []
                c_idx = q.get("correct", q.get("correctIndex", 0))
                letter = LETTERS[c_idx] if 0 <= c_idx < len(LETTERS) else "A"

                row_items = [
                    ft.Text(
                        f"Q{q_idx + 1}: {q.get('prompt', '')} ({len(q_tunnels)} tunnels • Ans: {letter})",
                        size=12,
                        color="#52525b",
                        expand=True,
                    )
                ]

                if is_draft and q_count > 1:
                    def on_remove_question(e, idx_to_del=q_idx, target_quiz=quiz):
                        target_quiz["questions"].pop(idx_to_del)
                        store.save_state(app_state)
                        refresh_catalog()
                        show_toast(f'Removed Q{idx_to_del + 1} from "{target_quiz.get("title")}"', "info")
                        if root_container.page:
                            root_container.update()

                    row_items.append(
                        ft.TextButton(
                            "Remove",
                            style=ft.ButtonStyle(color="#dc2626"),
                            on_click=on_remove_question,
                        )
                    )

                question_rows.append(
                    ft.Container(
                        content=ft.Row(row_items, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        bgcolor="#f4f4f5",
                        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                        border_radius=8,
                    )
                )

            card_body = [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(quiz.get("title", "Course"), size=14, weight=ft.FontWeight.BOLD, color="#18181b"),
                                        ft.Container(
                                            content=ft.Text(
                                                quiz.get("status", "DRAFT"),
                                                size=10,
                                                weight=ft.FontWeight.BOLD,
                                                color="#065f46" if is_published else "#92400e",
                                            ),
                                            bgcolor="#d1fae5" if is_published else "#fef3c7",
                                            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                            border_radius=12,
                                        ),
                                        ft.Container(
                                            content=ft.Text("ACTIVE", size=10, weight=ft.FontWeight.BOLD, color="#ffffff"),
                                            bgcolor="#18181b",
                                            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                            border_radius=12,
                                            visible=is_active,
                                        ),
                                    ],
                                    spacing=6,
                                    wrap=True,
                                ),
                                ft.Text(
                                    f"{q_count} {'Chamber' if q_count == 1 else 'Chambers'} • Author: {quiz.get('author', 'system')}",
                                    size=12,
                                    color="#71717a",
                                ),
                            ],
                            spacing=4,
                            tight=True,
                        ),
                        ft.Row(action_controls, spacing=6, wrap=True),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                )
            ]
            if question_rows:
                card_body.append(ft.Divider(height=1, color="#e4e4e7"))
                card_body.append(ft.Column(question_rows, spacing=6, tight=True))

            catalog_list_col.controls.append(
                ft.Container(
                    content=ft.Column(card_body, spacing=10, tight=True),
                    bgcolor="#fafafa" if is_active else "#ffffff",
                    padding=16,
                    border_radius=16,
                    border=ft.Border.all(2 if is_active else 1, "#18181b" if is_active else "#e4e4e7"),
                )
            )

    def handle_save_question(e):
        actor = store.get_current_user(app_state) or {"role": "Guest", "name": "Guest"}

        if not can_write_quiz():
            store.record_audit(
                app_state,
                "QUIZ_WRITE",
                "Create Quiz",
                "DENY",
                f"{actor.get('role')} lacks quiz:write",
            )
            show_toast(f"{actor.get('role')} lacks quiz:write permission! Switch to Teacher.", "err")
            root_container.update()
            return

        title = (course_title_input.value or "").strip()
        prompt = (question_prompt_input.value or "").strip()
        count = clamp_tunnel_count(tunnel_count_select.value)
        tunnels = [
            (tf.value or "").strip()
            for tf in tunnel_fields_col.controls[:count]
            if isinstance(tf, ft.TextField)
        ]
        correct = min(count - 1, max(0, int(correct_tunnel_select.value or 0)))

        if not title or not prompt or len(tunnels) < MIN_TUNNELS or len(tunnels) > MAX_TUNNELS or any(not t for t in tunnels):
            show_toast("Fill in the Course Title, Question Prompt, and all 3-4 tunnels.", "err")
            root_container.update()
            return

        new_question = {"prompt": prompt, "tunnels": tunnels, "correct": correct}
        existing_course = next(
            (q for q in quizzes if (q.get("title") or "").strip().lower() == title.lower()),
            None,
        )

        if existing_course:
            existing_course.setdefault("questions", []).append(new_question)
            app_state["activeQuizId"] = existing_course["id"]
            app_state["activeFolderId"] = existing_course["id"]
            store.record_audit(
                app_state,
                "QUESTION_APPEND",
                existing_course["title"],
                "ALLOW",
                f"Added Q{len(existing_course['questions'])} ({count} tunnels)",
            )
            show_toast(f'Added Q{len(existing_course["questions"])} into "{existing_course["title"]}"!', "ok")
        else:
            created = {
                "id": f"quiz_{int(datetime.now().timestamp() * 1000)}",
                "title": title,
                "status": "DRAFT",
                "author": actor.get("name", "Teacher"),
                "questions": [new_question],
            }
            quizzes.append(created)
            app_state["activeQuizId"] = created["id"]
            app_state["activeFolderId"] = created["id"]
            store.record_audit(
                app_state,
                "DRAFT_CREATE",
                title,
                "ALLOW",
                f"Created draft with 1st question ({count} tunnels)",
            )
            show_toast(f'Created draft "{title}" — keep the same Course Title to add more questions!', "ok")

        store.save_state(app_state)

        question_prompt_input.value = ""
        for tf in tunnel_fields_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""

        refresh_catalog()
        root_container.update()

    def handle_clear_prompt(e):
        question_prompt_input.value = ""
        for tf in tunnel_fields_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""
        root_container.update()

    def refresh_all():
        refresh_top_and_roles()
        rebuild_tunnel_inputs(update_ui=False)
        refresh_catalog()

    tunnel_count_select.on_change = rebuild_tunnel_inputs
    save_question_btn.on_click = handle_save_question
    clear_prompt_btn.on_click = handle_clear_prompt

    refresh_all()

    page_col = ft.Column(
        [
            ft.Row(
                [
                    ft.Row(
                        [
                            ft.OutlinedButton("<- Menu", on_click=lambda e: navigate("menu")),
                            ft.Button(
                                "Start Run",
                                bgcolor="#18181b",
                                color="#ffffff",
                                on_click=lambda e: navigate("game"),
                            ),
                        ],
                        spacing=8,
                    ),
                    actor_pill,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Active Role", size=12, weight=ft.FontWeight.W_500, color="#71717a"),
                        role_buttons_row,
                    ],
                    spacing=8,
                    tight=True,
                ),
                bgcolor="#ffffff",
                padding=18,
                border_radius=20,
                border=ft.Border.all(1, "#e4e4e7"),
            ),
            ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text("Create Quiz", size=18, weight=ft.FontWeight.BOLD, color="#18181b"),
                                        ft.Text(
                                            "Use the same Course Title to add unlimited questions into one catalog.",
                                            size=12,
                                            color="#71717a",
                                        ),
                                    ],
                                    spacing=2,
                                    tight=True,
                                ),
                                ft.Text("Teacher (quiz:write)", size=12, color="#a1a1aa"),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Row([course_title_input, tunnel_count_select], spacing=10),
                        existing_courses_chips,
                        question_prompt_input,
                        ft.Row(
                            [
                                ft.Column([tunnel_fields_col], expand=True),
                                correct_tunnel_select,
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.END,
                        ),
                        ft.Row([save_question_btn, clear_prompt_btn], spacing=10),
                    ],
                    spacing=12,
                    tight=True,
                ),
                bgcolor="#ffffff",
                padding=18,
                border_radius=20,
                border=ft.Border.all(1, "#e4e4e7"),
            ),
            ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text("Course Catalog", size=18, weight=ft.FontWeight.BOLD, color="#18181b"),
                                ft.Text("Admin (quiz:approve)", size=12, color="#a1a1aa"),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        catalog_list_col,
                    ],
                    spacing=12,
                    tight=True,
                ),
                bgcolor="#ffffff",
                padding=18,
                border_radius=20,
                border=ft.Border.all(1, "#e4e4e7"),
            ),
            toast_banner,
        ],
        spacing=14,
        scroll=ft.ScrollMode.AUTO,
    )

    root_container = ft.Container(
        content=ft.Container(content=page_col, width=780),
        bgcolor="#f4f4f6",
        expand=True,
        padding=20,
        alignment=ft.Alignment.TOP_CENTER,
    )
    return root_container