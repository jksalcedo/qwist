import flet as ft
from app import db
from app.errors import AppError
from app.services import auth, courses, questions
from app.utils.layout import safe_area

MIN_TUNNELS = 2
MAX_TUNNELS = 4
LETTERS = ["A", "B", "C", "D"]
SAMPLE_PLACEHOLDERS = ["ECB Mode", "AES-GCM", "CBC Mode", "CTR Mode"]


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


def build_rbac_view(app_state: dict, navigate):
    conn = _get_conn(app_state)
    token = app_state.get("token") or ""
    if not token:
        navigate("login")
        return ft.Container()

    try:
        session = auth.resolve_session(conn, token)
    except AppError:
        navigate("login")
        return ft.Container()

    actor = session["user"]
    roles_label = ", ".join(session.get("roles") or []) or "User"
    perms = set(session.get("permissions") or [])
    can_create_course = "course:create" in perms
    can_create_question = "question:create" in perms
    can_delete_question = "question:delete" in perms
    can_approve_course = "course:approve" in perms

    def safe_update(ctrl: ft.Control):
        if getattr(ctrl, "page", None) is not None:
            ctrl.update()

    def fetch_courses() -> list[dict]:
        try:
            return courses.list_courses(conn, token)
        except AppError:
            return []

    def fetch_questions(course_id: str) -> list[dict]:
        try:
            return courses.list_questions(conn, token, course_id)
        except AppError:
            return []

    actor_dot = ft.Container(width=10, height=10, border_radius=5, bgcolor="#f59e0b")
    actor_badge = ft.Text(
        f"{actor.get('display_name') or actor.get('username')} • {roles_label}",
        size=12,
        weight=ft.FontWeight.W_600,
        color="#1a1614",
    )
    actor_pill = ft.Container(
        content=ft.Row([actor_dot, actor_badge], spacing=8, tight=True),
        bgcolor="#ffffff",
        padding=ft.Padding.symmetric(horizontal=14, vertical=6),
        border_radius=20,
        border=ft.Border.all(2, "#1a1614"),
    )

    course_title_input = ft.TextField(
        label="Course Title",
        hint_text="Encryption Caverns",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    existing_courses_chips = ft.Row(wrap=True, spacing=6, run_spacing=6)

    tunnel_count_select = ft.Dropdown(
        label="Tunnels (Min 2, Max 4)",
        value="3",
        bgcolor="#ffffff",
        color="#1a1614",
        text_style=ft.TextStyle(color="#1a1614"),
        width=200,
        options=[
            ft.dropdown.Option(
                "2", "2 Tunnels (A-B)", style=ft.ButtonStyle(color="#1a1614")
            ),
            ft.dropdown.Option(
                "3", "3 Tunnels (A-C)", style=ft.ButtonStyle(color="#1a1614")
            ),
            ft.dropdown.Option(
                "4", "4 Tunnels (A-D)", style=ft.ButtonStyle(color="#1a1614")
            ),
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
        text_style=ft.TextStyle(color="#1a1614"),
        width=180,
    )
    save_question_btn = ft.Button(
        "Save Question to Catalog",
        bgcolor="#18181b",
        color="#ffffff",
        height=42,
        disabled=not (can_create_course or can_create_question),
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
            return 3
        return min(MAX_TUNNELS, max(MIN_TUNNELS, n))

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
            correct_tunnel_select.options.append(
                ft.dropdown.Option(
                    str(i),
                    f"Tunnel {letter}",
                    style=ft.ButtonStyle(color="#1a1614"),
                )
            )

        correct_tunnel_select.value = str(min(prev_correct, count - 1))
        if update_ui:
            safe_update(tunnel_fields_col)
            safe_update(correct_tunnel_select)

    def refresh_catalog():
        course_list = fetch_courses()
        active_id = app_state.get("activeQuizId") or app_state.get("activeFolderId")

        existing_courses_chips.controls.clear()
        for c in course_list:
            title_val = c.get("title", "")

            def on_pick_title(e, t=title_val):
                course_title_input.value = t
                safe_update(course_title_input)

            existing_courses_chips.controls.append(
                ft.OutlinedButton(title_val, on_click=on_pick_title)
            )

        catalog_list_col.controls.clear()
        if not course_list:
            catalog_list_col.controls.append(
                ft.Text("No courses visible in catalog.", size=12, color="#71717a")
            )
            return

        for course in course_list:
            c_id = course.get("id")
            is_published = course.get("status") == "PUBLISHED"
            is_draft = not is_published
            is_active = active_id == c_id
            q_list = fetch_questions(c_id)
            q_count = len(q_list)

            action_controls = []

            if can_create_question and is_draft:
                def on_add_q_to_course(e, title_str=course.get("title", ""), target_id=c_id):
                    course_title_input.value = title_str
                    app_state["activeQuizId"] = target_id
                    app_state["activeFolderId"] = target_id
                    show_toast(f'Adding next question to "{title_str}"', "info")
                    safe_update(root_container)

                action_controls.append(ft.OutlinedButton("+ Add Q", on_click=on_add_q_to_course))

            if is_draft and can_approve_course and course.get("owner_id") != actor.get("id"):
                def on_approve(e, target_course=course):
                    try:
                        courses.approve_course(conn, token, target_course["id"])
                    except AppError as exc:
                        show_toast(str(exc), "err")
                        safe_update(root_container)
                        return
                    refresh_catalog()
                    show_toast(f'Approved "{target_course.get("title")}"!', "ok")
                    safe_update(root_container)

                action_controls.append(
                    ft.Button(
                        "Approve",
                        bgcolor="#059669",
                        color="#ffffff",
                        on_click=on_approve,
                    )
                )

            def on_select_course(e, target_id=c_id, target_title=course.get("title", "Course")):
                app_state["activeQuizId"] = target_id
                app_state["activeFolderId"] = target_id
                refresh_catalog()
                show_toast(f'Selected "{target_title}"', "info")
                safe_update(root_container)

            action_controls.append(
                ft.Button(
                    "Selected" if is_active else "Select",
                    bgcolor="#18181b" if is_active else "#ffffff",
                    color="#ffffff" if is_active else "#1a1614",
                    on_click=on_select_course,
                )
            )

            question_rows = []
            for q_idx, q in enumerate(q_list):
                q_tunnels = q.get("options") or []
                c_idx = q.get("correct_index")
                letter = LETTERS[c_idx] if isinstance(c_idx, int) and 0 <= c_idx < len(LETTERS) else "?"
                ans_text = f" • Ans: {letter}" if c_idx is not None else ""

                row_items = [
                    ft.Text(
                        f"Q{q_idx + 1}: {q.get('prompt', '')} ({len(q_tunnels)} tunnels{ans_text})",
                        size=12,
                        color="#52525b",
                        expand=True,
                    )
                ]

                if is_draft and can_delete_question:
                    def on_remove_question(e, q_id=q["id"], q_num=q_idx + 1, target_title=course.get("title", "Course")):
                        try:
                            questions.delete_question(conn, token, q_id)
                        except AppError as exc:
                            show_toast(str(exc), "err")
                            safe_update(root_container)
                            return
                        refresh_catalog()
                        show_toast(f'Removed Q{q_num} from "{target_title}"', "info")
                        safe_update(root_container)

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
                                        ft.Text(course.get("title", "Course"), size=14, weight=ft.FontWeight.BOLD, color="#18181b"),
                                        ft.Container(
                                            content=ft.Text(
                                                course.get("status", "DRAFT"),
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
                                    f"{q_count} {'Chamber' if q_count == 1 else 'Chambers'} • Owner: {course.get('owner_id', 'system')}",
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
            show_toast("Fill in the Course Title, Question Prompt, and all tunnel choices.", "err")
            safe_update(root_container)
            return

        course_list = fetch_courses()
        existing_course = next(
            (c for c in course_list if (c.get("title") or "").strip().lower() == title.lower()),
            None,
        )

        try:
            if existing_course:
                target_course_id = existing_course["id"]
                created_new = False
            else:
                created = courses.create_course(conn, token, title=title)
                target_course_id = created["id"]
                created_new = True

            questions.create_question(
                conn,
                token,
                target_course_id,
                prompt=prompt,
                options=tunnels,
                correct_index=correct,
            )
        except AppError as exc:
            show_toast(str(exc), "err")
            safe_update(root_container)
            return

        app_state["activeQuizId"] = target_course_id
        app_state["activeFolderId"] = target_course_id
        question_prompt_input.value = ""
        for tf in tunnel_fields_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""

        refresh_catalog()
        if created_new:
            show_toast(f'Created draft "{title}" and added 1st question!', "ok")
        else:
            q_total = len(fetch_questions(target_course_id))
            show_toast(f'Added Q{q_total} into "{title}"!', "ok")
        safe_update(root_container)

    def handle_clear_prompt(e):
        question_prompt_input.value = ""
        for tf in tunnel_fields_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""
        safe_update(root_container)

    tunnel_count_select.on_change = rebuild_tunnel_inputs
    save_question_btn.on_click = handle_save_question
    clear_prompt_btn.on_click = handle_clear_prompt

    rebuild_tunnel_inputs(update_ui=False)
    refresh_catalog()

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
                        ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text("Create Quiz", size=18, weight=ft.FontWeight.BOLD, color="#18181b"),
                                        ft.Text(
                                            "Use the same Course Title to add questions into a draft course.",
                                            size=12,
                                            color="#71717a",
                                        ),
                                    ],
                                    spacing=2,
                                    tight=True,
                                ),
                                ft.Text("Teacher (course:create / question:create)", size=12, color="#a1a1aa"),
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
                                ft.Text("Admin (course:approve)", size=12, color="#a1a1aa"),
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
        content=safe_area(
            ft.Container(
                content=ft.Container(content=page_col, width=780),
                alignment=ft.Alignment.TOP_CENTER,
                expand=True,
            )
        ),
        bgcolor="#f4f4f6",
        expand=True,
        padding=20,
    )
    return root_container