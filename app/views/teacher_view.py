from datetime import datetime
import flet as ft
import store

MIN_TUNNELS = 3
MAX_TUNNELS = 4
LETTERS = ["A", "B", "C", "D"]


def build_teacher_view(app_state: dict, navigate):
    current_user = store.get_current_user(app_state)
    if not current_user:
        navigate("login")
        return ft.Container()

    quizzes = app_state.setdefault("quizzes", [])
    if not quizzes:
        quizzes.extend(store.get_default_state()["quizzes"])

    actor_dot = ft.Container(
        width=10,
        height=10,
        border_radius=5,
        bgcolor=current_user.get("dinoColor", "#f59e0b"),
    )
    actor_pill = ft.Container(
        content=ft.Row(
            [
                actor_dot,
                ft.Text(
                    f"{current_user.get('name')} • {current_user.get('role')}",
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
        "Showing all questions in this course",
        size=12,
        color="#6b5344",
    )

    target_quiz_select = ft.Dropdown(
        label="Target Course / Quiz",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    new_course_title_input = ft.TextField(
        label="New Course Title",
        hint_text="e.g., Networking Basics 101",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    create_course_btn = ft.Button(
        "Create Course",
        bgcolor="#18181b",
        color="#ffffff",
        height=44,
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
        label="Number of Tunnels (Min 3, Max 4)",
        value="3",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
        options=[
            ft.dropdown.Option("3", "3 Tunnels (A - C)"),
            ft.dropdown.Option("4", "4 Tunnels (A - D)"),
        ],
    )
    correct_tunnel_select = ft.Dropdown(
        label="Safe Tunnel (Correct Answer)",
        value="0",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    tunnel_inputs_col = ft.Column(spacing=8, tight=True)
    add_question_btn = ft.Button(
        "+ Add Question to Course",
        bgcolor="#18181b",
        color="#ffffff",
        height=44,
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
            return MIN_TUNNELS
        return min(MAX_TUNNELS, max(MIN_TUNNELS, num))

    def get_selected_quiz() -> dict | None:
        course_list = app_state.get("quizzes") or []
        if not course_list:
            return None
        chosen_id = target_quiz_select.value or app_state.get("activeQuizId")
        for q in course_list:
            if q.get("id") == chosen_id:
                return q
        return course_list[0]

    def refresh_course_dropdown():
        course_list = app_state.get("quizzes") or []
        active_id = app_state.get("activeQuizId")
        target_quiz_select.options = [
            ft.dropdown.Option(
                q["id"],
                f"{q.get('title', 'Course')} ({len(q.get('questions') or [])} Qs • {q.get('status', 'DRAFT')})",
            )
            for q in course_list
        ]
        if course_list:
            valid_ids = {q["id"] for q in course_list}
            target_quiz_select.value = active_id if active_id in valid_ids else course_list[0]["id"]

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
                ft.dropdown.Option(str(i), f"Tunnel {letter} (Safe Path)")
            )

        correct_tunnel_select.value = str(min(prev_correct, count - 1))
        if update_ui and root_container.page:
            tunnel_inputs_col.update()
            correct_tunnel_select.update()

    def refresh_question_list():
        quiz = get_selected_quiz()
        questions_list_col.controls.clear()

        if not quiz:
            question_count_pill.content.value = "0 Questions"
            selected_course_meta.value = "No course selected"
            questions_list_col.controls.append(
                ft.Text("No courses available yet.", size=12, color="#6b5344")
            )
            return

        app_state["activeQuizId"] = quiz["id"]
        app_state["activeFolderId"] = quiz["id"]
        store.save_state(app_state)

        q_list = quiz.setdefault("questions", [])
        total = len(q_list)
        question_count_pill.content.value = f"{total} {'Question' if total == 1 else 'Questions'}"
        selected_course_meta.value = f"{quiz.get('title')} • {quiz.get('status', 'DRAFT')} • {total} total"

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
            tunnels = q.get("tunnels") or q.get("options") or []
            correct_idx = q.get("correct", q.get("correctIndex", 0))

            def on_remove_q(e, idx=q_idx, target_quiz=quiz):
                if not store.has_perm(app_state, "quiz:create"):
                    show_feedback(f"{current_user.get('role')} lacks permission to edit questions.", "err")
                    root_container.update()
                    return
                target_quiz["questions"].pop(idx)
                store.record_audit(
                    app_state,
                    "QUESTION_DELETE",
                    target_quiz.get("title", "Course"),
                    "ALLOW",
                    f"Removed Q{idx + 1}",
                )
                store.save_state(app_state)
                refresh_course_dropdown()
                refresh_question_list()
                show_feedback(f"Removed Q{idx + 1}.", "info")
                root_container.update()

            option_chips = []
            for t_idx, label in enumerate(tunnels):
                is_safe = t_idx == correct_idx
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
                            ft.Row(
                                [
                                    ft.Text(
                                        f"Q{q_idx + 1}. {q.get('prompt', '')}",
                                        size=12,
                                        weight=ft.FontWeight.BOLD,
                                        color="#1a1614",
                                        expand=True,
                                    ),
                                    ft.TextButton(
                                        "Remove",
                                        style=ft.ButtonStyle(color="#dc2626"),
                                        on_click=on_remove_q,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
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
        new_course_box.update()

    def handle_create_course(e):
        if not store.has_perm(app_state, "quiz:create"):
            store.record_audit(
                app_state,
                "QUIZ_CREATE",
                "New Course",
                "DENY",
                f"{current_user.get('role')} lacks quiz:create",
            )
            show_feedback(f"{current_user.get('role')} lacks quiz:create permission!", "err")
            root_container.update()
            return

        title = (new_course_title_input.value or "").strip()
        if not title:
            show_feedback("Enter a course title first.", "err")
            root_container.update()
            return

        new_quiz = {
            "id": f"quiz_{int(datetime.now().timestamp() * 1000)}",
            "title": title,
            "status": "PUBLISHED",
            "author": current_user.get("name", "Teacher"),
            "questions": [],
        }
        app_state.setdefault("quizzes", []).append(new_quiz)
        app_state["activeQuizId"] = new_quiz["id"]
        app_state["activeFolderId"] = new_quiz["id"]
        store.record_audit(app_state, "QUIZ_CREATE", title, "ALLOW", "Created new empty course")
        store.save_state(app_state)

        new_course_title_input.value = ""
        new_course_box.visible = False
        refresh_course_dropdown()
        refresh_question_list()
        show_feedback(f'Created "{title}" — now add unlimited questions!', "ok")
        root_container.update()

    def handle_add_question(e):
        if not store.has_perm(app_state, "quiz:create"):
            store.record_audit(
                app_state,
                "QUESTION_ADD",
                "Form Submit",
                "DENY",
                f"{current_user.get('role')} lacks quiz:create",
            )
            show_feedback(f"{current_user.get('role')} lacks quiz:create permission!", "err")
            root_container.update()
            return

        quiz = get_selected_quiz()
        if not quiz:
            return

        prompt = (question_prompt_input.value or "").strip()
        count = clamp_tunnel_count(tunnel_count_select.value)
        tunnels = [
            (tf.value or "").strip()
            for tf in tunnel_inputs_col.controls[:count]
            if isinstance(tf, ft.TextField)
        ]

        if not prompt or len(tunnels) < MIN_TUNNELS or len(tunnels) > MAX_TUNNELS or any(not t for t in tunnels):
            show_feedback("Please fill in the question and all 3-4 tunnel answers.", "err")
            root_container.update()
            return

        correct = min(count - 1, max(0, int(correct_tunnel_select.value or 0)))
        q_list = quiz.setdefault("questions", [])
        q_list.append({"prompt": prompt, "tunnels": tunnels, "correct": correct})

        store.record_audit(
            app_state,
            "QUESTION_ADD",
            quiz.get("title", "Course"),
            "ALLOW",
            f"Added Q{len(q_list)} ({count} tunnels)",
        )
        store.save_state(app_state)

        question_prompt_input.value = ""
        for tf in tunnel_inputs_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""

        refresh_course_dropdown()
        refresh_question_list()
        show_feedback(f'Added Question #{len(q_list)} to "{quiz.get("title")}"!', "ok")
        root_container.update()

    def handle_play_course(e):
        quiz = get_selected_quiz()
        if not quiz or not (quiz.get("questions") or []):
            show_feedback("Add at least 1 question before playing this course!", "err")
            root_container.update()
            return
        app_state["activeQuizId"] = quiz["id"]
        app_state["activeFolderId"] = quiz["id"]
        store.save_state(app_state)
        navigate("game")

    def handle_course_change(e):
        if target_quiz_select.value:
            app_state["activeQuizId"] = target_quiz_select.value
            app_state["activeFolderId"] = target_quiz_select.value
            store.save_state(app_state)
        refresh_question_list()
        root_container.update()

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
                                    "Add as many questions as you want (3 or 4 tunnels per question).",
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
        content=ft.Container(content=page_col, width=960),
        bgcolor="#f2b082",
        expand=True,
        padding=20,
        alignment=ft.Alignment.TOP_CENTER,
    )
    return root_container