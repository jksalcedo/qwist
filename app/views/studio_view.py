import flet as ft
from app import db
from app.errors import AppError
from app.services import auth, courses, questions

MAX_QUESTIONS_PER_FOLDER = 30
LETTERS = ["A", "B", "C", "D"]


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


def build_studio_view(app_state: dict, navigate):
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

    if not (can_create_course or can_create_question or can_approve_course):
        navigate("menu")
        return ft.Container()

    def fetch_courses() -> list[dict]:
        try:
            return courses.list_courses(conn, token)
        except AppError:
            return []

    def fetch_questions(course_id: str | None) -> list[dict]:
        if not course_id:
            return []
        try:
            return courses.list_questions(conn, token, course_id)
        except AppError:
            return []

    initial_courses = fetch_courses()
    selected_folder_id = {
        "value": app_state.get("activeFolderId")
        or app_state.get("activeQuizId")
        or (initial_courses[0]["id"] if initial_courses else None)
    }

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

    folder_count_label = ft.Text("0 Courses", size=12, weight=ft.FontWeight.W_600, color="#6b5344")
    new_folder_title = ft.TextField(
        label="New Course / Folder Name",
        hint_text="e.g., Operating Systems",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    new_folder_notes = ft.TextField(
        label="Internal Notes (Optional)",
        hint_text="Draft notes for reviewers",
        bgcolor="#ffffff",
        color="#1a1614",
        width=220,
    )
    folder_cards_col = ft.Column(spacing=8, tight=True)

    active_folder_banner = ft.Text("No course selected yet.", size=12, color="#6b5344")
    question_limit_badge = ft.Container(
        content=ft.Text("0 / 30 Questions", size=12, weight=ft.FontWeight.BOLD, color="#1a1614"),
        bgcolor="#ffffff",
        padding=ft.Padding.symmetric(horizontal=12, vertical=4),
        border_radius=14,
        border=ft.Border.all(1.5, "#1a1614"),
    )

    target_folder_select = ft.Dropdown(
        label="Target Course",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    tunnel_count_select = ft.Dropdown(
        label="Number of Tunnels",
        value="3",
        bgcolor="#ffffff",
        color="#000000",
        width=190,
        options=[
            ft.dropdown.Option("2", "2 Tunnels (A-B)"),
            ft.dropdown.Option("3", "3 Tunnels (A-C)"),
            ft.dropdown.Option("4", "4 Tunnels (A-D)"),
        ],
    )
    question_prompt_input = ft.TextField(
        label="Question Prompt",
        hint_text="Enter the question for the runner...",
        bgcolor="#ffffff",
        color="#1a1614",
    )
    tunnel_inputs_col = ft.Column(spacing=8, tight=True)
    correct_tunnel_select = ft.Dropdown(
        label="Correct Tunnel",
        value="0",
        bgcolor="#ffffff",
        color="#1a1614",
        width=180,
    )
    save_question_btn = ft.Button(
        "Save Question",
        bgcolor="#18181b",
        color="#ffffff",
        height=42,
    )
    clear_question_btn = ft.OutlinedButton("Clear", height=42)
    status_msg = ft.Text("", size=12, weight=ft.FontWeight.W_600, visible=False)
    questions_list_col = ft.Column(spacing=8, tight=True)

    def safe_update(control: ft.Control):
        try:
            control.page
        except RuntimeError:
            return
        control.update()

    def set_status(msg: str, is_error: bool = False):
        status_msg.value = msg
        status_msg.color = "#dc2626" if is_error else "#047857"
        status_msg.visible = bool(msg)

    def rebuild_tunnel_inputs(e=None):
        count = min(4, max(2, int(tunnel_count_select.value or 3)))
        prev_values = [
            tf.value or ""
            for tf in tunnel_inputs_col.controls
            if isinstance(tf, ft.TextField)
        ]
        prev_correct = int(correct_tunnel_select.value or 0)

        tunnel_inputs_col.controls.clear()
        correct_tunnel_select.options = []

        for i in range(count):
            letter = LETTERS[i] if i < len(LETTERS) else str(i + 1)
            tunnel_inputs_col.controls.append(
                ft.TextField(
                    label=f"Tunnel {letter}",
                    hint_text=f"Choice for Tunnel {letter}",
                    value=prev_values[i] if i < len(prev_values) else "",
                    bgcolor="#ffffff",
                    color="#1a1614",
                )
            )
            correct_tunnel_select.options.append(
                ft.dropdown.Option(str(i), f"Tunnel {letter}")
            )

        correct_tunnel_select.value = str(min(prev_correct, count - 1))
        safe_update(tunnel_inputs_col)
        safe_update(correct_tunnel_select)

    def refresh_studio():
        course_list = fetch_courses()
        valid_ids = {c["id"] for c in course_list}
        if selected_folder_id["value"] not in valid_ids:
            selected_folder_id["value"] = course_list[0]["id"] if course_list else None

        active_course = next(
            (c for c in course_list if c["id"] == selected_folder_id["value"]),
            None,
        )
        if active_course:
            app_state["activeFolderId"] = active_course["id"]
            app_state["activeQuizId"] = active_course["id"]

        folder_count_label.value = f"{len(course_list)} {'Course' if len(course_list) == 1 else 'Courses'}"

        target_folder_select.options = []
        if not course_list:
            target_folder_select.options.append(ft.dropdown.Option("", "Create a course first..."))
            target_folder_select.disabled = True
            target_folder_select.value = ""
        else:
            target_folder_select.disabled = False
            for c in course_list:
                q_preview = fetch_questions(c["id"])
                target_folder_select.options.append(
                    ft.dropdown.Option(c["id"], f"{c['title']} ({len(q_preview)} Qs • {c.get('status', 'DRAFT')})")
                )
            target_folder_select.value = selected_folder_id["value"] or ""

        folder_cards_col.controls.clear()
        if not course_list:
            folder_cards_col.controls.append(
                ft.Text("No courses available yet. Create a draft course above.", size=12, color="#6b5344")
            )
        else:
            for c in course_list:
                c_id = c["id"]
                is_sel = c_id == selected_folder_id["value"]
                is_pub = c.get("status") == "PUBLISHED"
                q_preview = fetch_questions(c_id)
                q_len = len(q_preview)

                def on_select_course(e, target_id=c_id):
                    selected_folder_id["value"] = target_id
                    app_state["activeFolderId"] = target_id
                    app_state["activeQuizId"] = target_id
                    refresh_studio()
                    safe_update(root_container)

                def on_approve_course(e, course_obj=c):
                    try:
                        courses.approve_course(conn, token, course_obj["id"])
                    except AppError as exc:
                        set_status(str(exc), is_error=True)
                        safe_update(status_msg)
                        return
                    set_status(f'Approved and published "{course_obj.get("title")}".')
                    refresh_studio()
                    safe_update(root_container)

                row_items = [
                    ft.Column(
                        [
                            ft.Text(
                                c.get("title", "Course"),
                                size=14,
                                weight=ft.FontWeight.BOLD,
                                color="#ffffff" if is_sel else "#1a1614",
                            ),
                            ft.Text(
                                f"{q_len} / {MAX_QUESTIONS_PER_FOLDER} questions • {c.get('status', 'DRAFT')}",
                                size=11,
                                color="#d4d4d8" if is_sel else "#6b5344",
                            ),
                        ],
                        spacing=2,
                        tight=True,
                        expand=True,
                    ),
                    ft.Text(
                        "Selected" if is_sel else "Open",
                        size=11,
                        weight=ft.FontWeight.W_600,
                        color="#ffffff" if is_sel else "#1a1614",
                    ),
                ]

                if not is_pub and can_approve_course and c.get("owner_id") != actor.get("id"):
                    row_items.append(
                        ft.Button(
                            "Approve",
                            bgcolor="#059669",
                            color="#ffffff",
                            on_click=on_approve_course,
                        )
                    )

                folder_cards_col.controls.append(
                    ft.Container(
                        content=ft.Row(row_items, alignment=ft.MainAxisAlignment.SPACE_BETWEEN, spacing=8),
                        bgcolor="#18181b" if is_sel else "#ffffff",
                        padding=12,
                        border_radius=14,
                        border=ft.Border.all(2, "#1a1614"),
                        on_click=on_select_course,
                    )
                )

        q_list = fetch_questions(active_course["id"]) if active_course else []
        at_limit = (active_course is None) or (len(q_list) >= MAX_QUESTIONS_PER_FOLDER)

        question_limit_badge.content.value = f"{len(q_list)} / {MAX_QUESTIONS_PER_FOLDER} Questions"
        active_folder_banner.value = (
            f"Adding to course: \"{active_course.get('title')}\" ({active_course.get('status', 'DRAFT')})"
            if active_course
            else "Create or select a course before adding questions."
        )
        save_question_btn.disabled = at_limit or not can_create_question

        questions_list_col.controls.clear()
        if not active_course:
            questions_list_col.controls.append(
                ft.Text("Select a course to view its questions.", size=12, color="#6b5344")
            )
        elif not q_list:
            questions_list_col.controls.append(
                ft.Text(f"No questions in \"{active_course.get('title')}\" yet.", size=12, color="#6b5344")
            )
        else:
            for idx, q in enumerate(q_list):
                opts = q.get("options") or []
                c_idx = q.get("correct_index")
                letter = LETTERS[c_idx] if isinstance(c_idx, int) and 0 <= c_idx < len(LETTERS) else "?"
                ans_suffix = f" • Correct: Tunnel {letter}" if c_idx is not None else ""

                row_controls = [
                    ft.Text(
                        f"Q{idx + 1}: {q.get('prompt', '')} ({len(opts)} tunnels{ans_suffix})",
                        size=12,
                        color="#1a1614",
                        expand=True,
                    )
                ]

                if can_delete_question and active_course.get("status") == "DRAFT":
                    def on_remove_q(e, q_id=q["id"], q_num=idx + 1):
                        try:
                            questions.delete_question(conn, token, q_id)
                        except AppError as exc:
                            set_status(str(exc), is_error=True)
                            safe_update(status_msg)
                            return
                        set_status(f"Removed Q{q_num}.")
                        refresh_studio()
                        safe_update(root_container)

                    row_controls.append(
                        ft.TextButton(
                            "Remove",
                            style=ft.ButtonStyle(color="#dc2626"),
                            on_click=on_remove_q,
                        )
                    )

                questions_list_col.controls.append(
                    ft.Container(
                        content=ft.Row(row_controls, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        bgcolor="#ffffff",
                        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                        border_radius=12,
                        border=ft.Border.all(1, "#d4d4d8"),
                    )
                )

    def handle_create_folder(e):
        title = (new_folder_title.value or "").strip()
        if not title:
            set_status("Please enter a course name.", is_error=True)
            safe_update(status_msg)
            return

        try:
            created = courses.create_course(
                conn,
                token,
                title=title,
                internal_notes=(new_folder_notes.value or "").strip() or None,
            )
        except AppError as exc:
            set_status(str(exc), is_error=True)
            safe_update(status_msg)
            return

        selected_folder_id["value"] = created["id"]
        app_state["activeFolderId"] = created["id"]
        app_state["activeQuizId"] = created["id"]
        new_folder_title.value = ""
        new_folder_notes.value = ""
        set_status(f'Created draft course "{title}". Now add up to {MAX_QUESTIONS_PER_FOLDER} questions.')
        refresh_studio()
        safe_update(root_container)

    def handle_target_folder_change(e):
        selected_folder_id["value"] = target_folder_select.value or None
        if selected_folder_id["value"]:
            app_state["activeFolderId"] = selected_folder_id["value"]
            app_state["activeQuizId"] = selected_folder_id["value"]
        refresh_studio()
        safe_update(root_container)

    def handle_clear_question(e):
        question_prompt_input.value = ""
        for tf in tunnel_inputs_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""
        correct_tunnel_select.value = "0"
        set_status("", is_error=False)
        safe_update(root_container)

    def handle_save_question(e):
        course_id = selected_folder_id["value"]
        if not course_id:
            set_status("Please create or select a course first.", is_error=True)
            safe_update(status_msg)
            return

        prompt = (question_prompt_input.value or "").strip()
        options = [
            (tf.value or "").strip()
            for tf in tunnel_inputs_col.controls
            if isinstance(tf, ft.TextField)
        ]
        correct_idx = int(correct_tunnel_select.value or 0)

        if not prompt or not options or any(not opt for opt in options):
            set_status("Fill out the question prompt and every tunnel choice.", is_error=True)
            safe_update(status_msg)
            return

        try:
            questions.create_question(
                conn,
                token,
                course_id,
                prompt=prompt,
                options=options,
                correct_index=correct_idx,
            )
        except AppError as exc:
            set_status(str(exc), is_error=True)
            safe_update(status_msg)
            return

        question_prompt_input.value = ""
        for tf in tunnel_inputs_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""
        correct_tunnel_select.value = "0"

        updated_qs = fetch_questions(course_id)
        set_status(f"Saved question ({len(updated_qs)}/{MAX_QUESTIONS_PER_FOLDER}).")
        refresh_studio()
        safe_update(root_container)

    tunnel_count_select.on_change = rebuild_tunnel_inputs
    target_folder_select.on_change = handle_target_folder_change
    clear_question_btn.on_click = handle_clear_question
    save_question_btn.on_click = handle_save_question

    rebuild_tunnel_inputs()
    refresh_studio()

    body_col = ft.Column(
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
                                        ft.Text("1. Quiz Courses", size=18, weight=ft.FontWeight.BOLD, color="#1a1614"),
                                        ft.Text(
                                            "Create a draft course first, then select it to add questions.",
                                            size=12,
                                            color="#6b5344",
                                        ),
                                    ],
                                    spacing=2,
                                    tight=True,
                                ),
                                folder_count_label,
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Row(
                            [
                                new_folder_title,
                                new_folder_notes,
                                ft.Button(
                                    "+ Create Draft",
                                    bgcolor="#18181b",
                                    color="#ffffff",
                                    height=48,
                                    disabled=not can_create_course,
                                    on_click=handle_create_folder,
                                ),
                            ],
                            spacing=8,
                        ),
                        folder_cards_col,
                    ],
                    spacing=12,
                    tight=True,
                ),
                bgcolor="#fbf6ee",
                padding=20,
                border_radius=20,
                border=ft.Border.all(2.5, "#1a1614"),
            ),
            ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text("2. Add Question to Course", size=18, weight=ft.FontWeight.BOLD, color="#1a1614"),
                                        active_folder_banner,
                                    ],
                                    spacing=2,
                                    tight=True,
                                ),
                                question_limit_badge,
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Row([target_folder_select, tunnel_count_select], spacing=10),
                        question_prompt_input,
                        tunnel_inputs_col,
                        ft.Row(
                            [
                                correct_tunnel_select,
                                save_question_btn,
                                clear_question_btn,
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.END,
                        ),
                        status_msg,
                    ],
                    spacing=12,
                    tight=True,
                ),
                bgcolor="#fbf6ee",
                padding=20,
                border_radius=20,
                border=ft.Border.all(2.5, "#1a1614"),
            ),
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Questions in Selected Course", size=16, weight=ft.FontWeight.BOLD, color="#1a1614"),
                        questions_list_col,
                    ],
                    spacing=10,
                    tight=True,
                ),
                bgcolor="#fbf6ee",
                padding=20,
                border_radius=20,
                border=ft.Border.all(2.5, "#1a1614"),
            ),
        ],
        spacing=16,
        scroll=ft.ScrollMode.AUTO,
    )

    root_container = ft.Container(
        content=ft.Container(content=body_col, width=780),
        bgcolor="#ffffff",
        expand=True,
        padding=20,
        alignment=ft.Alignment.TOP_CENTER,
    )
    return root_container