import asyncio
import math
import secrets
import flet as ft
import flet.canvas as cv
import store

LETTERS = ["A", "B", "C", "D", "E"]
TRAP_TYPES = [
    "SPIKES",
    "FLAME",
    "BOULDER",
    "LAVA",
    "ACID",
    "SHOCK",
    "SAW",
    "FREEZE",
    "CRUSH",
    "DARTS",
]
TRAP_LABELS = {
    "SPIKES": "Impaled by Iron Spike Trap",
    "FLAME": "Incinerated by Cavern Flamethrower",
    "BOULDER": "Crushed by Rolling Boulder",
    "LAVA": "Melted in Molten Lava Pit",
    "ACID": "Dissolved in Toxic Acid Chamber",
    "SHOCK": "Electrocuted by High-Voltage Coil",
    "SAW": "Sliced by Pendulum Guillotine Blade",
    "FREEZE": "Frozen & Shattered by Cryo Vent",
    "CRUSH": "Buried by Ceiling Cave-In",
    "DARTS": "Pierced by Poison Dart Volley",
}


def build_game_view(page: ft.Page, app_state: dict, navigate):
    current_user = store.get_current_user(app_state)
    if not current_user:
        navigate("login")
        return ft.Container()

    active_quiz = store.get_active_quiz(app_state)
    questions = active_quiz.get("questions") or []
    seed = 1337 + secrets.randbelow(99999 - 1337 + 1)
    mounted = False

    run_state = {
        "score": 0,
        "hearts": 3,
        "stage_idx": 0,
        "total_questions": len(questions),
        "trap_deaths": 0,
        "finished": False,
        "running": True,
        "status_msg": "Jump (Up / W / Space) • Slide (Down / S)",
        "status_kind": "info",
    }

    dino = {
        "world_x": 150.0,
        "y": 320.0,
        "vy": 0.0,
        "jumps_used": 0,
        "max_jumps": 2,
        "sliding": False,
        "slide_timer": 0.0,
        "run_phase": 0.0,
        "mode": "RUNNING",  # RUNNING | IN_TUNNEL | DYING | FINISHED
        "active_q_idx": 0,
        "tunnel_progress": 0.0,
        "selected_tunnel": -1,
        "hazard_triggered": False,
        "death_type": None,
        "death_timer": 0.0,
        "finish_timer": 0.0,
    }

    canvas_width = {"w": max(640.0, float(page.width or 960))}
    canvas_height = {"h": max(420.0, float(page.height or 600))}

    def leave_view(target: str):
        run_state["running"] = False
        navigate(target)

    def hash1(n: float) -> float:
        x = math.sin(n * 127.1 + seed * 0.13) * 43758.5453123
        return x - math.floor(x)

    def value_noise_1d(x: float) -> float:
        i = math.floor(x)
        f = x - i
        u = f * f * (3.0 - 2.0 * f)
        return hash1(i) * (1.0 - u) + hash1(i + 1) * u

    def fbm_1d(x: float) -> float:
        return (
            (value_noise_1d(x) - 0.5) * 1.0
            + (value_noise_1d(x * 2.13 + 19.7) - 0.5) * 0.5
            + (value_noise_1d(x * 4.41 + 43.2) - 0.5) * 0.25
        )

    def get_floor_y(wx: float) -> float:
        base = round(canvas_height["h"] * 0.85)
        mound = fbm_1d(wx * 0.0024) * 70.0
        hill = max(0.0, value_noise_1d(wx * 0.0014 + 12.5) - 0.56) * 130.0
        return base + mound - hill

    def get_ceil_y(wx: float) -> float:
        base = max(135.0, round(canvas_height["h"] * 0.22))
        roof = fbm_1d(wx * 0.0022 + 31.8) * 45.0
        return base + roof

    # HUD controls
    actor_dot = ft.Container(
        width=10,
        height=10,
        border_radius=5,
        bgcolor=current_user.get("dinoColor", "#10b981"),
    )
    actor_text = ft.Text(
        f"{current_user.get('name')} • {current_user.get('role')}",
        size=12,
        weight=ft.FontWeight.W_600,
        color="#1a1614",
    )
    hearts_text = ft.Text("❤️❤️❤️", size=13)
    score_text = ft.Text("0 pts", size=13, weight=ft.FontWeight.BOLD, color="#1a1614")
    quiz_meta_text = ft.Text(
        f"{active_quiz.get('title', 'Course')} • Q1 of {max(1, len(questions))}",
        size=11,
        color="#6b5344",
    )
    question_text = ft.Text(
        questions[0]["prompt"] if questions else "No questions in this course.",
        size=16,
        weight=ft.FontWeight.BOLD,
        color="#1a1614",
        text_align=ft.TextAlign.CENTER,
    )
    toast_text = ft.Text(
        run_state["status_msg"],
        size=12,
        weight=ft.FontWeight.W_500,
        color="#fbf6ee",
        text_align=ft.TextAlign.CENTER,
    )
    toast_pill = ft.Container(
        content=toast_text,
        bgcolor="#29221e",
        padding=ft.Padding.symmetric(horizontal=16, vertical=8),
        border_radius=20,
        border=ft.Border.all(2, "#1a1614"),
    )

    tunnel_buttons_row = ft.Row(wrap=True, spacing=8, run_spacing=8, alignment=ft.MainAxisAlignment.CENTER)

    # Results modal overlay
    res_course_label = ft.Text("COURSE COMPLETE", size=10, weight=ft.FontWeight.BOLD, color="#6b5344")
    res_subtitle = ft.Text("", size=12, color="#6b5344")
    res_score = ft.Text("0 pts", size=18, weight=ft.FontWeight.BOLD, color="#1a1614")
    res_questions = ft.Text("0 / 0", size=18, weight=ft.FontWeight.BOLD, color="#1a1614")
    res_best = ft.Text("0 pts", size=18, weight=ft.FontWeight.BOLD, color="#1a1614")

    results_modal = ft.Container(
        content=ft.Container(
            content=ft.Column(
                [
                    res_course_label,
                    ft.Text("Finished!", size=28, weight=ft.FontWeight.BOLD, color="#1a1614"),
                    res_subtitle,
                    ft.Row(
                        [
                            ft.Container(
                                content=ft.Column([ft.Text("Score", size=11, color="#6b5344"), res_score], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
                                bgcolor="#ffffff",
                                padding=12,
                                border_radius=14,
                                expand=True,
                            ),
                            ft.Container(
                                content=ft.Column([ft.Text("Questions", size=11, color="#6b5344"), res_questions], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
                                bgcolor="#ffffff",
                                padding=12,
                                border_radius=14,
                                expand=True,
                            ),
                            ft.Container(
                                content=ft.Column([ft.Text("Best Score", size=11, color="#6b5344"), res_best], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
                                bgcolor="#ffffff",
                                padding=12,
                                border_radius=14,
                                expand=True,
                            ),
                        ],
                        spacing=8,
                    ),
                    ft.Row(
                        [
                            ft.Button(
                                "Play Again",
                                bgcolor="#18181b",
                                color="#ffffff",
                                expand=True,
                                on_click=lambda e: reset_run(),
                            ),
                            ft.OutlinedButton(
                                "Back to Menu",
                                expand=True,
                                on_click=lambda e: leave_view("menu"),
                            ),
                        ],
                        spacing=10,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=14,
                tight=True,
            ),
            width=440,
            padding=24,
            bgcolor="#fbf6ee",
            border_radius=24,
            border=ft.Border.all(2.5, "#1a1614"),
        ),
        visible=False,
        bgcolor="#66000000",
        expand=True,
        alignment=ft.Alignment.CENTER,
    )

    game_canvas = cv.Canvas(shapes=[], expand=True)

    def set_toast(msg: str, kind: str = "info"):
        run_state["status_msg"] = msg
        run_state["status_kind"] = kind
        toast_text.value = msg
        if kind == "err":
            toast_pill.bgcolor = "#dc2626"
            toast_text.color = "#ffffff"
        elif kind == "ok":
            toast_pill.bgcolor = "#059669"
            toast_text.color = "#ffffff"
        else:
            toast_pill.bgcolor = "#29221e"
            toast_text.color = "#fbf6ee"

    def refresh_hud():
        hearts_text.value = ("❤️" * run_state["hearts"]) + ("🖤" * (3 - run_state["hearts"]))
        score_text.value = f"{run_state['score']} pts"
        q_num = min(run_state["stage_idx"] + 1, max(1, run_state["total_questions"]))
        quiz_meta_text.value = (
            f"{active_quiz.get('title', 'Course')} • "
            f"Question {q_num} of {run_state['total_questions']}"
        )
        if run_state["total_questions"] > 0 and run_state["stage_idx"] < run_state["total_questions"]:
            question_text.value = questions[run_state["stage_idx"]].get("prompt", "")
        else:
            question_text.value = "Run complete!"

    def choose_tunnel(tunnel_idx: int):
        if dino["mode"] != "RUNNING" or run_state["finished"]:
            return
        if not store.has_perm(app_state, "quiz:play"):
            store.record_audit(
                app_state,
                "TUNNEL_ENTER",
                active_quiz.get("title", "Quiz"),
                "DENY",
                f"{current_user.get('role')} lacks quiz:play",
            )
            set_toast(f"{current_user.get('role')} lacks quiz:play permission!", "err")
            refresh_hud()
            if mounted:
                page.update()
            return

        if active_quiz.get("status") != "PUBLISHED":
            store.record_audit(
                app_state,
                "TUNNEL_ENTER",
                active_quiz.get("title", "Quiz"),
                "DENY",
                f"Quiz status is {active_quiz.get('status')}",
            )
            set_toast(f"\"{active_quiz.get('title')}\" is {active_quiz.get('status')} — needs Admin approval!", "err")
            refresh_hud()
            if mounted:
                page.update()
            return

        if run_state["stage_idx"] >= run_state["total_questions"]:
            return

        q_obj = questions[run_state["stage_idx"]]
        tunnels = q_obj.get("tunnels") or q_obj.get("options") or []
        correct_idx = q_obj.get("correct", q_obj.get("correctIndex", 0))
        label = tunnels[tunnel_idx] if 0 <= tunnel_idx < len(tunnels) else f"Option {tunnel_idx + 1}"

        dino["selected_tunnel"] = tunnel_idx
        dino["tunnel_progress"] = 0.0

        if tunnel_idx == correct_idx:
            run_state["score"] += 100
            if run_state["score"] > app_state.get("highScore", 0):
                app_state["highScore"] = run_state["score"]
            app_state["lastScore"] = run_state["score"]
            store.record_audit(
                app_state,
                "TUNNEL_CLEAR",
                label,
                "ALLOW",
                f"+100 PTS (Score: {run_state['score']})",
            )
            store.save_state(app_state)
            set_toast(f"Safe tunnel! +100 pts ({label})", "ok")
            run_state["stage_idx"] += 1

            if run_state["stage_idx"] >= run_state["total_questions"]:
                dino["mode"] = "FINISHED"
                run_state["finished"] = True
                store.record_audit(
                    app_state,
                    "QUIZ_COMPLETE",
                    active_quiz.get("title", "Quiz"),
                    "ALLOW",
                    f"Finished all {run_state['total_questions']} questions (Score: {run_state['score']})",
                )
                store.save_state(app_state)
                res_course_label.value = f"{active_quiz.get('title', 'Course')} • Complete"
                res_subtitle.value = (
                    "Flawless run! Zero traps triggered."
                    if run_state["trap_deaths"] == 0
                    else f"Completed with {run_state['trap_deaths']} trap {'incident' if run_state['trap_deaths'] == 1 else 'incidents'}."
                )
                res_score.value = f"{run_state['score']} pts"
                res_questions.value = f"{run_state['total_questions']} / {run_state['total_questions']}"
                res_best.value = f"{app_state.get('highScore', 0)} pts"
                results_modal.visible = True
        else:
            trap_type = secrets.choice(TRAP_TYPES)
            trap_desc = TRAP_LABELS.get(trap_type, "Triggered cavern trap")
            run_state["hearts"] = max(0, run_state["hearts"] - 1)
            run_state["trap_deaths"] += 1
            store.record_audit(
                app_state,
                f"TRAP_{trap_type}",
                label,
                "DENY",
                trap_desc,
            )
            if run_state["hearts"] == 0:
                run_state["hearts"] = 3
                run_state["score"] = 0
            store.save_state(app_state)
            set_toast(f"{trap_desc}!", "err")

        rebuild_tunnel_buttons()
        refresh_hud()
        if mounted:
            page.update()

    def rebuild_tunnel_buttons():
        tunnel_buttons_row.controls.clear()
        if run_state["total_questions"] == 0 or run_state["stage_idx"] >= run_state["total_questions"]:
            return
        q_obj = questions[run_state["stage_idx"]]
        tunnels = q_obj.get("tunnels") or q_obj.get("options") or []
        for idx, label in enumerate(tunnels):
            letter = LETTERS[idx] if idx < len(LETTERS) else str(idx + 1)
            tunnel_buttons_row.controls.append(
                ft.Button(
                    f"{letter}: {label}",
                    bgcolor="#ffffff",
                    color="#1a1614",
                    on_click=lambda e, i=idx: choose_tunnel(i),
                )
            )

    def trigger_jump(e=None):
        if run_state["finished"]:
            return
        if dino["jumps_used"] < dino["max_jumps"]:
            dino["vy"] = -14.5 if dino["jumps_used"] == 0 else -13.0
            dino["jumps_used"] += 1
            dino["sliding"] = False

    def trigger_slide(e=None):
        if run_state["finished"]:
            return
        dino["sliding"] = True
        dino["slide_timer"] = 0.48
        if dino["y"] < get_floor_y(dino["world_x"]):
            dino["vy"] = max(dino["vy"], 9.5)

    def reset_run():
        run_state["score"] = 0
        run_state["hearts"] = 3
        run_state["stage_idx"] = 0
        run_state["trap_deaths"] = 0
        run_state["finished"] = False
        dino["world_x"] = 150.0
        dino["y"] = get_floor_y(150.0)
        dino["vy"] = 0.0
        dino["jumps_used"] = 0
        dino["sliding"] = False
        dino["mode"] = "RUNNING"
        results_modal.visible = False
        set_toast("Jump (Up / W / Space) • Slide (Down / S)", "info")
        rebuild_tunnel_buttons()
        refresh_hud()
        if mounted:
            page.update()

    def render_canvas_shapes():
        w = canvas_width["w"]
        h = canvas_height["h"]
        cam_x = dino["world_x"] - min(max(120.0, w * 0.22), 230.0)
        sx = dino["world_x"] - cam_x
        sy = dino["y"]
        swing = 0.0 if dino["mode"] == "FINISHED" else math.sin(dino["run_phase"]) * 10.0

        ceil_points = []
        floor_points = []
        step = 18.0
        x = -20.0
        while x <= w + 20.0:
            wx = cam_x + x
            ceil_points.append(ft.Offset(x, get_ceil_y(wx)))
            floor_points.append(ft.Offset(x, get_floor_y(wx)))
            x += step

        ceil_poly = [ft.Offset(-20, -40)] + ceil_points + [ft.Offset(w + 20, -40)]
        floor_poly = [ft.Offset(-20, h + 40)] + floor_points + [ft.Offset(w + 20, h + 40)]

        dino_color = current_user.get("dinoColor", "#10b981")
        scarf_color = current_user.get("scarfColor", "#ef4444")
        body_h = 18.0 if dino["sliding"] else 34.0

        game_canvas.shapes = [
            # Cavern backdrop
            cv.Rect(0, 0, w, h, paint=ft.Paint(color="#f2b082")),
            # Ceiling rock
            cv.Path(ceil_poly, paint=ft.Paint(color="#9c6b49")),
            cv.Path(ceil_points, paint=ft.Paint(color="#1a1614", stroke_width=3.5, style=ft.PaintingStyle.STROKE)),
            # Ground rock
            cv.Path(floor_poly, paint=ft.Paint(color="#9c6b49")),
            cv.Path(floor_points, paint=ft.Paint(color="#1a1614", stroke_width=3.5, style=ft.PaintingStyle.STROKE)),
            # Scarf
            cv.Line(sx - 10, sy - 34, sx - 28, sy - 30 + math.sin(dino["run_phase"] * 0.7) * 4, paint=ft.Paint(color=scarf_color, stroke_width=7, stroke_cap=ft.StrokeCap.ROUND)),
            # Legs
            cv.Line(sx - 4, sy - 14, sx - 4 - swing, sy - 2, paint=ft.Paint(color="#1a1614", stroke_width=5)),
            cv.Line(sx + 6, sy - 14, sx + 6 + swing, sy - 2, paint=ft.Paint(color="#1a1614", stroke_width=5)),
            # Tail
            cv.Path(
                [
                    ft.Offset(sx - 10, sy - 20),
                    ft.Offset(sx - 32, sy - 26),
                    ft.Offset(sx - 12, sy - 10),
                ],
                paint=ft.Paint(color=dino_color),
            ),
            # Torso
            cv.Oval(sx - 14, sy - 14 - body_h, 28, body_h, paint=ft.Paint(color=dino_color)),
            cv.Oval(sx - 14, sy - 14 - body_h, 28, body_h, paint=ft.Paint(color="#1a1614", stroke_width=3, style=ft.PaintingStyle.STROKE)),
            # Head
            cv.Rect(sx - 2, sy - 50, 26, 18, border_radius=8, paint=ft.Paint(color=dino_color)),
            cv.Rect(sx - 2, sy - 50, 26, 18, border_radius=8, paint=ft.Paint(color="#1a1614", stroke_width=3, style=ft.PaintingStyle.STROKE)),
            # Eye
            cv.Circle(sx + 13, sy - 42, 4, paint=ft.Paint(color="#ffffff")),
            cv.Circle(sx + 14.5, sy - 42, 1.8, paint=ft.Paint(color="#1a1614")),
        ]

    def on_resize(e):
        if not mounted:
            return
        canvas_width["w"] = max(480.0, float(page.width or 960))
        canvas_height["h"] = max(360.0, float(page.height or 600))
        render_canvas_shapes()
        page.update()

    def on_keyboard(e: ft.KeyboardEvent):
        if not mounted:
            return
        if e.key in ("ArrowUp", "W", "w", " "):
            trigger_jump()
        elif e.key in ("ArrowDown", "S", "s"):
            trigger_slide()

    page.on_resize = on_resize
    page.on_keyboard_event = on_keyboard

    async def game_loop():
        dino["y"] = get_floor_y(dino["world_x"])
        while run_state["running"] and mounted:
            dt = 0.03
            if dino["mode"] != "FINISHED":
                dino["world_x"] += 260.0 * dt
                if dino["slide_timer"] > 0:
                    dino["slide_timer"] = max(0.0, dino["slide_timer"] - dt)
                    if dino["slide_timer"] == 0:
                        dino["sliding"] = False
                dino["vy"] += 38.0 * dt * 60.0 * 0.016
                dino["y"] += dino["vy"] * dt * 60.0
                ground_y = get_floor_y(dino["world_x"])
                if dino["y"] >= ground_y:
                    dino["y"] = ground_y
                    dino["vy"] = 0.0
                    dino["jumps_used"] = 0
                dino["run_phase"] += dt * 15.0
            else:
                dino["y"] = get_floor_y(dino["world_x"])

            render_canvas_shapes()
            if mounted:
                game_canvas.update()
            await asyncio.sleep(dt)

    rebuild_tunnel_buttons()
    refresh_hud()
    render_canvas_shapes()
    mounted = True
    page.run_task(game_loop)

    hud_overlay = ft.Column(
        [
            # Top bar
            ft.Row(
                [
                    ft.Row(
                        [
                            ft.OutlinedButton("<- Menu", on_click=lambda e: leave_view("menu")),
                            ft.Container(
                                content=ft.Row([actor_dot, actor_text], spacing=8, tight=True),
                                bgcolor="#ffffff",
                                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                                border_radius=20,
                                border=ft.Border.all(2, "#1a1614"),
                            ),
                        ],
                        spacing=8,
                    ),
                    ft.Container(
                        content=ft.Row([hearts_text, ft.Text("•", color="#71717a"), score_text], spacing=8, tight=True),
                        bgcolor="#ffffff",
                        padding=ft.Padding.symmetric(horizontal=14, vertical=6),
                        border_radius=20,
                        border=ft.Border.all(2, "#1a1614"),
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            # Question card + tunnel answer buttons
            ft.Container(
                content=ft.Column(
                    [
                        quiz_meta_text,
                        question_text,
                        tunnel_buttons_row,
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=8,
                    tight=True,
                ),
                bgcolor="#fbf6ee",
                padding=16,
                border_radius=20,
                border=ft.Border.all(2.5, "#1a1614"),
                width=680,
            ),
            ft.Container(expand=True),
            # Bottom controls + toast
            ft.Column(
                [
                    toast_pill,
                    ft.Row(
                        [
                            ft.OutlinedButton("Slide (S)", on_click=trigger_slide, height=40),
                            ft.Button("Jump (Space)", bgcolor="#18181b", color="#ffffff", on_click=trigger_jump, height=40),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=12,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                tight=True,
            ),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        expand=True,
        spacing=10,
    )

    return ft.Stack(
        [
            game_canvas,
            ft.Container(content=hud_overlay, padding=16, expand=True),
            results_modal,
        ],
        expand=True,
    )
