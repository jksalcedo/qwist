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
        "locked_lane": 0,  # discrete locked tunnel index (0 = top)
        "slowmo_timer": 0.0,  # 3.0s forward-movement slow-mo when near tunnels
        "slowmo_triggered_for_stage": False,
        "resolving_stage": False,
        "status_msg": "Up / Down locks tunnel • 3s slow-mo near tunnels • Enter / Dig commits",
        "status_kind": "info",
    }

    canvas_width = {"w": max(640.0, float(page.width or 960))}
    canvas_height = {"h": max(420.0, float(page.height or 600))}

    def get_tunnel_geometry(w: float):
        tunnel_w = min(290.0, max(190.0, w * 0.28))
        tunnel_x = max(280.0, w - tunnel_w - 24.0)
        return tunnel_x, tunnel_w

    def get_start_x(w: float) -> float:
        return min(195.0, max(135.0, w * 0.18))

    worm = {
        "x": get_start_x(canvas_width["w"]),
        "y": 320.0,
        "target_y": 320.0,
        "crawl_phase": 0.0,
        "mode": "DIGGING",  # DIGGING | FINISHED
    }

    def leave_view(target: str):
        run_state["running"] = False
        navigate(target)

    def hash1(n: float) -> float:
        x = math.sin(n * 127.1 + seed * 0.13) * 43758.5453123
        return x - math.floor(x)

    def get_lane_y(lane_idx: int, total_lanes: int) -> float:
        top_y = max(230.0, canvas_height["h"] * 0.42)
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
        """Move 1 tunnel lane up (-1) or down (+1) and lock there until clicked again."""
        if run_state["finished"] or run_state["total_questions"] == 0:
            return
        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        next_lane = max(0, min(total_lanes - 1, run_state["locked_lane"] + delta))
        run_state["locked_lane"] = next_lane
        sync_worm_target()

        q_obj = questions[run_state["stage_idx"]]
        tunnels = q_obj.get("tunnels") or q_obj.get("options") or []
        letter = LETTERS[next_lane] if next_lane < len(LETTERS) else str(next_lane + 1)
        label = tunnels[next_lane] if 0 <= next_lane < len(tunnels) else f"Tunnel {letter}"
        direction = "UP" if delta < 0 else "DOWN"
        set_toast(f"Locked {direction} -> Tunnel {letter}: {label}", "info")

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
                worm["x"] = get_start_x(canvas_width["w"])
                run_state["slowmo_timer"] = 0.0
                run_state["slowmo_triggered_for_stage"] = False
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
                worm["x"] = get_start_x(canvas_width["w"])
                run_state["slowmo_timer"] = 0.0
                run_state["slowmo_triggered_for_stage"] = False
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

            # Reset worm back to starting side for next dig
            worm["x"] = get_start_x(canvas_width["w"])
            run_state["slowmo_timer"] = 0.0
            run_state["slowmo_triggered_for_stage"] = False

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
        worm["x"] = get_start_x(canvas_width["w"])
        worm["mode"] = "DIGGING"
        total_lanes = get_tunnel_count_for_stage(0)
        worm["target_y"] = get_lane_y(0, total_lanes)
        worm["y"] = worm["target_y"]
        results_modal.visible = False
        set_toast("Up / Down locks tunnel • 3s slow-mo near tunnels • Enter / Dig commits", "info")
        refresh_hud()
        if mounted:
            page.update()

    def worm_wave_y(base_y: float, phase: float, dist_from_head: float, stretch_factor: float) -> float:
        """Exaggerated sinusoidal crawl wave along the worm's long body."""
        amp = 13.5 * stretch_factor
        return base_y + math.sin(phase - dist_from_head * 0.055) * amp

    def render_canvas_shapes():
        w = canvas_width["w"]
        h = canvas_height["h"]
        hx = worm["x"]
        hy = worm["y"]
        phase = worm["crawl_phase"]

        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        q_obj = questions[run_state["stage_idx"]] if 0 <= run_state["stage_idx"] < len(questions) else {}
        tunnels = q_obj.get("tunnels") or q_obj.get("options") or []
        lane_count = max(len(tunnels), total_lanes)

        # Exaggerated accordion stretch during each crawl cycle
        stretch = 1.0 + 0.22 * math.sin(phase)
        head_bob = math.sin(phase * 1.5) * 5.0
        head_thrust = math.cos(phase) * 4.5
        head_x = hx + head_thrust
        head_y = hy + head_bob

        # Warm earthworm palette inspired by the reference illustration
        body_main = "#e57368"
        body_shade = "#c8564b"
        body_outline = "#7a2c26"
        hole_dark = "#381e0d"
        hole_rim = "#241207"

        shapes = [
            # Underground soil backdrop
            cv.Rect(0, 0, w, h, paint=ft.Paint(color="#7c4d2b")),
            # Deeper subsoil band
            cv.Rect(0, h * 0.55, w, h * 0.45, paint=ft.Paint(color="#633b1f")),
        ]

        # Subtle soil pebbles
        for i in range(18):
            px = hash1(i * 3.1) * max(100.0, w - 40.0) + 20.0
            py = 200.0 + hash1(i * 7.7) * max(160.0, h - 260.0)
            shapes.append(
                cv.Circle(px, py, 2.5 + hash1(i * 11.3) * 3.0, paint=ft.Paint(color="#4a2b15"))
            )

        # Dug-hole trail carved from start position up to worm's current position
        start_x = get_start_x(w)
        hole_start_x = max(12.0, start_x - 75.0)
        if head_x > hole_start_x + 8.0:
            hole_points = []
            steps = 22
            for s in range(steps + 1):
                t = s / steps
                px = hole_start_x + (head_x - hole_start_x) * t
                # Blend from initial burrow lane toward current worm y
                lane_blend_y = worm["target_y"] * (0.35 + 0.65 * t) + hy * (0.65 * (1.0 - t))
                dist_h = max(0.0, head_x - px)
                py = worm_wave_y(lane_blend_y, phase, dist_h, stretch * 0.75)
                hole_points.append(ft.Offset(px, py))

            if len(hole_points) >= 2:
                # Outer dark rim of dug hole
                shapes.append(
                    cv.Path(
                        hole_points,
                        paint=ft.Paint(
                            color=hole_rim,
                            stroke_width=32,
                            stroke_cap=ft.StrokeCap.ROUND,
                            style=ft.PaintingStyle.STROKE,
                        ),
                    )
                )
                # Inner excavated tunnel cavity
                shapes.append(
                    cv.Path(
                        hole_points,
                        paint=ft.Paint(
                            color=hole_dark,
                            stroke_width=24,
                            stroke_cap=ft.StrokeCap.ROUND,
                            style=ft.PaintingStyle.STROKE,
                        ),
                    )
                )

            # Entrance mouth of the dug hole
            mouth_y = worm_wave_y(worm["target_y"], phase, max(0.0, head_x - hole_start_x), stretch * 0.75)
            shapes.append(cv.Oval(hole_start_x - 10, mouth_y - 17, 20, 34, paint=ft.Paint(color=hole_rim)))
            shapes.append(cv.Oval(hole_start_x - 7, mouth_y - 13, 14, 26, paint=ft.Paint(color="#1a0d05")))

        # Slow-mo indicator above the worm
        if run_state["slowmo_timer"] > 0.0:
            shapes.append(
                cv.Text(
                    max(20.0, head_x - 42.0),
                    max(165.0, head_y - 44.0),
                    f"SLOW-MO {run_state['slowmo_timer']:.1f}s",
                    style=ft.TextStyle(
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color="#fde047",
                    ),
                )
            )

        # Tunnel blocks with answers inside (no guide lines)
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

        # Long segmented cartoon worm (tail -> neck -> head, matching reference style)
        num_segments = 11
        seg_spacing = 13.5 * stretch
        segment_points = []
        for i in range(num_segments, 0, -1):
            dist = i * seg_spacing
            sx = head_x - dist
            sy = worm_wave_y(hy, phase, dist, stretch)
            # Taper toward the tail tip
            taper = 0.58 + 0.42 * (i / num_segments)
            rad = 12.5 * taper
            segment_points.append((sx, sy, rad, i))

        # Kicked-up dirt crumbs near the tail
        if segment_points:
            tx, ty, _, _ = segment_points[0]
            for c_idx in range(4):
                crumb_ang = phase * 2.2 + c_idx * 1.7
                cx = tx - 8.0 - c_idx * 6.0 + math.cos(crumb_ang) * 5.0
                cy = ty + math.sin(crumb_ang) * 9.0
                shapes.append(cv.Circle(cx, cy, 3.0 + (c_idx % 2), paint=ft.Paint(color="#4a2b15")))

        # Draw body segments from tail to neck
        for sx, sy, rad, seg_idx in segment_points:
            # Base segment circle
            shapes.append(cv.Circle(sx, sy, rad, paint=ft.Paint(color=body_main)))
            # Lower belly shading arc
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
            # Segment crease / outline
            shapes.append(
                cv.Circle(
                    sx,
                    sy,
                    rad,
                    paint=ft.Paint(color=body_outline, stroke_width=2.2, style=ft.PaintingStyle.STROKE),
                )
            )
            # Highlight dot on top-left of segment
            shapes.append(
                cv.Circle(
                    sx - rad * 0.25,
                    sy - rad * 0.35,
                    max(1.5, rad * 0.22),
                    paint=ft.Paint(color="#f7a69e"),
                )
            )

        # Head digging animation: snout puffs & active wiggle
        dig_puff_r = 4.0 + 3.0 * abs(math.sin(phase * 2.0))
        shapes.append(
            cv.Circle(
                head_x + 19.0,
                head_y + math.sin(phase * 3.0) * 5.0,
                dig_puff_r,
                paint=ft.Paint(color="#9c6640"),
            )
        )
        shapes.append(
            cv.Circle(
                head_x + 24.0,
                head_y - math.cos(phase * 2.5) * 6.0,
                max(2.5, dig_puff_r * 0.7),
                paint=ft.Paint(color="#5c381e"),
            )
        )

        # Head & neck collar (like the cartoon earthworm head in the image)
        head_rx = 16.5 + 1.5 * math.sin(phase * 2.0)
        head_ry = 14.5 - 1.0 * math.sin(phase * 2.0)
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
        # Cheek / head highlight
        shapes.append(
            cv.Circle(
                head_x - 3.0,
                head_y - 7.0,
                3.5,
                paint=ft.Paint(color="#f9b5ae"),
            )
        )
        # Expressive cartoon eye on the side of the head
        eye_x = head_x + 5.0
        eye_y = head_y - 3.5 + math.sin(phase * 2.0) * 1.2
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

        # Smile / mouth line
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
        sync_worm_target()
        worm["y"] = worm["target_y"]
        while run_state["running"] and mounted:
            if worm["mode"] != "FINISHED" and not run_state["finished"]:
                w = canvas_width["w"]
                tunnel_x, _ = get_tunnel_geometry(w)
                dist_to_tunnels = tunnel_x - (worm["x"] + 18.0)

                # Start 3-second forward slow-mo once worm gets close to the tunnels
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
                    forward_speed = 32.0  # slow-mo forward movement for 3 seconds

                worm["x"] += forward_speed * dt
                # Exaggerated crawl wave cycle speed
                worm["crawl_phase"] += dt * (7.5 if run_state["slowmo_timer"] > 0.0 else 18.5)

                # Up/Down lane locking stays full speed at all times
                diff = worm["target_y"] - worm["y"]
                if abs(diff) < 1.0:
                    worm["y"] = worm["target_y"]
                else:
                    worm["y"] += diff * min(1.0, dt * 18.0)

                # If worm reaches the tunnel mouth, enter locked tunnel automatically
                if run_state["total_questions"] > 0 and (worm["x"] + 18.0) >= tunnel_x:
                    confirm_locked_tunnel()

            render_canvas_shapes()
            if mounted:
                game_canvas.update()
            await asyncio.sleep(dt)

    refresh_hud()
    worm["y"] = worm["target_y"]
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
            # Question card only (choices live inside the tunnels)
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
            # Bottom controls + toast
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