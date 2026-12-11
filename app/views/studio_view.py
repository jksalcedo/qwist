import flet as ft
from app import db
from app.errors import AppError
from app.services import auth, courses, questions
from app.utils.layout import safe_area

MAX_QUESTIONS_PER_FOLDER = 30
LETTERS = ["A", "B", "C", "D"]

# Palette (shared with the login, menu, game and users views)
BG_BEIGE = "#efe7da"
CARD_WHITE = "#ffffff"
FIELD_BEIGE = "#faf6ef"
INK_BLACK = "#111111"
MUTED_BLACK = "#4a4640"
SUBTLE_BORDER = "#c9bfa9"
HINT_GREY = "#7c756b"
HOVER_INK = "#2e2b27"
SELECTED_MUTED = "#d9d2c3"
OK_FG = "#1f5a37"
OK_BG = "#dcebdd"
WARN_FG = "#7a5200"
WARN_BG = "#f6e7c1"
ERROR_FG = "#a62b1f"
ERROR_BG = "#fbece8"
MOSS = "#2f5d46"
MOSS_HOVER = "#3b7156"
ONLINE_DOT = "#2e8b57"


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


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
            ft.ControlState.DISABLED: "#8c867a",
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


def _section_card(
    title: str,
    subtitle: ft.Control,
    children: list[ft.Control],
    trailing: ft.Control | None = None,
) -> ft.Container:
    header_items: list[ft.Control] = [
        ft.Column(
            [
                ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=INK_BLACK),
                subtitle,
            ],
            spacing=4,
            tight=True,
            expand=True,
        )
    ]
    if trailing is not None:
        header_items.append(trailing)

    return ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    header_items,
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                *children,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=14,
            tight=True,
        ),
        bgcolor=CARD_WHITE,
        padding=22,
        border_radius=20,
        border=ft.Border.all(2, INK_BLACK),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=0,
            color=INK_BLACK,
            offset=ft.Offset(4, 4),
        ),
    )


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

    # -------------------------------------------------------- responsive header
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
                        border=ft.Border.all(2, BG_BEIGE),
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

    nav_buttons = ft.Row(
        [
            ft.OutlinedButton(
                "Menu",
                icon=ft.Icons.ARROW_BACK,
                style=_outline_style(),
                on_click=lambda e: navigate("menu"),
            ),
            ft.Button(
                "Start run",
                icon=ft.Icons.PLAY_ARROW_ROUNDED,
                style=_filled_style(INK_BLACK, HOVER_INK),
                on_click=lambda e: navigate("game"),
            ),
        ],
        spacing=8,
        tight=True,
    )

    title_block = ft.Column(
        [
            ft.Text("Quiz studio", size=30, weight=ft.FontWeight.BOLD, color=INK_BLACK),
            ft.Text(
                "Build courses and the questions players answer in the cavern.",
                size=13,
                color=MUTED_BLACK,
            ),
        ],
        spacing=4,
        tight=True,
    )

    header_section = ft.ResponsiveRow(
        [
            ft.Container(
                content=title_block,
                col={"xs": 12, "md": 6},
            ),
            ft.Container(
                content=ft.Row(
                    [nav_buttons, user_block],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    wrap=True,
                    run_spacing=10,
                    spacing=14,
                ),
                col={"xs": 12, "md": 6},
            ),
        ],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        run_spacing=12,
    )

    # ---------------------------------------------------------- section 1 controls
    folder_count_label = ft.Text(
        "0 courses", size=12, weight=ft.FontWeight.W_600, color=MUTED_BLACK
    )
    new_folder_title = _styled_field(
        label="Course name",
        hint_text="e.g., Operating Systems",
        prefix_icon=ft.Icons.FOLDER_OUTLINED,
        disabled=not can_create_course,
    )
    new_folder_notes = _styled_field(
        label="Internal notes (optional)",
        hint_text="Draft notes for reviewers",
        prefix_icon=ft.Icons.NOTES,
        disabled=not can_create_course,
    )
    create_folder_btn = ft.Button(
        "Create draft",
        icon=ft.Icons.ADD,
        height=46,
        disabled=not can_create_course,
        style=_filled_style(INK_BLACK, HOVER_INK),
    )
    folder_cards_col = ft.Column(spacing=8, tight=True)

    # ---------------------------------------------------------- section 2 controls
    active_folder_text = ft.Text(
        "Create or select a course before adding questions.",
        size=12,
        color=MUTED_BLACK,
        expand=True,
    )
    active_folder_icon = ft.Icon(ft.Icons.INFO_OUTLINE, size=16, color=MUTED_BLACK)
    active_folder_banner = ft.Container(
        content=ft.Row(
            [active_folder_icon, active_folder_text],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=FIELD_BEIGE,
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        border_radius=10,
        border=ft.Border.all(1, SUBTLE_BORDER),
    )

    question_limit_text = ft.Text(
        f"0 / {MAX_QUESTIONS_PER_FOLDER} questions",
        size=12,
        weight=ft.FontWeight.BOLD,
        color=INK_BLACK,
    )
    question_limit_bar = ft.ProgressBar(
        value=0,
        color=INK_BLACK,
        bgcolor=SUBTLE_BORDER,
        bar_height=6,
        border_radius=3,
        width=140,
    )
    question_limit_badge = ft.Column(
        [question_limit_text, question_limit_bar],
        horizontal_alignment=ft.CrossAxisAlignment.END,
        spacing=6,
        tight=True,
    )
    limit_note = ft.Text("", size=12, color=WARN_FG, visible=False)

    target_folder_select = _styled_dropdown(label="Target course")
    tunnel_count_select = _styled_dropdown(
        label="Number of tunnels",
        value="3",
        options=[
            ft.dropdown.Option(
                "2", "2 tunnels (A-B)", style=ft.ButtonStyle(color=INK_BLACK)
            ),
            ft.dropdown.Option(
                "3", "3 tunnels (A-C)", style=ft.ButtonStyle(color=INK_BLACK)
            ),
            ft.dropdown.Option(
                "4", "4 tunnels (A-D)", style=ft.ButtonStyle(color=INK_BLACK)
            ),
        ],
    )
    question_prompt_input = _styled_field(
        label="Question prompt",
        hint_text="Enter the question for the runner...",
        multiline=True,
        min_lines=2,
        max_lines=4,
    )
    tunnel_text_fields: list[ft.TextField] = []
    tunnel_inputs_grid = ft.ResponsiveRow(spacing=10, run_spacing=10)
    correct_tunnel_select = _styled_dropdown(
        label="Correct tunnel",
        value="0",
    )
    save_question_btn = ft.Button(
        "Save question",
        icon=ft.Icons.SAVE_OUTLINED,
        height=46,
        expand=True,
        style=_filled_style(INK_BLACK, HOVER_INK),
    )
    clear_question_btn = ft.OutlinedButton(
        "Clear",
        icon=ft.Icons.BACKSPACE_OUTLINED,
        height=46,
        style=_outline_style(),
    )

    status_icon = ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=18, color=OK_FG)
    status_msg = ft.Text("", size=13, weight=ft.FontWeight.W_600, expand=True)
    status_box = ft.Container(
        content=ft.Row(
            [status_icon, status_msg],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        border_radius=12,
        visible=False,
    )

    questions_title = ft.Text(
        "Select a course to view its questions.", size=12, color=MUTED_BLACK
    )
    questions_list_col = ft.Column(spacing=8, tight=True)

    # ------------------------------------------------------------------ helpers
    def safe_update(control: ft.Control):
        try:
            control.page
        except RuntimeError:
            return
        control.update()

    def set_status(msg: str, is_error: bool = False):
        status_msg.value = msg
        status_box.visible = bool(msg)
        if is_error:
            status_box.bgcolor = ERROR_BG
            status_box.border = ft.Border.all(1.5, ERROR_FG)
            status_msg.color = ERROR_FG
            status_icon.icon = ft.Icons.ERROR_OUTLINE
            status_icon.color = ERROR_FG
        else:
            status_box.bgcolor = OK_BG
            status_box.border = ft.Border.all(1.5, OK_FG)
            status_msg.color = OK_FG
            status_icon.icon = ft.Icons.CHECK_CIRCLE_OUTLINE
            status_icon.color = OK_FG

    def rebuild_tunnel_inputs(e=None):
        count = min(4, max(2, int(tunnel_count_select.value or 3)))
        prev_values = [tf.value or "" for tf in tunnel_text_fields]
        prev_correct = int(correct_tunnel_select.value or 0)

        tunnel_text_fields.clear()
        tunnel_inputs_grid.controls.clear()
        correct_tunnel_select.options = []

        for i in range(count):
            letter = LETTERS[i] if i < len(LETTERS) else str(i + 1)
            tf = _styled_field(
                label=f"Tunnel {letter}",
                hint_text=f"Choice for Tunnel {letter}",
                value=prev_values[i] if i < len(prev_values) else "",
            )
            tunnel_text_fields.append(tf)
            tunnel_inputs_grid.controls.append(
                ft.Container(content=tf, col={"xs": 12, "sm": 6})
            )
            correct_tunnel_select.options.append(
                ft.dropdown.Option(
                    str(i),
                    f"Tunnel {letter}",
                    style=ft.ButtonStyle(color=INK_BLACK),
                )
            )

        correct_tunnel_select.value = str(min(prev_correct, count - 1))
        safe_update(tunnel_inputs_grid)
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

        folder_count_label.value = (
            f"{len(course_list)} {'course' if len(course_list) == 1 else 'courses'}"
        )

        target_folder_select.options = []
        if not course_list:
            target_folder_select.options.append(
                ft.dropdown.Option(
                    "",
                    "Create a course first...",
                    style=ft.ButtonStyle(color=INK_BLACK),
                )
            )
            target_folder_select.disabled = True
            target_folder_select.value = ""
        else:
            target_folder_select.disabled = False
            for c in course_list:
                q_preview = fetch_questions(c["id"])
                target_folder_select.options.append(
                    ft.dropdown.Option(
                        c["id"],
                        f"{c['title']} ({len(q_preview)} Qs, {str(c.get('status', 'DRAFT')).title()})",
                        style=ft.ButtonStyle(color=INK_BLACK),
                    )
                )
            target_folder_select.value = selected_folder_id["value"] or ""

        folder_cards_col.controls.clear()
        if not course_list:
            folder_cards_col.controls.append(
                ft.Text(
                    "No courses yet. Name a course above and select Create draft to start.",
                    size=12,
                    color=MUTED_BLACK,
                )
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
                        safe_update(status_box)
                        return
                    set_status(f'Approved and published "{course_obj.get("title")}".')
                    refresh_studio()
                    safe_update(root_container)

                row_items = [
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
                                c.get("title", "Course"),
                                size=14,
                                weight=ft.FontWeight.BOLD,
                                color=CARD_WHITE if is_sel else INK_BLACK,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(
                                f"{q_len} / {MAX_QUESTIONS_PER_FOLDER} questions",
                                size=11,
                                color=SELECTED_MUTED if is_sel else MUTED_BLACK,
                            ),
                        ],
                        spacing=2,
                        tight=True,
                        expand=True,
                    ),
                    _status_pill(c.get("status", "DRAFT")),
                ]

                if (
                    not is_pub
                    and can_approve_course
                    and c.get("owner_id") != actor.get("id")
                ):
                    row_items.append(
                        ft.Button(
                            "Approve",
                            icon=ft.Icons.CHECK,
                            height=34,
                            style=_filled_style(MOSS, MOSS_HOVER),
                            on_click=on_approve_course,
                        )
                    )

                folder_cards_col.controls.append(
                    ft.Container(
                        content=ft.Row(
                            row_items,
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
                        on_click=on_select_course,
                    )
                )

        q_list = fetch_questions(active_course["id"]) if active_course else []
        at_limit = (active_course is None) or (
            len(q_list) >= MAX_QUESTIONS_PER_FOLDER
        )

        question_limit_text.value = (
            f"{len(q_list)} / {MAX_QUESTIONS_PER_FOLDER} questions"
        )
        question_limit_bar.value = min(1.0, len(q_list) / MAX_QUESTIONS_PER_FOLDER)

        if active_course:
            active_folder_text.value = (
                f"Adding to \"{active_course.get('title')}\" "
                f"({str(active_course.get('status', 'DRAFT')).title()})"
            )
            active_folder_icon.icon = ft.Icons.FOLDER_OPEN
        else:
            active_folder_text.value = (
                "Create or select a course before adding questions."
            )
            active_folder_icon.icon = ft.Icons.INFO_OUTLINE

        limit_note.visible = (
            bool(active_course) and len(q_list) >= MAX_QUESTIONS_PER_FOLDER
        )
        limit_note.value = (
            f"This course has reached the {MAX_QUESTIONS_PER_FOLDER}-question limit. "
            "Remove a question or choose another course."
        )
        save_question_btn.disabled = at_limit or not can_create_question

        questions_list_col.controls.clear()
        if not active_course:
            questions_title.value = "Select a course to view its questions."
            questions_list_col.controls.append(
                ft.Text("No course selected.", size=12, color=MUTED_BLACK)
            )
        elif not q_list:
            questions_title.value = f"{active_course.get('title')}"
            questions_list_col.controls.append(
                ft.Text(
                    "No questions yet. Fill out the form and select Save question.",
                    size=12,
                    color=MUTED_BLACK,
                )
            )
        else:
            questions_title.value = f"{active_course.get('title')}"
            for idx, q in enumerate(q_list):
                opts = q.get("options") or []
                c_idx = q.get("correct_index")
                letter = (
                    LETTERS[c_idx]
                    if isinstance(c_idx, int) and 0 <= c_idx < len(LETTERS)
                    else "?"
                )
                meta = f"{len(opts)} tunnels"
                if c_idx is not None:
                    meta += f", correct: Tunnel {letter}"

                row_controls = [
                    ft.Container(
                        content=ft.Text(
                            f"Q{idx + 1}",
                            size=11,
                            weight=ft.FontWeight.BOLD,
                            color=CARD_WHITE,
                        ),
                        bgcolor=INK_BLACK,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                        border_radius=8,
                    ),
                    ft.Column(
                        [
                            ft.Text(
                                q.get("prompt", ""),
                                size=13,
                                weight=ft.FontWeight.W_600,
                                color=INK_BLACK,
                                max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(meta, size=11, color=MUTED_BLACK),
                        ],
                        spacing=2,
                        tight=True,
                        expand=True,
                    ),
                ]

                if can_delete_question and active_course.get("status") == "DRAFT":

                    def on_remove_q(e, q_id=q["id"], q_num=idx + 1):
                        try:
                            questions.delete_question(conn, token, q_id)
                        except AppError as exc:
                            set_status(str(exc), is_error=True)
                            safe_update(status_box)
                            return
                        set_status(f"Removed Q{q_num}.")
                        refresh_studio()
                        safe_update(root_container)

                    row_controls.append(
                        ft.TextButton(
                            "Remove",
                            icon=ft.Icons.DELETE_OUTLINE,
                            style=ft.ButtonStyle(color=ERROR_FG, icon_color=ERROR_FG),
                            on_click=on_remove_q,
                        )
                    )

                questions_list_col.controls.append(
                    ft.Container(
                        content=ft.Row(
                            row_controls,
                            spacing=12,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=FIELD_BEIGE,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                        border_radius=12,
                        border=ft.Border.all(1, SUBTLE_BORDER),
                    )
                )

    # ----------------------------------------------------------------- handlers
    def handle_create_folder(e):
        title = (new_folder_title.value or "").strip()
        if not title:
            set_status("Enter a course name.", is_error=True)
            safe_update(status_box)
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
            safe_update(status_box)
            return

        selected_folder_id["value"] = created["id"]
        app_state["activeFolderId"] = created["id"]
        app_state["activeQuizId"] = created["id"]
        new_folder_title.value = ""
        new_folder_notes.value = ""
        set_status(
            f'Created draft course "{title}". Now add up to {MAX_QUESTIONS_PER_FOLDER} questions.'
        )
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
        for tf in tunnel_text_fields:
            tf.value = ""
        correct_tunnel_select.value = "0"
        set_status("", is_error=False)
        safe_update(root_container)

    def handle_save_question(e):
        course_id = selected_folder_id["value"]
        if not course_id:
            set_status("Create or select a course first.", is_error=True)
            safe_update(status_box)
            return

        prompt = (question_prompt_input.value or "").strip()
        options = [(tf.value or "").strip() for tf in tunnel_text_fields]
        correct_idx = int(correct_tunnel_select.value or 0)

        if not prompt or not options or any(not opt for opt in options):
            set_status(
                "Fill out the question prompt and every tunnel choice.", is_error=True
            )
            safe_update(status_box)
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
            safe_update(status_box)
            return

        question_prompt_input.value = ""
        for tf in tunnel_text_fields:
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
    create_folder_btn.on_click = handle_create_folder

    rebuild_tunnel_inputs()
    refresh_studio()

    # ------------------------------------------------------------------- layout
    courses_card = _section_card(
        "1. Courses",
        ft.Text(
            "Create a draft course first, then select it to add questions.",
            size=12,
            color=MUTED_BLACK,
        ),
        [
            new_folder_title,
            new_folder_notes,
            ft.Row([create_folder_btn], alignment=ft.MainAxisAlignment.END),
            ft.Divider(height=1, color=SUBTLE_BORDER),
            folder_cards_col,
        ],
        trailing=folder_count_label,
    )

    tunnel_settings_row = ft.ResponsiveRow(
        [
            ft.Container(
                content=ft.Column(
                    [tunnel_count_select],
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    tight=True,
                ),
                col={"xs": 12, "sm": 6},
            ),
            ft.Container(
                content=ft.Column(
                    [correct_tunnel_select],
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    tight=True,
                ),
                col={"xs": 12, "sm": 6},
            ),
        ],
        spacing=10,
        run_spacing=10,
    )

    question_card = _section_card(
        "2. Add a question",
        active_folder_banner,
        [
            target_folder_select,
            question_prompt_input,
            tunnel_settings_row,
            tunnel_inputs_grid,
            limit_note,
            status_box,
            ft.Row([save_question_btn, clear_question_btn], spacing=10),
        ],
        trailing=question_limit_badge,
    )

    list_card = _section_card(
        "Questions in this course",
        questions_title,
        [questions_list_col],
    )

    workspace_grid = ft.ResponsiveRow(
        [
            ft.Container(
                content=ft.Column(
                    [courses_card, list_card],
                    spacing=20,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    tight=True,
                ),
                col={"xs": 12, "lg": 5},
            ),
            ft.Container(
                content=question_card,
                col={"xs": 12, "lg": 7},
            ),
        ],
        vertical_alignment=ft.CrossAxisAlignment.START,
        spacing=20,
        run_spacing=20,
    )

    body_col = ft.Column(
        [
            header_section,
            ft.Divider(height=1, color=SUBTLE_BORDER),
            workspace_grid,
        ],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        spacing=18,
        tight=True,
    )

    shell = ft.Column(
        [
            ft.ResponsiveRow(
                [
                    ft.Container(
                        content=body_col,
                        col={"xs": 12, "sm": 11, "md": 11, "lg": 11, "xl": 10, "xxl": 10},
                        padding=ft.Padding.only(bottom=16),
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
    return root_container