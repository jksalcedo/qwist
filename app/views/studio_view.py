from datetime import datetime
import flet as ft
import store

MAX_QUESTIONS_PER_FOLDER = 30
LETTERS = ["A", "B", "C", "D"]
STUDIO_ALLOWED_ROLES = {"Teacher", "Admin"}


def build_studio_view(app_state: dict, navigate):
    actor = store.get_current_user(app_state)
    if not actor:
        navigate("login")
        return ft.Container()

    if actor.get("role") not in STUDIO_ALLOWED_ROLES:
        store.record_audit(
            app_state,
            "STUDIO_ACCESS",
            "studio_view",
            "DENY",
            f"{actor.get('name')} ({actor.get('role')}) tried to open Quiz Studio (Teacher/Admin only)",
        )
        navigate("menu")
        return ft.Container()

    if not isinstance(app_state.get("folders"), list):
        app_state["folders"] = [
            {
                "id": q.get("id"),
                "title": q.get("title"),
                "status": q.get("status", "DRAFT"),
                "questions": list((q.get("questions") or [])[:MAX_QUESTIONS_PER_FOLDER]),
            }
            for q in (app_state.get("quizzes") or [])
        ]

    selected_folder_id = {
        "value": app_state.get("activeFolderId")
        or app_state.get("activeQuizId")
        or (app_state["folders"][0]["id"] if app_state["folders"] else None)
    }

    actor_dot = ft.Container(
        width=10,
        height=10,
        border_radius=5,
        bgcolor=actor.get("dinoColor", "#10b981"),
    )
    actor_pill = ft.Container(
        content=ft.Row(
            [
                actor_dot,
                ft.Text(
                    f"{actor.get('name')} • {actor.get('role')}",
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

    folder_count_label = ft.Text("0 Folders", size=12, weight=ft.FontWeight.W_600, color="#6b5344")
    new_folder_title = ft.TextField(
        label="New Folder Name",
        hint_text="e.g., Operating Systems",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    new_folder_status = ft.Dropdown(
        label="Status",
        value="DRAFT",
        bgcolor="#ffffff",
        color="#1a1614",
        width=150,
        options=[
            ft.dropdown.Option("DRAFT", "DRAFT"),
            ft.dropdown.Option("PUBLISHED", "PUBLISHED"),
        ],
    )
    folder_cards_col = ft.Column(spacing=8, tight=True)

    active_folder_banner = ft.Text("No folder selected yet.", size=12, color="#6b5344")
    question_limit_badge = ft.Container(
        content=ft.Text("0 / 30 Questions", size=12, weight=ft.FontWeight.BOLD, color="#1a1614"),
        bgcolor="#ffffff",
        padding=ft.Padding.symmetric(horizontal=12, vertical=4),
        border_radius=14,
        border=ft.Border.all(1.5, "#1a1614"),
    )

    target_folder_select = ft.Dropdown(
        label="Target Folder",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )
    tunnel_count_select = ft.Dropdown(
        label="Number of Tunnels",
        value="3",
        bgcolor="#ffffff",
        color="#1a1614",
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
        if getattr(control, "page", None) is not None:
            control.update()

    def can_edit_quiz() -> bool:
        return (
            store.has_perm(app_state, "quiz:write")
            or store.has_perm(app_state, "quiz:create")
            or actor.get("role") in STUDIO_ALLOWED_ROLES
        )

    def set_status(msg: str, is_error: bool = False):
        status_msg.value = msg
        status_msg.color = "#dc2626" if is_error else "#047857"
        status_msg.visible = bool(msg)

    def get_selected_folder() -> dict | None:
        for f in app_state.get("folders") or []:
            if f.get("id") == selected_folder_id["value"]:
                return f
        return None

    def sync_folders_to_quizzes(folder: dict | None = None):
        synced_quizzes = []
        for f in app_state.get("folders") or []:
            qs = []
            for q in f.get("questions") or []:
                opts = list(q.get("options") or q.get("tunnels") or [])
                c_idx = q.get("correctIndex", q.get("correct", 0))
                qs.append(
                    {
                        "id": q.get("id"),
                        "prompt": q.get("prompt", ""),
                        "options": opts,
                        "tunnels": opts,
                        "correctIndex": c_idx,
                        "correct": c_idx,
                    }
                )
            synced_quizzes.append(
                {
                    "id": f.get("id"),
                    "title": f.get("title"),
                    "status": f.get("status", "DRAFT"),
                    "questions": qs,
                }
            )
        app_state["quizzes"] = synced_quizzes
        if folder:
            app_state["activeFolderId"] = folder.get("id")
            app_state["activeQuizId"] = folder.get("id")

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
        folders = app_state.get("folders") or []
        if not selected_folder_id["value"] and folders:
            selected_folder_id["value"] = folders[0]["id"]

        folder_count_label.value = f"{len(folders)} {'Folder' if len(folders) == 1 else 'Folders'}"

        # Folder dropdown
        target_folder_select.options = []
        if not folders:
            target_folder_select.options.append(ft.dropdown.Option("", "Create a folder first..."))
            target_folder_select.disabled = True
            target_folder_select.value = ""
        else:
            target_folder_select.disabled = False
            for f in folders:
                q_len = len(f.get("questions") or [])
                target_folder_select.options.append(
                    ft.dropdown.Option(f["id"], f"{f['title']} ({q_len}/{MAX_QUESTIONS_PER_FOLDER})")
                )
            target_folder_select.value = selected_folder_id["value"]

        # Folder cards
        folder_cards_col.controls.clear()
        if not folders:
            folder_cards_col.controls.append(
                ft.Text("No folders yet. Create one above to start adding questions.", size=12, color="#6b5344")
            )
        else:
            for f in folders:
                f_id = f["id"]
                is_sel = f_id == selected_folder_id["value"]
                is_pub = f.get("status") == "PUBLISHED"
                q_len = len(f.get("questions") or [])

                def on_select_folder(e, target_id=f_id):
                    selected_folder_id["value"] = target_id
                    chosen = get_selected_folder()
                    if chosen:
                        sync_folders_to_quizzes(chosen)
                        store.save_state(app_state)
                    refresh_studio()
                    safe_update(root_container)

                def on_approve_folder(e, folder_obj=f):
                    if not store.has_perm(app_state, "quiz:approve"):
                        set_status("Only Admin can approve DRAFT folders.", is_error=True)
                        safe_update(status_msg)
                        return
                    folder_obj["status"] = "PUBLISHED"
                    sync_folders_to_quizzes(folder_obj)
                    store.record_audit(
                        app_state,
                        "QUIZ_APPROVE",
                        folder_obj.get("title", "Folder"),
                        "ALLOW",
                        f"Published folder \"{folder_obj.get('title')}\"",
                    )
                    store.save_state(app_state)
                    set_status(f"Approved and published \"{folder_obj.get('title')}\".")
                    refresh_studio()
                    safe_update(root_container)

                row_items = [
                    ft.Column(
                        [
                            ft.Text(
                                f.get("title", "Folder"),
                                size=14,
                                weight=ft.FontWeight.BOLD,
                                color="#ffffff" if is_sel else "#1a1614",
                            ),
                            ft.Text(
                                f"{q_len} / {MAX_QUESTIONS_PER_FOLDER} questions • {f.get('status', 'DRAFT')}",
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

                if not is_pub and store.has_perm(app_state, "quiz:approve"):
                    row_items.append(
                        ft.Button(
                            "Approve",
                            bgcolor="#059669",
                            color="#ffffff",
                            on_click=on_approve_folder,
                        )
                    )

                folder_cards_col.controls.append(
                    ft.Container(
                        content=ft.Row(row_items, alignment=ft.MainAxisAlignment.SPACE_BETWEEN, spacing=8),
                        bgcolor="#18181b" if is_sel else "#ffffff",
                        padding=12,
                        border_radius=14,
                        border=ft.Border.all(2, "#1a1614"),
                        on_click=on_select_folder,
                    )
                )

        active_folder = get_selected_folder()
        q_list = active_folder.get("questions") if active_folder and isinstance(active_folder.get("questions"), list) else []
        at_limit = (active_folder is None) or (len(q_list) >= MAX_QUESTIONS_PER_FOLDER)

        question_limit_badge.content.value = f"{len(q_list)} / {MAX_QUESTIONS_PER_FOLDER} Questions"
        active_folder_banner.value = (
            f"Adding to folder: \"{active_folder.get('title')}\""
            if active_folder
            else "Create or select a folder before adding questions."
        )
        save_question_btn.disabled = at_limit

        questions_list_col.controls.clear()
        if not active_folder:
            questions_list_col.controls.append(
                ft.Text("Select a folder to view its questions.", size=12, color="#6b5344")
            )
        elif not q_list:
            questions_list_col.controls.append(
                ft.Text(f"No questions in \"{active_folder.get('title')}\" yet.", size=12, color="#6b5344")
            )
        else:
            for idx, q in enumerate(q_list):
                opts = q.get("options") or q.get("tunnels") or []
                c_idx = q.get("correctIndex", q.get("correct", 0))
                letter = LETTERS[c_idx] if 0 <= c_idx < len(LETTERS) else "A"

                def on_remove_q(e, q_idx=idx, f_obj=active_folder):
                    f_obj["questions"].pop(q_idx)
                    sync_folders_to_quizzes(f_obj)
                    store.record_audit(
                        app_state,
                        "QUESTION_DELETE",
                        f_obj.get("title", "Folder"),
                        "ALLOW",
                        f"Removed Q{q_idx + 1}",
                    )
                    store.save_state(app_state)
                    refresh_studio()
                    safe_update(root_container)

                questions_list_col.controls.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Text(
                                    f"Q{idx + 1}: {q.get('prompt', '')} ({len(opts)} tunnels • Correct: Tunnel {letter})",
                                    size=12,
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
                        bgcolor="#ffffff",
                        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                        border_radius=12,
                        border=ft.Border.all(1, "#d4d4d8"),
                    )
                )

    def handle_create_folder(e):
        title = (new_folder_title.value or "").strip()
        if not title:
            set_status("Please enter a folder name.", is_error=True)
            safe_update(status_msg)
            return

        if not can_edit_quiz():
            store.record_audit(
                app_state,
                "FOLDER_CREATE",
                title,
                "DENY",
                f"{actor.get('role')} lacks quiz write permission",
            )
            set_status(f"Access denied: {actor.get('name')} ({actor.get('role')}) lacks permission.", is_error=True)
            safe_update(status_msg)
            return

        folder = {
            "id": f"folder_{int(datetime.now().timestamp() * 1000)}",
            "title": title,
            "status": new_folder_status.value or "DRAFT",
            "questions": [],
        }
        app_state.setdefault("folders", []).append(folder)
        selected_folder_id["value"] = folder["id"]
        sync_folders_to_quizzes(folder)
        store.record_audit(app_state, "FOLDER_CREATE", title, "ALLOW", f"Created folder \"{title}\"")
        store.save_state(app_state)

        new_folder_title.value = ""
        set_status(f"Created folder \"{title}\". Now add up to {MAX_QUESTIONS_PER_FOLDER} questions.")
        refresh_studio()
        safe_update(root_container)

    def handle_target_folder_change(e):
        selected_folder_id["value"] = target_folder_select.value or None
        folder = get_selected_folder()
        if folder:
            sync_folders_to_quizzes(folder)
            store.save_state(app_state)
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
        folder = get_selected_folder()
        if not folder:
            set_status("Please create or select a folder first.", is_error=True)
            safe_update(status_msg)
            return

        if not can_edit_quiz():
            store.record_audit(
                app_state,
                "QUESTION_ADD",
                folder.get("title", "Folder"),
                "DENY",
                f"{actor.get('role')} lacks quiz write permission",
            )
            set_status(f"Access denied: {actor.get('name')} ({actor.get('role')}) lacks permission.", is_error=True)
            safe_update(status_msg)
            return

        q_list = folder.setdefault("questions", [])
        if len(q_list) >= MAX_QUESTIONS_PER_FOLDER:
            set_status(
                f"Maximum of {MAX_QUESTIONS_PER_FOLDER} questions reached for \"{folder.get('title')}\".",
                is_error=True,
            )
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

        q_list.append(
            {
                "id": f"q_{int(datetime.now().timestamp() * 1000)}",
                "prompt": prompt,
                "options": options,
                "tunnels": options,
                "correctIndex": correct_idx,
                "correct": correct_idx,
            }
        )
        sync_folders_to_quizzes(folder)
        store.record_audit(
            app_state,
            "QUESTION_ADD",
            folder.get("title", "Folder"),
            "ALLOW",
            f"Added question to \"{folder.get('title')}\"",
        )
        store.save_state(app_state)

        question_prompt_input.value = ""
        for tf in tunnel_inputs_col.controls:
            if isinstance(tf, ft.TextField):
                tf.value = ""
        correct_tunnel_select.value = "0"

        set_status(f"Saved question ({len(q_list)}/{MAX_QUESTIONS_PER_FOLDER}) to \"{folder.get('title')}\".")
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
            # Top nav bar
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
            # Step 1: Quiz Folders
            ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text("1. Quiz Folders", size=18, weight=ft.FontWeight.BOLD, color="#1a1614"),
                                        ft.Text(
                                            "Create a folder first, then select it to add up to 30 questions.",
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
                                new_folder_status,
                                ft.Button(
                                    "+ Create Folder",
                                    bgcolor="#18181b",
                                    color="#ffffff",
                                    height=48,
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
            # Step 2: Add Question to Folder
            ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text("2. Add Question to Folder", size=18, weight=ft.FontWeight.BOLD, color="#1a1614"),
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
            # Questions in Selected Folder
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Questions in Selected Folder", size=16, weight=ft.FontWeight.BOLD, color="#1a1614"),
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
        bgcolor="#f2b082",
        expand=True,
        padding=20,
        alignment=ft.Alignment.TOP_CENTER,
    )
    return root_container