import asyncio
import math
import secrets
import flet as ft
import flet.canvas as cv
from app import db
from app.errors import AppError
from app.services import auth, courses

LETTERS = ["A", "B", "C", "D", "E"]
BASE_SEGMENTS = 6
MAX_SEGMENTS = 14


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


def build_hexagon_icon_button(direction: str, on_click):
    """Build a textless hexagon button pointing 'up' or 'down' in the game palette."""
    size = 48.0
    cx = size * 0.5
    cy = size * 0.5
    r = 18.0
    rot = -math.pi * 0.5 if direction == "up" else math.pi * 0.5

    pts = []
    for i in range(6):
        ang = rot + i * (math.pi / 3.0)
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))

    tip_offset = -5.5 if direction == "up" else 5.5
    base_offset = 5.0 if direction == "up" else -5.0
    arrow_path = cv.Path(
        elements=[
            cv.Path.MoveTo(cx, cy + tip_offset),
            cv.Path.LineTo(cx - 5.0, cy + base_offset),
            cv.Path.MoveTo(cx, cy + tip_offset),
            cv.Path.LineTo(cx + 5.0, cy + base_offset),
            cv.Path.MoveTo(cx, cy + tip_offset),
            cv.Path.LineTo(cx, cy - base_offset),
        ],
        paint=ft.Paint(
            color="#1a1614",
            stroke_width=2.2,
            stroke_cap=ft.StrokeCap.ROUND,
            stroke_join=ft.StrokeJoin.ROUND,
            style=ft.PaintingStyle.STROKE,
        ),
    )

    hex_path = cv.Path(
        elements=[
            cv.Path.MoveTo(pts[0][0], pts[0][1]),
            *[cv.Path.LineTo(px, py) for px, py in pts[1:]],
            cv.Path.Close(),
        ],
        paint=ft.Paint(
            color="#fbf6ee",
            style=ft.PaintingStyle.FILL,
        ),
    )
    hex_border = cv.Path(
        elements=[
            cv.Path.MoveTo(pts[0][0], pts[0][1]),
            *[cv.Path.LineTo(px, py) for px, py in pts[1:]],
            cv.Path.Close(),
        ],
        paint=ft.Paint(
            color="#1a1614",
            stroke_width=2.0,
            stroke_join=ft.StrokeJoin.ROUND,
            style=ft.PaintingStyle.STROKE,
        ),
    )

    return ft.Container(
        content=cv.Canvas(shapes=[hex_path, hex_border, arrow_path], width=size, height=size),
        width=size,
        height=size,
        on_click=on_click,
    )


def build_game_view(page: ft.Page, app_state: dict, navigate):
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

    active_course = None
    questions: list[dict] = []
    selected_course_id = app_state.get("activeQuizId") or app_state.get("activeFolderId")
    try:
        all_courses = courses.list_courses(conn, token)
        active_course = next(
            (c for c in all_courses if c.get("id") == selected_course_id),
            all_courses[0] if all_courses else None,
        )
        if active_course:
            app_state["activeQuizId"] = active_course["id"]
            app_state["activeFolderId"] = active_course["id"]
            questions = courses.list_questions(conn, token, active_course["id"])
    except AppError:
        active_course = None
        questions = []

    course_title = active_course.get("title", "Course") if active_course else "No Course Selected"
    course_status = active_course.get("status", "DRAFT") if active_course else "DRAFT"

    seed = 1337 + secrets.randbelow(99999 - 1337 + 1)
    mounted = False

    def get_tunnel_count_for_stage(stage_idx: int) -> int:
        if 0 <= stage_idx < len(questions):
            tunnels = questions[stage_idx].get("options") or questions[stage_idx].get("tunnels") or []
            if tunnels:
                return len(tunnels)
        return 3

    run_state = {
        "score": 0,
        "correct_count": 0,
        "stage_idx": 0,
        "total_questions": len(questions),
        "finished": False,
        "running": True,
        "locked_lane": 0,
        "slowmo_timer": 0.0,
        "slowmo_triggered_for_stage": False,
        "dig_boost": False,
        "resolving_stage": False,
        "status_msg": "",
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
        "target_y": 320.0,
        "visual_y": 320.0,
        "crawl_phase": 0.0,
        "segments": BASE_SEGMENTS,
        "mouth_open": False,
        "mode": "DIGGING",
        "trail": [],
    }

    def get_worm_head_pos():
        phase = worm["crawl_phase"]
        vy_base = worm["visual_y"]
        head_bob = math.sin(phase) * 1.5
        head_thrust = math.cos(phase) * 2.5
        return worm["x"] + head_thrust, vy_base + head_bob

    def get_worm_tail_pos():
        head_x, _ = get_worm_head_pos()
        num_segments = worm["segments"]
        seg_spacing = 12.0
        dist = num_segments * seg_spacing
        tail_x = head_x - dist
        tail_y = worm["visual_y"] + math.sin(worm["crawl_phase"] - dist * 0.05) * 4.0
        return tail_x, tail_y

    def get_apple_pos(w: float, lane_idx: int | None = None):
        tunnel_x, _ = get_tunnel_geometry(w)
        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        idx = run_state["locked_lane"] if lane_idx is None else lane_idx
        lane_y = get_lane_y(idx, total_lanes)
        return tunnel_x - 24.0, lane_y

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

    actor_dot = ft.Container(
        width=10,
        height=10,
        border_radius=5,
        bgcolor="#10b981",
    )
    actor_text = ft.Text(
        f"{current_user.get('display_name') or current_user.get('username')} • {roles_label}",
        size=12,
        weight=ft.FontWeight.W_600,
        color="#1a1614",
    )
    score_text = ft.Text("0 pts", size=13, weight=ft.FontWeight.BOLD, color="#1a1614")
    quiz_meta_text = ft.Text(
        f"{course_title} • Q1 of {max(1, len(questions))}",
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
        "",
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
        visible=False,
    )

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
                                content=ft.Column([ft.Text("Correct", size=11, color="#6b5344"), res_questions], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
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

    def update_hud_controls():
        if not mounted:
            return
        for ctrl in (
            score_text,
            quiz_meta_text,
            question_text,
            locked_badge_text,
            toast_text,
            toast_pill,
            results_modal,
        ):
            if getattr(ctrl, "page", None) is not None:
                try:
                    ctrl.update()
                except RuntimeError as exc:
                    print(f"HUD update skipped: {exc}")

    def set_toast(msg: str, kind: str = "info"):
        run_state["status_msg"] = msg
        run_state["status_kind"] = kind
        toast_text.value = msg
        toast_pill.visible = bool(msg)
        if kind == "err":
            toast_pill.bgcolor = "#dc2626"
            toast_text.color = "#ffffff"
        elif kind == "ok":
            toast_pill.bgcolor = "#059669"
            toast_text.color = "#ffffff"
        else:
            toast_pill.bgcolor = "#29221e"
            toast_text.color = "#fbf6ee"

    def clear_toast():
        set_toast("", "info")

    def sync_worm_target():
        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        run_state["locked_lane"] = max(0, min(total_lanes - 1, run_state["locked_lane"]))
        worm["target_y"] = get_lane_y(run_state["locked_lane"], total_lanes)
        letter = LETTERS[run_state["locked_lane"]] if run_state["locked_lane"] < len(LETTERS) else str(run_state["locked_lane"] + 1)
        locked_badge_text.value = f"Locked: Tunnel {letter}"

    def reset_worm_for_stage():
        start_x = get_start_x(canvas_width["w"])
        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        start_y = get_lane_y(run_state["locked_lane"], total_lanes)
        worm["x"] = start_x
        worm["y"] = start_y
        worm["target_y"] = start_y
        worm["visual_y"] = start_y
        worm["mouth_open"] = False
        worm["mode"] = "DIGGING"
        worm["trail"] = []
        run_state["slowmo_timer"] = 0.0
        run_state["slowmo_triggered_for_stage"] = False
        run_state["dig_boost"] = False

    def refresh_hud():
        score_text.value = f"{run_state['score']} pts"
        q_num = min(run_state["stage_idx"] + 1, max(1, run_state["total_questions"]))
        quiz_meta_text.value = (
            f"{course_title} • "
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
        refresh_hud()
        update_hud_controls()

    def start_dig_speedup():
        if run_state["finished"] or run_state["total_questions"] == 0 or run_state["dig_boost"]:
            return
        run_state["dig_boost"] = True
        run_state["slowmo_timer"] = 0.0

    def finish_quiz():
        worm["mode"] = "FINISHED"
        worm["mouth_open"] = False
        worm["trail"] = []
        run_state["dig_boost"] = False
        run_state["finished"] = True
        res_course_label.value = f"{course_title} • Complete"
        res_subtitle.value = (
            f"Answered {run_state['correct_count']} of {run_state['total_questions']} correctly."
        )
        res_score.value = f"{run_state['score']} pts"
        res_questions.value = f"{run_state['correct_count']} / {run_state['total_questions']}"
        res_best.value = f"{app_state.get('highScore', 0)} pts"
        results_modal.visible = True

    def advance_stage_or_finish():
        run_state["stage_idx"] += 1
        run_state["locked_lane"] = max(
            0,
            min(max(0, get_tunnel_count_for_stage(run_state["stage_idx"]) - 1), run_state["locked_lane"]),
        )
        if run_state["stage_idx"] >= run_state["total_questions"]:
            finish_quiz()
        else:
            reset_worm_for_stage()

    def resolve_tunnel_arrival():
        if run_state["finished"] or run_state["total_questions"] == 0 or run_state["resolving_stage"]:
            return

        run_state["resolving_stage"] = True
        try:
            chosen_idx = run_state["locked_lane"]

            if "course:play" not in perms:
                set_toast(f"{roles_label} lacks course:play permission!", "err")
                advance_stage_or_finish()
                refresh_hud()
                update_hud_controls()
                return

            if not active_course or course_status != "PUBLISHED":
                set_toast(f"\"{course_title}\" is {course_status} — needs Admin approval!", "err")
                advance_stage_or_finish()
                refresh_hud()
                update_hud_controls()
                return

            if run_state["stage_idx"] >= run_state["total_questions"]:
                return

            q_obj = questions[run_state["stage_idx"]]
            tunnels = q_obj.get("options") or q_obj.get("tunnels") or []
            letter = LETTERS[chosen_idx] if chosen_idx < len(LETTERS) else str(chosen_idx + 1)
            label = tunnels[chosen_idx] if 0 <= chosen_idx < len(tunnels) else f"Option {chosen_idx + 1}"

            is_correct = False
            try:
                res = courses.check_answer(conn, token, q_obj["id"], chosen_idx)
                is_correct = bool(res.get("correct"))
            except AppError as exc:
                set_toast(str(exc) or "Could not verify answer.", "err")
                advance_stage_or_finish()
                refresh_hud()
                update_hud_controls()
                return

            if is_correct:
                run_state["score"] += 100
                run_state["correct_count"] += 1
                if run_state["score"] > app_state.get("highScore", 0):
                    app_state["highScore"] = run_state["score"]
                app_state["lastScore"] = run_state["score"]
                worm["segments"] = min(MAX_SEGMENTS, worm["segments"] + 1)
                set_toast(f"{letter}! +100 pts ({label})", "ok")
            else:
                set_toast(f"Wrong answer ({letter}: {label})", "err")

            advance_stage_or_finish()
            refresh_hud()
            update_hud_controls()
        finally:
            run_state["resolving_stage"] = False

    def reset_run():
        run_state["score"] = 0
        run_state["correct_count"] = 0
        run_state["stage_idx"] = 0
        run_state["finished"] = False
        run_state["locked_lane"] = 0
        run_state["slowmo_timer"] = 0.0
        run_state["slowmo_triggered_for_stage"] = False
        run_state["dig_boost"] = False
        run_state["resolving_stage"] = False
        worm["segments"] = BASE_SEGMENTS
        worm["mouth_open"] = False
        worm["mode"] = "DIGGING"
        results_modal.visible = False
        reset_worm_for_stage()
        clear_toast()
        refresh_hud()
        if mounted and getattr(page, "controls", None) is not None:
            page.update()

    def worm_wave_y(base_y: float, phase: float, dist_from_head: float) -> float:
        return base_y + math.sin(phase - dist_from_head * 0.05) * 4.0

    def build_current_stage_trail(tail_x: float, tail_y: float, burrow_dark: str, burrow_edge: str):
        pts = [(px, py) for (px, py) in worm["trail"] if px <= tail_x + 2.0]
        if pts:
            pts.append((tail_x, tail_y))
        if len(pts) < 2:
            return []

        elements = [cv.Path.MoveTo(pts[0][0], pts[0][1])]
        for px, py in pts[1:]:
            elements.append(cv.Path.LineTo(px, py))

        return [
            cv.Path(
                elements=elements,
                paint=ft.Paint(
                    color=burrow_edge,
                    stroke_width=19.0,
                    stroke_cap=ft.StrokeCap.ROUND,
                    stroke_join=ft.StrokeJoin.ROUND,
                    style=ft.PaintingStyle.STROKE,
                ),
            ),
            cv.Path(
                elements=elements,
                paint=ft.Paint(
                    color=burrow_dark,
                    stroke_width=14.0,
                    stroke_cap=ft.StrokeCap.ROUND,
                    stroke_join=ft.StrokeJoin.ROUND,
                    style=ft.PaintingStyle.STROKE,
                ),
            ),
        ]

    def build_apple_shapes(ax: float, ay: float):
        return [
            cv.Oval(ax + 1.0, ay - 16.0, 9.0, 5.0, paint=ft.Paint(color="#4ade80")),
            cv.Path(
                elements=[
                    cv.Path.MoveTo(ax, ay - 8.0),
                    cv.Path.LineTo(ax + 1.5, ay - 14.0),
                ],
                paint=ft.Paint(
                    color="#5c3a21",
                    stroke_width=2.5,
                    stroke_cap=ft.StrokeCap.ROUND,
                    style=ft.PaintingStyle.STROKE,
                ),
            ),
            cv.Circle(ax, ay, 10.5, paint=ft.Paint(color="#ef4444")),
            cv.Circle(
                ax,
                ay,
                10.5,
                paint=ft.Paint(color="#7f1d1d", stroke_width=2.0, style=ft.PaintingStyle.STROKE),
            ),
            cv.Circle(ax - 3.5, ay - 3.5, 2.5, paint=ft.Paint(color="#fca5a5")),
        ]

    def render_canvas_shapes():
        w = canvas_width["w"]
        h = canvas_height["h"]
        hy = worm["visual_y"]
        phase = worm["crawl_phase"]

        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        q_obj = questions[run_state["stage_idx"]] if 0 <= run_state["stage_idx"] < len(questions) else {}
        tunnels = q_obj.get("options") or q_obj.get("tunnels") or []
        lane_count = max(len(tunnels), total_lanes)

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

        for i in range(28):
            px = hash1(i * 3.1) * max(100.0, w - 40.0) + 20.0
            py = (horizon_y + 18.0) + hash1(i * 7.7) * max(120.0, h - horizon_y - 60.0)
            shapes.append(
                cv.Circle(px, py, 2.0 + hash1(i * 11.3) * 3.2, paint=ft.Paint(color="#472915"))
            )

        if worm["mode"] != "FINISHED" and not run_state["finished"]:
            shapes.extend(build_current_stage_trail(tail_x, tail_y, burrow_dark, burrow_edge))

        if run_state["slowmo_timer"] > 0.0 and not run_state["dig_boost"]:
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

            if worm["mode"] != "FINISHED" and not run_state["finished"] and run_state["total_questions"] > 0:
                ax, ay = get_apple_pos(w, lane_i)
                shapes.extend(build_apple_shapes(ax, ay))

        num_segments = worm["segments"]
        seg_spacing = 12.0
        segment_points = []
        for i in range(num_segments, 0, -1):
            dist = i * seg_spacing
            sx = head_x - dist
            sy = worm_wave_y(hy, phase, dist)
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

        head_rx = 16.5
        head_ry = 14.0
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
        eye_x = head_x + 4.0
        eye_y = head_y - 4.5
        shapes.append(cv.Circle(eye_x, eye_y, 5.8, paint=ft.Paint(color="#ffffff")))
        shapes.append(
            cv.Circle(
                eye_x,
                eye_y,
                5.8,
                paint=ft.Paint(color=body_outline, stroke_width=1.8, style=ft.PaintingStyle.STROKE),
            )
        )
        shapes.append(cv.Circle(eye_x + 1.8, eye_y + 0.5, 2.8, paint=ft.Paint(color="#1a1614")))
        shapes.append(cv.Circle(eye_x + 0.9, eye_y - 1.1, 1.1, paint=ft.Paint(color="#ffffff")))

        if worm["mouth_open"]:
            shapes.append(
                cv.Oval(
                    head_x + 5.0,
                    head_y + 1.0,
                    11.0,
                    9.5,
                    paint=ft.Paint(color="#4a1515"),
                )
            )
            shapes.append(
                cv.Oval(
                    head_x + 5.0,
                    head_y + 1.0,
                    11.0,
                    9.5,
                    paint=ft.Paint(color=body_outline, stroke_width=2.0, style=ft.PaintingStyle.STROKE),
                )
            )
        else:
            shapes.append(
                cv.Arc(
                    head_x + 2.0,
                    head_y + 2.5,
                    10.0,
                    5.0,
                    start_angle=0.1,
                    sweep_angle=1.3,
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
        reset_worm_for_stage()
        render_canvas_shapes()
        if getattr(page, "controls", None) is not None:
            page.update()

    def on_keyboard(e: ft.KeyboardEvent):
        if not mounted:
            return
        if e.key in ("ArrowUp", "W", "w"):
            lock_step(-1)
        elif e.key in ("ArrowDown", "S", "s"):
            lock_step(1)
        elif e.key in ("Enter", " "):
            start_dig_speedup()

    page.on_resize = on_resize
    page.on_keyboard_event = on_keyboard

    async def game_loop():
        target_fps = 60.0
        dt = 1.0 / target_fps
        refresh_hud()
        reset_worm_for_stage()
        while run_state["running"] and mounted:
            if worm["mode"] != "FINISHED" and not run_state["finished"]:
                w = canvas_width["w"]
                tunnel_x, _ = get_tunnel_geometry(w)
                dist_to_tunnels = tunnel_x - (worm["x"] + 18.0)

                if (
                    run_state["total_questions"] > 0
                    and not run_state["dig_boost"]
                    and not run_state["slowmo_triggered_for_stage"]
                    and dist_to_tunnels <= 190.0
                ):
                    run_state["slowmo_triggered_for_stage"] = True
                    run_state["slowmo_timer"] = 3.0

                if run_state["dig_boost"]:
                    forward_speed = 460.0
                    crawl_rate = 24.0
                elif run_state["slowmo_timer"] > 0.0:
                    run_state["slowmo_timer"] = max(0.0, run_state["slowmo_timer"] - dt)
                    forward_speed = 32.0
                    crawl_rate = 6.0
                else:
                    forward_speed = 135.0
                    crawl_rate = 12.0

                worm["x"] += forward_speed * dt
                worm["crawl_phase"] += dt * crawl_rate

                glide_rate = min(1.0, dt * (16.0 if run_state["dig_boost"] else 11.0))
                worm["y"] += (worm["target_y"] - worm["y"]) * glide_rate
                worm["visual_y"] = worm["y"]

                head_x, head_y = get_worm_head_pos()
                ax, ay = get_apple_pos(w)
                worm["mouth_open"] = (
                    run_state["total_questions"] > 0
                    and math.hypot(ax - head_x, ay - head_y) <= 42.0
                )

                tail_x, tail_y = get_worm_tail_pos()
                if not worm["trail"]:
                    worm["trail"].append((tail_x, tail_y))
                else:
                    last_x, last_y = worm["trail"][-1]
                    if math.hypot(tail_x - last_x, tail_y - last_y) >= 3.5:
                        worm["trail"].append((tail_x, tail_y))

                if run_state["total_questions"] > 0 and (worm["x"] + 18.0) >= tunnel_x:
                    resolve_tunnel_arrival()

            render_canvas_shapes()
            if mounted and getattr(game_canvas, "page", None) is not None:
                try:
                    game_canvas.update()
                except RuntimeError as exc:
                    print(f"Canvas update skipped: {exc}")
            await asyncio.sleep(dt)

    refresh_hud()
    reset_worm_for_stage()
    render_canvas_shapes()
    mounted = True
    page.run_task(game_loop)

    up_hex_btn = build_hexagon_icon_button("up", lambda e: lock_step(-1))
    down_hex_btn = build_hexagon_icon_button("down", lambda e: lock_step(1))
    dig_oblong_btn = ft.Container(
        content=ft.Text(
            "DIG",
            size=13,
            weight=ft.FontWeight.BOLD,
            color="#fbf6ee",
        ),
        bgcolor="#c8564b",
        padding=ft.Padding.symmetric(horizontal=24, vertical=11),
        border_radius=12,
        border=ft.Border.all(2, "#1a1614"),
        on_click=lambda e: start_dig_speedup(),
    )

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
                                content=score_text,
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
                            up_hex_btn,
                            dig_oblong_btn,
                            down_hex_btn,
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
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