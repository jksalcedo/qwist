import flet as ft
from app import db
from app.errors import AppError
from app.services import auth, courses, questions
from app.utils.layout import safe_area

MIN_TUNNELS = 2
MAX_TUNNELS = 4
LETTERS = ["A", "B", "C", "D"]


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


def build_teacher_view(app_state: dict, navigate):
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

    current_user = session["user"]
    roles_label = ", ".join(session.get("roles") or []) or "User"
    perms = set(session.get("permissions") or [])
    can_create_course = "course:create" in perms
    can_create_question = "question:create" in perms
    can_delete_question = "question:delete" in perms

    def safe_update(ctrl: ft.Control):
        if getattr(ctrl, "page", None) is not None:
            ctrl.update()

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

    actor_dot = ft.Container(
        width=10,
        height=10,
        border_radius=5,
        bgcolor="#f59e0b",
    )
    actor_pill = ft.Container(
        content=ft.Row(
            [
                actor_dot,
                ft.Text(
                    f"{current_user.get('display_name') or current_user.get('username')} • {roles_label}",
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

    question_count_pill = ft.Container(
        content=ft.Text("0 Questions", size=12, weight=ft.FontWeight.W_600, color="#1a1614"),
        bgcolor="#ffffff",
        padding=ft.Padding.symmetric(horizontal=12, vertical=4),
        border_radius=16,
        border=ft.Border.all(2, "#1a1614"),
    )
    selected_course_meta = ft.Text(
        "Showing questions in this course",
        size=12,
        color="#6b5344",
    )

    target_quiz_select = ft.Dropdown(
        label="Target Course",
        bgcolor="#ffffff",
        color="#1a1614",
        text_style=ft.TextStyle(color="#1a1614"),
        expand=True,
    )
    new_course_title_input = ft.TextField(
        label="New Draft Course Title",
        hint_text="e.g., Networking Basics 101",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    create_course_btn = ft.Button(
        "Create Draft",
        bgcolor="#18181b",
        color="#ffffff",
        height=44,
        disabled=not can_create_course,
    )
    new_course_box = ft.Row(
        [new_course_title_input, create_course_btn],
        spacing=8,
        visible=False,
    )
    new_course_toggle_btn = ft.OutlinedButton("+ New Course", height=44)

    question_prompt_input = ft.TextField(
        label="Question Prompt",
        hint_text="e.g., Which protocol encrypts web traffic over port 443?",
        bgcolor="#ffffff",
        color="#1a1614",
    )
    tunnel_count_select = ft.Dropdown(
        label="Number of Tunnels (Min 2, Max 4)",
        value="3",
        bgcolor="#ffffff",
        color="#1a1614",
        text_style=ft.TextStyle(color="#1a1614"),
        expand=True,
        options=[
            ft.dropdown.Option(
                "2", "2 Tunnels (A - B)", style=ft.ButtonStyle(color="#1a1614")
            ),
            ft.dropdown.Option(
                "3", "3 Tunnels (A - C)", style=ft.ButtonStyle(color="#1a1614")
            ),
            ft.dropdown.Option(
                "4", "4 Tunnels (A - D)", style=ft.ButtonStyle(color="#1a1614")
            ),
        ],
    )
    correct_tunnel_select = ft.Dropdown(
        label="Safe Tunnel (Correct Answer)",
        value="0",
        bgcolor="#ffffff",
        color="#1a1614",
        text_style=ft.TextStyle(color="#1a1614"),
        expand=True,
    )
    tunnel_inputs_col = ft.Column(spacing=8, tight=True)
    add_question_btn = ft.Button(
        "+ Add Question to Course",
        bgcolor="#18181b",
        color="#ffffff",
        height=44,
        disabled=not can_create_question,
    )

    feedback_text = ft.Text("", size=12, weight=ft.FontWeight.W_600, visible=False)
    feedback_banner = ft.Container(
        content=feedback_text,
        bgcolor="#29221e",
        padding=ft.Padding.symmetric(horizontal=14, vertical=8),
        border_radius=16,
        visible=False,
    )

    questions_list_col = ft.Column(spacing=10, tight=True)

    def show_feedback(msg: str, kind: str = "info"):
        feedback_text.value = msg
        feedback_text.visible = bool(msg)
        if kind == "err":
            feedback_banner.bgcolor = "#dc2626"
            feedback_text.color = "#ffffff"
        elif kind == "ok":
            feedback_banner.bgcolor = "#047857"
            feedback_text.color = "#ffffff"
        else:
            feedback_banner.bgcolor = "#29221e"
            feedback_text.color = "#fbf6ee"
        feedback_banner.visible = bool(msg)

    def clamp_tunnel_count(val) -> int:
        try:
            num = int(val)
        except (TypeError, ValueError):
            return 3
        return min(MAX_TUNNELS, max(MIN_TUNNELS, num))

    def get_selected_course() -> dict | None:
        course_list = fetch_courses()
        if not course_list:
            return None
        chosen_id = target_quiz_select.value or app_state.get("activeQuizId") or app_state.get("activeFolderId")
        for c in course_list:
            if c.get("id") == chosen_id:
                return c
        return course_list[0]

    def refresh_course_dropdown():
        course_list = fetch_courses()
        active_id = app_state.get("activeQuizId") or app_state.get("activeFolderId")
        target_quiz_select.options = [
            ft.dropdown.Option(
                c["id"],
                f"{c.get('title', 'Course')} ({c.get('status', 'DRAFT')})",
                style=ft.ButtonStyle(color="#1a1614"),
            )
            for c in course_list
        ]
        if course_list:
            valid_ids = {c["id"] for c in course_list}
            target_quiz_select.value = active_id if active_id in valid_ids else course_list[0]["id"]
        else:
            target_quiz_select.value = None

    def rebuild_tunnel_inputs(e=None, update_ui: bool = True):
        count = clamp_tunnel_count(tunnel_count_select.value)
        tunnel_count_select.value = str(count)

        prev_values = [
            tf.value or ""
            for tf in tunnel_inputs_col.controls
            if isinstance(tf, ft.TextField)
        ]
        prev_correct = int(correct_tunnel_select.value or 0)

        tunnel_inputs_col.controls.clear()
        correct_tunnel_select.options = []

        for i in range(count):
            letter = LETTERS[i]
            tunnel_inputs_col.controls.append(
                ft.TextField(
                    label=f"Tunnel {letter}",
                    hint_text=f"Answer label for Tunnel {letter}",
                    value=prev_values[i] if i < len(prev_values) else "",
                    bgcolor="#ffffff",
                    color="#1a1614",
                )
            )
            correct_tunnel_select.options.append(
                ft.dropdown.Option(
                    str(i),
                    f"Tunnel {letter} (Safe Path)",
                    style=ft.ButtonStyle(color="#1a1614"),
                )
            )

        correct_tunnel_select.value = str(min(prev_correct, count - 1))
        if update_ui:
            safe_update(tunnel_inputs_col)
            safe_update(correct_tunnel_select)

    def refresh_question_list():
        course = get_selected_course()
        questions_list_col.controls.clear()

        if not course:
            question_count_pill.content.value = "0 Questions"
            selected_course_meta.value = "No course selected"
            questions_list_col.controls.append(
                ft.Text("No courses available yet.", size=12, color="#6b5344")
            )
            return

        app_state["activeQuizId"] = course["id"]
        app_state["activeFolderId"] = course["id"]

        q_list = fetch_questions(course["id"])
        total = len(q_list)
        question_count_pill.content.value = f"{total} {'Question' if total == 1 else 'Questions'}"
        selected_course_meta.value = f"{course.get('title')} • {course.get('status', 'DRAFT')} • {total} total"

        if total == 0:
            questions_list_col.controls.append(
                ft.Container(
                    content=ft.Text(
                        "No questions yet. Add your first question using the form.",
                        size=12,
                        color="#6b5344",
                        text_align=ft.TextAlign.CENTER,
                    ),
                    bgcolor="#ffffff",
                    padding=16,
                    border_radius=14,
                    border=ft.Border.all(1, "#d4d4d8"),
                )
            )
            return

        for q_idx, q in enumerate(q_list):
            tunnels = q.get("options") or []
            correct_idx = q.get("correct_index")
            row_top = [
                ft.Text(
                    f"Q{q_idx + 1}. {q.get('prompt', '')}",
                    size=12,
                    weight=ft.FontWeight.BOLD,
                    color="#1a1614",
                    expand=True,
                )
            ]

            if can_delete_question and course.get("status") == "DRAFT":
                def on_remove_q(e, q_id=q["id"], q_num=q_idx + 1):
                    try:
                        questions.delete_question(conn, token, q_id)
                    except AppError as exc:
                        show_feedback(str(exc), "err")
                        safe_update(root_container)
                        return
                    refresh_course_dropdown()
                    refresh_question_list()
                    show_feedback(f"Removed Q{q_num}.", "info")
                    safe_update(root_container)

                row_top.append(
                    ft.TextButton(
                        "Remove",
                        style=ft.ButtonStyle(color="#dc2626"),
                        on_click=on_remove_q,
                    )
                )

            option_chips = []
            for t_idx, label in enumerate(tunnels):
                is_safe = isinstance(correct_idx, int) and t_idx == correct_idx
                letter = LETTERS[t_idx] if t_idx < len(LETTERS) else str(t_idx + 1)
                option_chips.append(
                    ft.Container(
                        content=ft.Text(
                            f"{letter}: {label}{' [Safe]' if is_safe else ''}",
                            size=11,
                            weight=ft.FontWeight.BOLD if is_safe else ft.FontWeight.W_400,
                            color="#064e3b" if is_safe else "#27272a",
                        ),
                        bgcolor="#d1fae5" if is_safe else "#f4f4f5",
                        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                        border_radius=10,
                        border=ft.Border.all(1, "#6ee7b7" if is_safe else "#e4e4e7"),
                    )
                )

            questions_list_col.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(row_top, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                            ft.Row(option_chips, wrap=True, spacing=6, run_spacing=6),
                        ],
                        spacing=8,
                        tight=True,
                    ),
                    bgcolor="#ffffff",
                    padding=12,
                    border_radius=14,
                    border=ft.Border.all(1, "#d4d4d8"),
                )
            )

    def handle_toggle_new_course(e):
        new_course_box.visible = not new_course_box.visible
        safe_update(new_course_box)

    def handle_create_course(e):
        title = (new_course_title_input.value or "").strip()
        if not title:
            show_feedback("Enter a course title first.", "err")
            safe_update(root_container)
            return

        try:
            created = courses.create_course(conn, token, title=title)
        except AppError as exc:
            show_feedback(str(exc), "err")
            safe_update(root_container)
            return

        app_state["activeQuizId"] = created["id"]
        app_state["activeFolderId"] = created["id"]
        new_course_title_input.value = ""
        new_course_box.visible = False
        refresh_course_dropdown()
        refresh_question_list()
        show_feedback(f'Created draft "{title}" — now add questions!', "ok")
        safe_update(root_container)

    def handle_add_question(e):
        course = get_selected_course()
        if not course:
            show_feedback("Select or create a course first.", "err")
            safe_update(root_container)
            return

        prompt = (question_prompt_input.value or "").strip()
        count = clamp_tunnel_count(tunnel_count_select.value)
        tunnels = [
            (tf.value or "").strip()
            for tf in tunnel_inputs_col.controls[:count]
            if isinstance(tf, ft.TextField)
        ]

        if not prompt or len(tunnels) < MIN_TUNNELS or len(tunnels) > MAX_TUNNELS or any(not t for t in tunnels):
            show_feedback("Please fill in the question and all tunnel answers.", "err")
            safe_update(root_container)
            return

        correct = min(count - 1, max(0, int(correct_tunnel_select.value or 0)))

        try:
            questions.create_question(
                conn,
                token,
                course["id"],
                prompt=prompt,
                options=tunnels,
                correct_index=correct,
            )
        except AppError as exc:
            show_feedback(str(exc), "err")
            safe_update(root_container)
            return

        question_prompt_input.value = ""
        for tf in tunnel_inputs_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""

        updated_qs = fetch_questions(course["id"])
        refresh_course_dropdown()
        refresh_question_list()
        show_feedback(f'Added Question #{len(updated_qs)} to "{course.get("title")}"!', "ok")
        safe_update(root_container)

    def handle_play_course(e):
        course = get_selected_course()
        if not course:
            show_feedback("Select a course first!", "err")
            safe_update(root_container)
            return
        q_list = fetch_questions(course["id"])
        if not q_list:
            show_feedback("Add at least 1 question before playing this course!", "err")
            safe_update(root_container)
            return
        app_state["activeQuizId"] = course["id"]
        app_state["activeFolderId"] = course["id"]
        navigate("game")

    def handle_course_change(e):
        if target_quiz_select.value:
            app_state["activeQuizId"] = target_quiz_select.value
            app_state["activeFolderId"] = target_quiz_select.value
        refresh_question_list()
        safe_update(root_container)

    tunnel_count_select.on_change = rebuild_tunnel_inputs
    target_quiz_select.on_change = handle_course_change
    new_course_toggle_btn.on_click = handle_toggle_new_course
    create_course_btn.on_click = handle_create_course
    new_course_title_input.on_submit = handle_create_course
    add_question_btn.on_click = handle_add_question

    refresh_course_dropdown()
    rebuild_tunnel_inputs(update_ui=False)
    refresh_question_list()

    builder_card = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text("Add Question to Course", size=18, weight=ft.FontWeight.BOLD, color="#1a1614"),
                                ft.Text(
                                    "Add questions to draft courses (2 to 4 tunnels per question).",
                                    size=12,
                                    color="#6b5344",
                                ),
                            ],
                            spacing=2,
                            tight=True,
                        ),
                        question_count_pill,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row([target_quiz_select, new_course_toggle_btn], spacing=8),
                new_course_box,
                question_prompt_input,
                ft.Row([tunnel_count_select, correct_tunnel_select], spacing=10),
                tunnel_inputs_col,
                add_question_btn,
            ],
            spacing=12,
            tight=True,
        ),
        bgcolor="#fbf6ee",
        padding=20,
        border_radius=20,
        border=ft.Border.all(2.5, "#1a1614"),
        expand=True,
    )

    list_card = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text("Course Questions", size=18, weight=ft.FontWeight.BOLD, color="#1a1614"),
                                selected_course_meta,
                            ],
                            spacing=2,
                            tight=True,
                        ),
                        ft.Button(
                            "Play Course ->",
                            bgcolor="#047857",
                            color="#ffffff",
                            on_click=handle_play_course,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                questions_list_col,
            ],
            spacing=12,
            tight=True,
        ),
        bgcolor="#fbf6ee",
        padding=20,
        border_radius=20,
        border=ft.Border.all(2.5, "#1a1614"),
        expand=True,
    )

    page_col = ft.Column(
        [
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.OutlinedButton("<- Menu", on_click=lambda e: navigate("menu")),
                                    ft.Text("TEACHER STUDIO", size=11, weight=ft.FontWeight.BOLD, color="#6b5344"),
                                ],
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            ft.Text("Course & Tunnel Builder", size=26, weight=ft.FontWeight.BOLD, color="#1a1614"),
                        ],
                        spacing=4,
                        tight=True,
                    ),
                    actor_pill,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            feedback_banner,
            ft.ResponsiveRow(
                [
                    ft.Column([builder_card], col={"xs": 12, "lg": 7}),
                    ft.Column([list_card], col={"xs": 12, "lg": 5}),
                ],
                run_spacing=16,
            ),
        ],
        spacing=16,
        scroll=ft.ScrollMode.AUTO,
    )

    root_container = ft.Container(
        content=safe_area(
            ft.Container(
                content=ft.Container(content=page_col, width=960),
                alignment=ft.Alignment.TOP_CENTER,
                expand=True,
            )
        ),
        bgcolor="#f2b082",
        expand=True,
        padding=20,
    )
    return root_container