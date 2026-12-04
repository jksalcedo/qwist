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

    def get_tunnel_count_for_stage(stage_idx: int) -> int:
        if 0 <= stage_idx < len(questions):
            tunnels = questions[stage_idx].get("tunnels") or questions[stage_idx].get("options") or []
            if tunnels:
                return len(tunnels)
        return 3

    run_state = {
        "score": 0,
        "hearts": 3,
        "stage_idx": 0,
        "total_questions": len(questions),
        "trap_deaths": 0,
        "finished": False,
        "running": True,
        "locked_lane": 0,
        "slowmo_timer": 0.0,
        "slowmo_triggered_for_stage": False,
        "resolving_stage": False,
        "status_msg": "Up / Down steers tunnel • 3s slow-mo near tunnels • Enter / Dig commits",
        "status_kind": "info",
    }

    canvas_width = {"w": max(640.0, float(page.width or 960))}
    canvas_height = {"h": max(420.0, float(page.height or 600))}

    def get_tunnel_geometry(w: float):
        tunnel_w = min(290.0, max(190.0, w * 0.28))
        tunnel_x = max(280.0, w - tunnel_w - 24.0)
        return tunnel_x, tunnel_w

    def get_start_x(w: float) -> float:
        return min(230.0, max(160.0, w * 0.22))

    worm = {
        "x": get_start_x(canvas_width["w"]),
        "y": 320.0,
        "vy": 0.0,
        "target_y": 320.0,
        "visual_y": 320.0,
        "crawl_phase": 0.0,
        "mode": "DIGGING",  # DIGGING | FINISHED
        # Recorded tracer points (x, y) or None to break strokes between stages/resets
        "path": [],
    }

    def get_worm_head_pos():
        phase = worm["crawl_phase"]
        vy_base = worm["visual_y"]
        head_bob = math.sin(phase * 1.6) * 4.0
        head_thrust = math.cos(phase) * 4.5
        return worm["x"] + head_thrust, vy_base + head_bob

    def get_worm_tail_pos():
        head_x, head_y = get_worm_head_pos()
        stretch = 1.0 + 0.22 * math.sin(worm["crawl_phase"])
        num_segments = 11
        seg_spacing = 12.5 * stretch
        dist = num_segments * seg_spacing
        tail_x = head_x - dist
        tail_y = worm["visual_y"] + math.sin(worm["crawl_phase"] - dist * 0.06) * (11.0 * stretch)
        return tail_x, tail_y

    def append_trail_break():
        if worm["path"] and worm["path"][-1] is not None:
            worm["path"].append(None)

    def leave_view(target: str):
        run_state["running"] = False
        navigate(target)

    def hash1(n: float) -> float:
        x = math.sin(n * 127.1 + seed * 0.13) * 43758.5453123
        return x - math.floor(x)

    def get_lane_y(lane_idx: int, total_lanes: int) -> float:
        top_y = max(235.0, canvas_height["h"] * 0.44)
        bottom_y = min(canvas_height["h"] - 115.0, canvas_height["h"] * 0.80)
        if total_lanes <= 1:
            return (top_y + bottom_y) * 0.5
        span = max(84.0, bottom_y - top_y)
        step = span / (total_lanes - 1)
        return top_y + lane_idx * step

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
    locked_badge_text = ft.Text(
        "Locked: Tunnel A",
        size=12,
        weight=ft.FontWeight.BOLD,
        color="#18181b",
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
                                "Dig Again",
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

    def sync_worm_target():
        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        run_state["locked_lane"] = max(0, min(total_lanes - 1, run_state["locked_lane"]))
        worm["target_y"] = get_lane_y(run_state["locked_lane"], total_lanes)
        letter = LETTERS[run_state["locked_lane"]] if run_state["locked_lane"] < len(LETTERS) else str(run_state["locked_lane"] + 1)
        locked_badge_text.value = f"Locked: Tunnel {letter}"

    def reset_worm_for_stage(preserve_trail: bool = True):
        if preserve_trail:
            append_trail_break()
        else:
            worm["path"] = []
        start_x = get_start_x(canvas_width["w"])
        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        start_y = get_lane_y(run_state["locked_lane"], total_lanes)
        worm["x"] = start_x
        worm["y"] = start_y
        worm["vy"] = 0.0
        worm["target_y"] = start_y
        worm["visual_y"] = start_y
        tail_x, tail_y = get_worm_tail_pos()
        worm["path"].append((tail_x, tail_y))
        run_state["slowmo_timer"] = 0.0
        run_state["slowmo_triggered_for_stage"] = False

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
            question_text.value = "Dig complete!"
        sync_worm_target()

    def lock_step(delta: int):
        if run_state["finished"] or run_state["total_questions"] == 0:
            return
        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        next_lane = max(0, min(total_lanes - 1, run_state["locked_lane"] + delta))
        run_state["locked_lane"] = next_lane
        sync_worm_target()
        direction_sign = -1.0 if delta < 0 else 1.0
        worm["vy"] += direction_sign * 48.0

        q_obj = questions[run_state["stage_idx"]]
        tunnels = q_obj.get("tunnels") or q_obj.get("options") or []
        letter = LETTERS[next_lane] if next_lane < len(LETTERS) else str(next_lane + 1)
        label = tunnels[next_lane] if 0 <= next_lane < len(tunnels) else f"Tunnel {letter}"
        direction = "UP" if delta < 0 else "DOWN"
        set_toast(f"Steering {direction} -> Tunnel {letter}: {label}", "info")

        refresh_hud()
        if mounted:
            page.update()

    def confirm_locked_tunnel(tunnel_idx: int | None = None):
        if run_state["finished"] or run_state["total_questions"] == 0 or run_state["resolving_stage"]:
            return

        run_state["resolving_stage"] = True
        try:
            if tunnel_idx is not None:
                total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
                run_state["locked_lane"] = max(0, min(total_lanes - 1, tunnel_idx))
                sync_worm_target()

            chosen_idx = run_state["locked_lane"]

            if not store.has_perm(app_state, "quiz:play"):
                store.record_audit(
                    app_state,
                    "TUNNEL_DIG",
                    active_quiz.get("title", "Quiz"),
                    "DENY",
                    f"{current_user.get('role')} lacks quiz:play",
                )
                set_toast(f"{current_user.get('role')} lacks quiz:play permission!", "err")
                reset_worm_for_stage(preserve_trail=True)
                refresh_hud()
                if mounted:
                    page.update()
                return

            if active_quiz.get("status") != "PUBLISHED":
                store.record_audit(
                    app_state,
                    "TUNNEL_DIG",
                    active_quiz.get("title", "Quiz"),
                    "DENY",
                    f"Quiz status is {active_quiz.get('status')}",
                )
                set_toast(f"\"{active_quiz.get('title')}\" is {active_quiz.get('status')} — needs Admin approval!", "err")
                reset_worm_for_stage(preserve_trail=True)
                refresh_hud()
                if mounted:
                    page.update()
                return

            if run_state["stage_idx"] >= run_state["total_questions"]:
                return

            q_obj = questions[run_state["stage_idx"]]
            tunnels = q_obj.get("tunnels") or q_obj.get("options") or []
            correct_idx = q_obj.get("correct", q_obj.get("correctIndex", 0))
            letter = LETTERS[chosen_idx] if chosen_idx < len(LETTERS) else str(chosen_idx + 1)
            label = tunnels[chosen_idx] if 0 <= chosen_idx < len(tunnels) else f"Option {chosen_idx + 1}"

            if chosen_idx == correct_idx:
                run_state["score"] += 100
                if run_state["score"] > app_state.get("highScore", 0):
                    app_state["highScore"] = run_state["score"]
                app_state["lastScore"] = run_state["score"]
                store.record_audit(
                    app_state,
                    "TUNNEL_CLEAR",
                    f"{letter}: {label}",
                    "ALLOW",
                    f"+100 PTS (Score: {run_state['score']})",
                )
                store.save_state(app_state)
                set_toast(f"Dug safe tunnel {letter}! +100 pts ({label})", "ok")
                run_state["stage_idx"] += 1
                run_state["locked_lane"] = max(
                    0,
                    min(max(0, get_tunnel_count_for_stage(run_state["stage_idx"]) - 1), run_state["locked_lane"]),
                )

                if run_state["stage_idx"] >= run_state["total_questions"]:
                    append_trail_break()
                    worm["mode"] = "FINISHED"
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
                        "Clean burrow! Zero traps triggered."
                        if run_state["trap_deaths"] == 0
                        else f"Completed with {run_state['trap_deaths']} trap {'incident' if run_state['trap_deaths'] == 1 else 'incidents'}."
                    )
                    res_score.value = f"{run_state['score']} pts"
                    res_questions.value = f"{run_state['total_questions']} / {run_state['total_questions']}"
                    res_best.value = f"{app_state.get('highScore', 0)} pts"
                    results_modal.visible = True
                else:
                    reset_worm_for_stage(preserve_trail=True)
            else:
                trap_type = secrets.choice(TRAP_TYPES)
                trap_desc = TRAP_LABELS.get(trap_type, "Triggered underground trap")
                run_state["hearts"] = max(0, run_state["hearts"] - 1)
                run_state["trap_deaths"] += 1
                store.record_audit(
                    app_state,
                    f"TRAP_{trap_type}",
                    f"{letter}: {label}",
                    "DENY",
                    trap_desc,
                )
                if run_state["hearts"] == 0:
                    run_state["hearts"] = 3
                    run_state["score"] = 0
                store.save_state(app_state)
                set_toast(f"{trap_desc}!", "err")
                reset_worm_for_stage(preserve_trail=True)

            refresh_hud()
            if mounted:
                page.update()
        finally:
            run_state["resolving_stage"] = False

    def reset_run():
        run_state["score"] = 0
        run_state["hearts"] = 3
        run_state["stage_idx"] = 0
        run_state["trap_deaths"] = 0
        run_state["finished"] = False
        run_state["locked_lane"] = 0
        run_state["slowmo_timer"] = 0.0
        run_state["slowmo_triggered_for_stage"] = False
        run_state["resolving_stage"] = False
        worm["mode"] = "DIGGING"
        results_modal.visible = False
        reset_worm_for_stage(preserve_trail=False)
        set_toast("Up / Down steers tunnel • 3s slow-mo near tunnels • Enter / Dig commits", "info")
        refresh_hud()
        if mounted:
            page.update()

    def worm_wave_y(base_y: float, phase: float, dist_from_head: float, stretch_factor: float) -> float:
        amp = 11.0 * stretch_factor
        return base_y + math.sin(phase - dist_from_head * 0.06) * amp

    def build_trail_path_shapes(tail_x: float, tail_y: float, burrow_dark: str, burrow_edge: str):
        """Build cv.Path elements behind the worm's tail as a burrowed tracer."""
        trail_shapes = []
        strokes = []
        current = []

        for item in worm["path"]:
            if item is None:
                if len(current) >= 2:
                    strokes.append(current)
                current = []
            else:
                px, py = item
                # Only keep trail points behind the worm's tail so it trails *after* the worm passes
                if px <= tail_x + 2.0:
                    current.append((px, py))

        if current:
            current.append((tail_x, tail_y))
            if len(current) >= 2:
                strokes.append(current)

        for pts in strokes:
            elements = [cv.Path.MoveTo(pts[0][0], pts[0][1])]
            for px, py in pts[1:]:
                elements.append(cv.Path.LineTo(px, py))

            # Subtle dark outer soil rim
            trail_shapes.append(
                cv.Path(
                    elements=elements,
                    paint=ft.Paint(
                        color=burrow_edge,
                        stroke_width=20.0,
                        stroke_cap=ft.StrokeCap.ROUND,
                        stroke_join=ft.StrokeJoin.ROUND,
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            # Main dark burrowed tunnel tracer
            trail_shapes.append(
                cv.Path(
                    elements=elements,
                    paint=ft.Paint(
                        color=burrow_dark,
                        stroke_width=15.0,
                        stroke_cap=ft.StrokeCap.ROUND,
                        stroke_join=ft.StrokeJoin.ROUND,
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )

        return trail_shapes

    def render_canvas_shapes():
        w = canvas_width["w"]
        h = canvas_height["h"]
        hy = worm["visual_y"]
        phase = worm["crawl_phase"]

        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        q_obj = questions[run_state["stage_idx"]] if 0 <= run_state["stage_idx"] < len(questions) else {}
        tunnels = q_obj.get("tunnels") or q_obj.get("options") or []
        lane_count = max(len(tunnels), total_lanes)

        stretch = 1.0 + 0.22 * math.sin(phase)
        head_x, head_y = get_worm_head_pos()
        tail_x, tail_y = get_worm_tail_pos()

        grass_top = "#8ec74b"
        topsoil_band = "#5b3a24"
        subsoil_main = "#784c2e"
        subsoil_deep = "#613c23"
        burrow_dark = "#442715"
        burrow_edge = "#2f190c"

        body_main = "#e57368"
        body_shade = "#c8564b"
        body_outline = "#7a2c26"

        horizon_y = max(145.0, min(195.0, h * 0.28))

        shapes = [
            cv.Rect(0, horizon_y, w, h - horizon_y, paint=ft.Paint(color=subsoil_main)),
            cv.Rect(0, horizon_y + (h - horizon_y) * 0.45, w, (h - horizon_y) * 0.55, paint=ft.Paint(color=subsoil_deep)),
            cv.Rect(0, 0, w, horizon_y - 24.0, paint=ft.Paint(color=grass_top)),
            cv.Rect(0, horizon_y - 24.0, w, 24.0, paint=ft.Paint(color=topsoil_band)),
        ]

        # Soil granules & pebbles
        for i in range(28):
            px = hash1(i * 3.1) * max(100.0, w - 40.0) + 20.0
            py = (horizon_y + 18.0) + hash1(i * 7.7) * max(120.0, h - horizon_y - 60.0)
            shapes.append(
                cv.Circle(px, py, 2.0 + hash1(i * 11.3) * 3.2, paint=ft.Paint(color="#472915"))
            )

        # Burrowed tracer trail behind the worm's tail
        shapes.extend(build_trail_path_shapes(tail_x, tail_y, burrow_dark, burrow_edge))

        # Slow-mo indicator above the worm
        if run_state["slowmo_timer"] > 0.0:
            shapes.append(
                cv.Text(
                    max(20.0, head_x - 42.0),
                    max(horizon_y + 12.0, head_y - 44.0),
                    f"SLOW-MO {run_state['slowmo_timer']:.1f}s",
                    style=ft.TextStyle(
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color="#fde047",
                    ),
                )
            )

        # Tunnel blocks with answers inside
        tunnel_x, tunnel_w = get_tunnel_geometry(w)
        for lane_i in range(lane_count):
            ly = get_lane_y(lane_i, lane_count)
            is_locked = lane_i == run_state["locked_lane"]
            letter = LETTERS[lane_i] if lane_i < len(LETTERS) else str(lane_i + 1)
            answer_label = tunnels[lane_i] if lane_i < len(tunnels) else f"Option {letter}"

            shapes.append(
                cv.Rect(
                    tunnel_x,
                    ly - 19,
                    tunnel_w,
                    38,
                    border_radius=10,
                    paint=ft.Paint(color="#fef3c7" if is_locked else "#3f2412"),
                )
            )
            shapes.append(
                cv.Rect(
                    tunnel_x,
                    ly - 19,
                    tunnel_w,
                    38,
                    border_radius=10,
                    paint=ft.Paint(
                        color="#facc15" if is_locked else "#1a1614",
                        stroke_width=3.0 if is_locked else 2.0,
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    tunnel_x + 12,
                    ly - 9,
                    f"{'🔒 ' if is_locked else ''}{letter}: {answer_label}",
                    style=ft.TextStyle(
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color="#1a1614" if is_locked else "#f5d0a9",
                    ),
                )
            )

        # Segmented burrowing worm (tail -> neck -> head)
        num_segments = 11
        seg_spacing = 12.5 * stretch
        segment_points = []
        for i in range(num_segments, 0, -1):
            dist = i * seg_spacing
            bunch_x = math.sin(phase - i * 0.65) * 2.2
            sx = head_x - dist + bunch_x
            sy = worm_wave_y(hy, phase, dist, stretch)
            taper = 0.56 + 0.44 * (i / num_segments)
            rad = 12.0 * taper
            segment_points.append((sx, sy, rad, i))

        for sx, sy, rad, _ in segment_points:
            shapes.append(cv.Circle(sx, sy, rad, paint=ft.Paint(color=body_main)))
            shapes.append(
                cv.Arc(
                    sx - rad,
                    sy - rad,
                    rad * 2,
                    rad * 2,
                    start_angle=0.15,
                    sweep_angle=2.8,
                    use_center=False,
                    paint=ft.Paint(color=body_shade, stroke_width=3.2, style=ft.PaintingStyle.STROKE),
                )
            )
            shapes.append(
                cv.Circle(
                    sx,
                    sy,
                    rad,
                    paint=ft.Paint(color=body_outline, stroke_width=2.2, style=ft.PaintingStyle.STROKE),
                )
            )
            shapes.append(
                cv.Circle(
                    sx - rad * 0.25,
                    sy - rad * 0.35,
                    max(1.5, rad * 0.22),
                    paint=ft.Paint(color="#f7a69e"),
                )
            )

        # Burrowing head
        head_rx = 16.5 + 2.5 * math.sin(phase * 2.0)
        head_ry = 14.0 - 1.3 * math.sin(phase * 2.0)
        shapes.append(
            cv.Oval(
                head_x - head_rx,
                head_y - head_ry,
                head_rx * 2,
                head_ry * 2,
                paint=ft.Paint(color=body_main),
            )
        )
        shapes.append(
            cv.Oval(
                head_x - head_rx,
                head_y - head_ry,
                head_rx * 2,
                head_ry * 2,
                paint=ft.Paint(color=body_outline, stroke_width=2.5, style=ft.PaintingStyle.STROKE),
            )
        )
        shapes.append(
            cv.Circle(
                head_x - 3.0,
                head_y - 7.0,
                3.5,
                paint=ft.Paint(color="#f9b5ae"),
            )
        )
        eye_x = head_x + 5.0
        eye_y = head_y - 3.5 + math.sin(phase * 2.0) * 1.4
        shapes.append(cv.Circle(eye_x, eye_y, 6.2, paint=ft.Paint(color="#ffffff")))
        shapes.append(
            cv.Circle(
                eye_x,
                eye_y,
                6.2,
                paint=ft.Paint(color=body_outline, stroke_width=1.8, style=ft.PaintingStyle.STROKE),
            )
        )
        shapes.append(cv.Circle(eye_x + 2.0, eye_y + 0.5, 3.0, paint=ft.Paint(color="#1a1614")))
        shapes.append(cv.Circle(eye_x + 1.0, eye_y - 1.2, 1.2, paint=ft.Paint(color="#ffffff")))
        shapes.append(
            cv.Arc(
                head_x - 2.0,
                head_y + 1.0,
                14.0,
                9.0,
                start_angle=0.1,
                sweep_angle=1.4,
                use_center=False,
                paint=ft.Paint(color=body_outline, stroke_width=2.0, style=ft.PaintingStyle.STROKE),
            )
        )

        game_canvas.shapes = shapes

    def on_resize(e):
        if not mounted:
            return
        canvas_width["w"] = max(480.0, float(page.width or 960))
        canvas_height["h"] = max(360.0, float(page.height or 600))
        worm["x"] = min(worm["x"], get_tunnel_geometry(canvas_width["w"])[0] - 24.0)
        sync_worm_target()
        worm["y"] = worm["target_y"]
        worm["visual_y"] = worm["target_y"]
        worm["vy"] = 0.0
        reset_worm_for_stage(preserve_trail=False)
        render_canvas_shapes()
        page.update()

    def on_keyboard(e: ft.KeyboardEvent):
        if not mounted:
            return
        if e.key in ("ArrowUp", "W", "w"):
            lock_step(-1)
        elif e.key in ("ArrowDown", "S", "s"):
            lock_step(1)
        elif e.key in ("Enter", " "):
            confirm_locked_tunnel()

    page.on_resize = on_resize
    page.on_keyboard_event = on_keyboard

    async def game_loop():
        target_fps = 60.0
        dt = 1.0 / target_fps
        refresh_hud()
        reset_worm_for_stage(preserve_trail=False)
        while run_state["running"] and mounted:
            if worm["mode"] != "FINISHED" and not run_state["finished"]:
                w = canvas_width["w"]
                tunnel_x, _ = get_tunnel_geometry(w)
                dist_to_tunnels = tunnel_x - (worm["x"] + 18.0)

                if (
                    run_state["total_questions"] > 0
                    and not run_state["slowmo_triggered_for_stage"]
                    and dist_to_tunnels <= 190.0
                ):
                    run_state["slowmo_triggered_for_stage"] = True
                    run_state["slowmo_timer"] = 3.0

                forward_speed = 135.0
                if run_state["slowmo_timer"] > 0.0:
                    run_state["slowmo_timer"] = max(0.0, run_state["slowmo_timer"] - dt)
                    forward_speed = 32.0

                worm["x"] += forward_speed * dt
                worm["crawl_phase"] += dt * (8.0 if run_state["slowmo_timer"] > 0.0 else 19.0)

                dy = worm["target_y"] - worm["y"]
                spring_k = 54.0
                damping = 13.5
                accel_y = dy * spring_k - worm["vy"] * damping
                worm["vy"] += accel_y * dt
                worm["y"] += worm["vy"] * dt

                steering_wiggle = min(1.0, abs(dy) / 40.0) * math.sin(worm["crawl_phase"] * 1.35) * 9.0
                worm["visual_y"] = worm["y"] + steering_wiggle

                # Record where the worm's tail has passed so the trail only appears behind it
                tail_x, tail_y = get_worm_tail_pos()
                last_pt = worm["path"][-1] if worm["path"] else None
                if last_pt is None:
                    worm["path"].append((tail_x, tail_y))
                else:
                    last_x, last_y = last_pt
                    if math.hypot(tail_x - last_x, tail_y - last_y) >= 3.5:
                        worm["path"].append((tail_x, tail_y))

                if run_state["total_questions"] > 0 and (worm["x"] + 18.0) >= tunnel_x:
                    confirm_locked_tunnel()

            render_canvas_shapes()
            if mounted:
                game_canvas.update()
            await asyncio.sleep(dt)

    refresh_hud()
    reset_worm_for_stage(preserve_trail=False)
    render_canvas_shapes()
    mounted = True
    page.run_task(game_loop)

    hud_overlay = ft.Column(
        [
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
                    ft.Row(
                        [
                            ft.Container(
                                content=locked_badge_text,
                                bgcolor="#facc15",
                                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                                border_radius=20,
                                border=ft.Border.all(2, "#1a1614"),
                            ),
                            ft.Container(
                                content=ft.Row([hearts_text, ft.Text("•", color="#71717a"), score_text], spacing=8, tight=True),
                                bgcolor="#ffffff",
                                padding=ft.Padding.symmetric(horizontal=14, vertical=6),
                                border_radius=20,
                                border=ft.Border.all(2, "#1a1614"),
                            ),
                        ],
                        spacing=8,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                wrap=True,
            ),
            ft.Container(
                content=ft.Column(
                    [
                        quiz_meta_text,
                        question_text,
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=6,
                    tight=True,
                ),
                bgcolor="#fbf6ee",
                padding=14,
                border_radius=20,
                border=ft.Border.all(2.5, "#1a1614"),
                width=680,
            ),
            ft.Container(expand=True),
            ft.Column(
                [
                    toast_pill,
                    ft.Row(
                        [
                            ft.Button(
                                "Up (1 Tunnel)",
                                bgcolor="#ffffff",
                                color="#1a1614",
                                on_click=lambda e: lock_step(-1),
                                height=42,
                            ),
                            ft.Button(
                                "Down (1 Tunnel)",
                                bgcolor="#ffffff",
                                color="#1a1614",
                                on_click=lambda e: lock_step(1),
                                height=42,
                            ),
                            ft.Button(
                                "Dig Tunnel",
                                bgcolor="#18181b",
                                color="#ffffff",
                                on_click=lambda e: confirm_locked_tunnel(),
                                height=42,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=10,
                        wrap=True,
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