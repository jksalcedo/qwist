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

# UI palette (shared with the login and menu views)
INK_BLACK = "#111111"
CARD_WHITE = "#ffffff"
PANEL_BEIGE = "#fbf6ee"
FIELD_BEIGE = "#faf6ef"
MUTED_BLACK = "#4a4640"
SUBTLE_BORDER = "#c9bfa9"
HOVER_INK = "#2e2b27"
OK_GREEN = "#1f6b42"
ERR_RED = "#a62b1f"
TOAST_INK = "#29221e"
LOCK_YELLOW = "#facc15"
DIG_RED = "#b8453a"
DIG_RED_HOVER = "#cc5246"


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


def _truncate(text: str, limit: int) -> str:
    text = str(text)
    return text if len(text) <= limit else text[: max(1, limit - 1)].rstrip() + "…"


def _hud_pill(content: ft.Control, bgcolor: str = CARD_WHITE) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=bgcolor,
        padding=ft.Padding.symmetric(horizontal=10, vertical=5),
        border_radius=20,
        border=ft.Border.all(2, INK_BLACK),
    )


def _stat_tile(label: str, value: ft.Text) -> ft.Container:
    return ft.Container(
        content=ft.Column(
            [ft.Text(label, size=12, color=MUTED_BLACK), value],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=2,
            tight=True,
        ),
        bgcolor=CARD_WHITE,
        padding=ft.Padding.symmetric(horizontal=8, vertical=10),
        border_radius=14,
        border=ft.Border.all(1.5, SUBTLE_BORDER),
        expand=True,
    )


def build_hexagon_icon_button(
    direction: str, on_click, tooltip: str = "", size: float = 52.0
):
    """Build a textless hexagon button pointing 'up' or 'down' in the game palette."""
    cx = size * 0.5
    cy = size * 0.5
    r = size * 0.385
    rot = -math.pi * 0.5 if direction == "up" else math.pi * 0.5

    pts = []
    for i in range(6):
        ang = rot + i * (math.pi / 3.0)
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))

    scale = size / 52.0
    tip_offset = (-5.5 if direction == "up" else 5.5) * scale
    base_offset = (5.0 if direction == "up" else -5.0) * scale
    wing = 5.0 * scale

    arrow_path = cv.Path(
        elements=[
            cv.Path.MoveTo(cx, cy + tip_offset),
            cv.Path.LineTo(cx - wing, cy + base_offset),
            cv.Path.MoveTo(cx, cy + tip_offset),
            cv.Path.LineTo(cx + wing, cy + base_offset),
            cv.Path.MoveTo(cx, cy + tip_offset),
            cv.Path.LineTo(cx, cy - base_offset),
        ],
        paint=ft.Paint(
            color=INK_BLACK,
            stroke_width=2.4,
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
            color=PANEL_BEIGE,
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
            color=INK_BLACK,
            stroke_width=2.2,
            stroke_join=ft.StrokeJoin.ROUND,
            style=ft.PaintingStyle.STROKE,
        ),
    )

    return ft.Container(
        content=cv.Canvas(
            shapes=[hex_path, hex_border, arrow_path], width=size, height=size
        ),
        width=size,
        height=size,
        tooltip=tooltip or None,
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
    selected_course_id = app_state.get("activeQuizId") or app_state.get(
        "activeFolderId"
    )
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

    course_title = (
        active_course.get("title", "Course") if active_course else "No Course Selected"
    )
    course_status = active_course.get("status", "DRAFT") if active_course else "DRAFT"

    seed = 1337 + secrets.randbelow(99999 - 1337 + 1)
    mounted = False

    def is_mobile_platform() -> bool:
        platform = getattr(page, "platform", None)
        if platform is not None and hasattr(platform, "is_mobile"):
            try:
                return bool(platform.is_mobile())
            except Exception:
                pass
        return str(platform).lower() in ("android", "ios", "pageplatform.android", "pageplatform.ios")

    async def lock_mobile_landscape():
        if not is_mobile_platform():
            return
        if hasattr(page, "set_allowed_device_orientations") and hasattr(
            ft, "DeviceOrientation"
        ):
            try:
                await page.set_allowed_device_orientations(
                    [
                        ft.DeviceOrientation.LANDSCAPE_LEFT,
                        ft.DeviceOrientation.LANDSCAPE_RIGHT,
                    ]
                )
            except Exception:
                pass

    async def restore_mobile_orientations():
        if not is_mobile_platform():
            return
        if hasattr(page, "set_allowed_device_orientations") and hasattr(
            ft, "DeviceOrientation"
        ):
            try:
                await page.set_allowed_device_orientations(list(ft.DeviceOrientation))
            except Exception:
                pass

    page.run_task(lock_mobile_landscape)

    def get_tunnel_count_for_stage(stage_idx: int) -> int:
        if 0 <= stage_idx < len(questions):
            tunnels = (
                questions[stage_idx].get("options")
                or questions[stage_idx].get("tunnels")
                or []
            )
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

    canvas_width = {"w": max(320.0, float(page.width or 960))}
    canvas_height = {"h": max(320.0, float(page.height or 600))}

    def is_compact_landscape() -> bool:
        w, h = canvas_width["w"], canvas_height["h"]
        return w > h and h < 520.0

    def get_tunnel_geometry(w: float):
        if w < 520.0:
            # Portrait phone fallback
            tunnel_w = max(135.0, w * 0.42)
            tunnel_x = max(145.0, w - tunnel_w - 12.0)
            return tunnel_x, tunnel_w
        tunnel_w = min(290.0, max(180.0, w * 0.30))
        tunnel_x = max(240.0, w - tunnel_w - 18.0)
        return tunnel_x, tunnel_w

    def get_start_x(w: float) -> float:
        if w < 520.0:
            return max(95.0, w * 0.24)
        return min(220.0, max(140.0, w * 0.21))

    def get_horizon_y(h: float) -> float:
        if is_compact_landscape():
            return max(88.0, min(124.0, h * 0.25))
        return max(130.0, min(195.0, h * 0.28))

    def get_lane_y(lane_idx: int, total_lanes: int) -> float:
        h = canvas_height["h"]
        horizon_y = get_horizon_y(h)
        if is_compact_landscape():
            top_y = horizon_y + 34.0
            bottom_y = max(top_y + 76.0, h - 56.0)
        else:
            top_y = max(horizon_y + 65.0, h * 0.43)
            bottom_y = min(h - 115.0, h * 0.80)
        if total_lanes <= 1:
            return (top_y + bottom_y) * 0.5
        span = max(76.0, bottom_y - top_y)
        step = span / (total_lanes - 1)
        return top_y + lane_idx * step

    worm = {
        "x": get_start_x(canvas_width["w"]),
        "y": 240.0,
        "target_y": 240.0,
        "visual_y": 240.0,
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
        return tunnel_x - 22.0, lane_y

    def leave_view(target: str):
        run_state["running"] = False
        page.on_resize = None
        page.on_keyboard_event = None
        page.run_task(restore_mobile_orientations)
        navigate(target)

    def hash1(n: float) -> float:
        x = math.sin(n * 127.1 + seed * 0.13) * 43758.5453123
        return x - math.floor(x)

    # ------------------------------------------------------------ HUD controls
    actor_dot = ft.Container(
        width=9,
        height=9,
        border_radius=5,
        bgcolor="#2e8b57",
    )
    actor_text = ft.Text(
        f"{current_user.get('display_name') or current_user.get('username')} • {roles_label}",
        size=11,
        weight=ft.FontWeight.W_600,
        color=INK_BLACK,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    actor_pill = _hud_pill(ft.Row([actor_dot, actor_text], spacing=6, tight=True))

    score_text = ft.Text(
        "0 pts", size=12, weight=ft.FontWeight.BOLD, color=INK_BLACK
    )
    course_title_text = ft.Text(
        course_title,
        size=11,
        color=MUTED_BLACK,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
        expand=True,
    )
    quiz_meta_text = ft.Text(
        f"Q1 / {max(1, len(questions))}",
        size=11,
        weight=ft.FontWeight.BOLD,
        color=INK_BLACK,
    )
    quiz_progress = ft.ProgressBar(
        value=0,
        color=INK_BLACK,
        bgcolor=SUBTLE_BORDER,
        bar_height=5,
        border_radius=3,
    )
    question_text = ft.Text(
        questions[0]["prompt"] if questions else "No questions in this course.",
        size=15,
        weight=ft.FontWeight.BOLD,
        color=INK_BLACK,
        text_align=ft.TextAlign.CENTER,
        max_lines=2,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    locked_badge_text = ft.Text(
        "Tunnel A",
        size=11,
        weight=ft.FontWeight.BOLD,
        color=INK_BLACK,
    )
    toast_icon = ft.Icon(ft.Icons.INFO_OUTLINE, size=15, color=PANEL_BEIGE)
    toast_text = ft.Text(
        "",
        size=12,
        weight=ft.FontWeight.W_500,
        color=PANEL_BEIGE,
        text_align=ft.TextAlign.CENTER,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    toast_pill = ft.Container(
        content=ft.Row(
            [toast_icon, toast_text],
            spacing=6,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=TOAST_INK,
        padding=ft.Padding.symmetric(horizontal=14, vertical=7),
        border_radius=20,
        border=ft.Border.all(2, INK_BLACK),
        visible=False,
    )

    # ----------------------------------------------------------- results modal
    res_course_label = ft.Text(
        "", size=12, color=MUTED_BLACK, text_align=ft.TextAlign.CENTER
    )
    res_subtitle = ft.Text(
        "", size=13, color=MUTED_BLACK, text_align=ft.TextAlign.CENTER
    )
    res_score = ft.Text("0 pts", size=18, weight=ft.FontWeight.BOLD, color=INK_BLACK)
    res_questions = ft.Text(
        "0 / 0", size=18, weight=ft.FontWeight.BOLD, color=INK_BLACK
    )
    res_best = ft.Text("0 pts", size=18, weight=ft.FontWeight.BOLD, color=INK_BLACK)

    results_card = ft.Container(
        content=ft.Column(
            [
                ft.Column(
                    [
                        res_course_label,
                        ft.Text(
                            "Run complete",
                            size=24,
                            weight=ft.FontWeight.BOLD,
                            color=INK_BLACK,
                        ),
                        res_subtitle,
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=3,
                    tight=True,
                ),
                ft.Row(
                    [
                        _stat_tile("Score", res_score),
                        _stat_tile("Correct", res_questions),
                        _stat_tile("Best score", res_best),
                    ],
                    spacing=8,
                ),
                ft.Row(
                    [
                        ft.Button(
                            "Dig again",
                            icon=ft.Icons.REPLAY,
                            height=44,
                            expand=True,
                            style=ft.ButtonStyle(
                                bgcolor={
                                    ft.ControlState.DEFAULT: INK_BLACK,
                                    ft.ControlState.HOVERED: HOVER_INK,
                                },
                                color=CARD_WHITE,
                                icon_color=CARD_WHITE,
                                elevation=0,
                                shape=ft.RoundedRectangleBorder(radius=12),
                            ),
                            on_click=lambda e: reset_run(),
                        ),
                        ft.OutlinedButton(
                            "Back to menu",
                            height=44,
                            expand=True,
                            style=ft.ButtonStyle(
                                bgcolor={
                                    ft.ControlState.DEFAULT: CARD_WHITE,
                                    ft.ControlState.HOVERED: FIELD_BEIGE,
                                },
                                color=INK_BLACK,
                                side=ft.BorderSide(1.5, INK_BLACK),
                                shape=ft.RoundedRectangleBorder(radius=12),
                            ),
                            on_click=lambda e: leave_view("menu"),
                        ),
                    ],
                    spacing=10,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=14,
            tight=True,
        ),
        padding=ft.Padding.symmetric(horizontal=22, vertical=20),
        bgcolor=PANEL_BEIGE,
        border_radius=24,
        border=ft.Border.all(2, INK_BLACK),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=0,
            color=INK_BLACK,
            offset=ft.Offset(6, 6),
        ),
    )

    results_modal = ft.Container(
        content=ft.ResponsiveRow(
            [
                ft.Container(
                    content=results_card,
                    col={"xs": 12, "sm": 9, "md": 7, "lg": 5, "xl": 4},
                )
            ],
            alignment=ft.MainAxisAlignment.CENTER,
        ),
        visible=False,
        bgcolor="#66000000",
        expand=True,
        padding=16,
        alignment=ft.Alignment.CENTER,
    )

    game_canvas = cv.Canvas(shapes=[], expand=True)

    # ---------------------------------------------------------------- controls
    up_hex_btn = build_hexagon_icon_button(
        "up", lambda e: lock_step(-1), tooltip="Previous tunnel (Up arrow or W)"
    )
    down_hex_btn = build_hexagon_icon_button(
        "down", lambda e: lock_step(1), tooltip="Next tunnel (Down arrow or S)"
    )
    dig_oblong_btn = ft.Container(
        content=ft.Row(
            [
                ft.Icon(
                    ft.Icons.KEYBOARD_DOUBLE_ARROW_RIGHT, size=20, color=CARD_WHITE
                ),
                ft.Text("Dig", size=14, weight=ft.FontWeight.BOLD, color=CARD_WHITE),
            ],
            spacing=6,
            tight=True,
            alignment=ft.MainAxisAlignment.CENTER,
        ),
        bgcolor=DIG_RED,
        padding=ft.Padding.symmetric(horizontal=24, vertical=11),
        border_radius=14,
        border=ft.Border.all(2, INK_BLACK),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=0,
            color=INK_BLACK,
            offset=ft.Offset(3, 3),
        ),
        ink=True,
        tooltip="Dig faster (Enter or Space)",
        on_click=lambda e: start_dig_speedup(),
    )

    controls_hint = ft.Text(
        "Up and Down choose a tunnel. Enter speeds up the dig.",
        size=11,
        color="#f5d0a9",
        text_align=ft.TextAlign.CENTER,
    )

    menu_btn = ft.OutlinedButton(
        "Menu",
        icon=ft.Icons.ARROW_BACK,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: CARD_WHITE,
                ft.ControlState.HOVERED: FIELD_BEIGE,
            },
            color=INK_BLACK,
            icon_color=INK_BLACK,
            side=ft.BorderSide(2, INK_BLACK),
            shape=ft.RoundedRectangleBorder(radius=20),
        ),
        on_click=lambda e: leave_view("menu"),
    )

    question_card = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [course_title_text, quiz_meta_text],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                quiz_progress,
                question_text,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=6,
            tight=True,
        ),
        bgcolor=PANEL_BEIGE,
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        border_radius=18,
        border=ft.Border.all(2, INK_BLACK),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=0,
            color=INK_BLACK,
            offset=ft.Offset(3, 3),
        ),
    )

    # Desktop/tablet question row vs inline mobile landscape question slot
    inline_question_slot = ft.Container(
        content=question_card,
        expand=True,
        visible=False,
    )
    standalone_question_row = ft.ResponsiveRow(
        [
            ft.Container(
                content=question_card,
                col={"xs": 12, "sm": 11, "md": 9, "lg": 7, "xl": 6},
            )
        ],
        alignment=ft.MainAxisAlignment.CENTER,
    )

    status_pills_row = ft.Row(
        [
            _hud_pill(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.LOCK_OUTLINE, size=14, color=INK_BLACK),
                        locked_badge_text,
                    ],
                    spacing=5,
                    tight=True,
                ),
                bgcolor=LOCK_YELLOW,
            ),
            _hud_pill(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.STAR_ROUNDED, size=16, color="#c98a00"),
                        score_text,
                    ],
                    spacing=5,
                    tight=True,
                )
            ),
        ],
        spacing=6,
        tight=True,
    )

    top_row = ft.Row(
        [
            ft.Row(
                [menu_btn, actor_pill],
                spacing=6,
                tight=True,
            ),
            inline_question_slot,
            status_pills_row,
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.START,
        spacing=10,
    )

    # Bottom controls adapt between:
    # - Compact mobile landscape: left thumb (Up/Down) + center toast + right thumb (Dig)
    # - Standard desktop/tablet: centered arcade cluster + hint
    compact_bottom_row = ft.Row(
        [
            ft.Row([up_hex_btn, down_hex_btn], spacing=10, tight=True),
            ft.Container(
                content=ft.Row([toast_pill], alignment=ft.MainAxisAlignment.CENTER),
                expand=True,
            ),
            dig_oblong_btn,
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.END,
        visible=False,
    )

    standard_bottom_col = ft.Column(
        [
            ft.Row([toast_pill], alignment=ft.MainAxisAlignment.CENTER),
            ft.Row(
                [up_hex_btn, dig_oblong_btn, down_hex_btn],
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=14,
            ),
            ft.Row([controls_hint], alignment=ft.MainAxisAlignment.CENTER),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        spacing=8,
        tight=True,
    )

    hud_padding_container = ft.Container(
        padding=16,
        expand=True,
    )

    def apply_responsive_hud():
        compact = is_compact_landscape()
        actor_pill.visible = not compact
        inline_question_slot.visible = compact
        standalone_question_row.visible = not compact
        compact_bottom_row.visible = compact
        standard_bottom_col.visible = not compact
        question_text.size = 13 if compact else 16
        question_text.max_lines = 2 if compact else 3
        hud_padding_container.padding = (
            ft.Padding.symmetric(horizontal=14, vertical=8) if compact else 16
        )

    def update_hud_controls():
        if not mounted:
            return
        for ctrl in (
            score_text,
            quiz_meta_text,
            quiz_progress,
            question_text,
            locked_badge_text,
            toast_icon,
            toast_text,
            toast_pill,
            results_modal,
        ):
            if getattr(ctrl, "page", None) is not None:
                try:
                    ctrl.update()
                except RuntimeError:
                    pass

    def set_toast(msg: str, kind: str = "info"):
        run_state["status_msg"] = msg
        run_state["status_kind"] = kind
        toast_text.value = msg
        toast_pill.visible = bool(msg)
        toast_text.color = CARD_WHITE if kind in ("err", "ok") else PANEL_BEIGE
        toast_icon.color = toast_text.color
        if kind == "err":
            toast_pill.bgcolor = ERR_RED
            toast_icon.icon = ft.Icons.ERROR_OUTLINE
        elif kind == "ok":
            toast_pill.bgcolor = OK_GREEN
            toast_icon.icon = ft.Icons.CHECK_CIRCLE_OUTLINE
        else:
            toast_pill.bgcolor = TOAST_INK
            toast_icon.icon = ft.Icons.INFO_OUTLINE

    def clear_toast():
        set_toast("", "info")

    def sync_worm_target():
        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        run_state["locked_lane"] = max(
            0, min(total_lanes - 1, run_state["locked_lane"])
        )
        worm["target_y"] = get_lane_y(run_state["locked_lane"], total_lanes)
        letter = (
            LETTERS[run_state["locked_lane"]]
            if run_state["locked_lane"] < len(LETTERS)
            else str(run_state["locked_lane"] + 1)
        )
        locked_badge_text.value = f"Tunnel {letter}"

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
            f"Q{q_num}/{run_state['total_questions']}"
            if is_compact_landscape()
            else f"Question {q_num} of {run_state['total_questions']}"
        )
        total_q = run_state["total_questions"]
        quiz_progress.value = (
            min(run_state["stage_idx"], total_q) / total_q if total_q > 0 else 0
        )
        if (
            run_state["total_questions"] > 0
            and run_state["stage_idx"] < run_state["total_questions"]
        ):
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
        if (
            run_state["finished"]
            or run_state["total_questions"] == 0
            or run_state["dig_boost"]
        ):
            return
        run_state["dig_boost"] = True
        run_state["slowmo_timer"] = 0.0

    def finish_quiz():
        worm["mode"] = "FINISHED"
        worm["mouth_open"] = False
        worm["trail"] = []
        run_state["dig_boost"] = False
        run_state["finished"] = True
        res_course_label.value = course_title
        res_subtitle.value = (
            f"Answered {run_state['correct_count']} of {run_state['total_questions']} correctly."
        )
        res_score.value = f"{run_state['score']} pts"
        res_questions.value = (
            f"{run_state['correct_count']} / {run_state['total_questions']}"
        )
        res_best.value = f"{app_state.get('highScore', 0)} pts"
        results_modal.visible = True

    def advance_stage_or_finish():
        run_state["stage_idx"] += 1
        run_state["locked_lane"] = max(
            0,
            min(
                max(0, get_tunnel_count_for_stage(run_state["stage_idx"]) - 1),
                run_state["locked_lane"],
            ),
        )
        if run_state["stage_idx"] >= run_state["total_questions"]:
            finish_quiz()
        else:
            reset_worm_for_stage()

    def resolve_tunnel_arrival():
        if (
            run_state["finished"]
            or run_state["total_questions"] == 0
            or run_state["resolving_stage"]
        ):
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
                set_toast(
                    f'"{course_title}" is {course_status} — needs Admin approval!',
                    "err",
                )
                advance_stage_or_finish()
                refresh_hud()
                update_hud_controls()
                return

            if run_state["stage_idx"] >= run_state["total_questions"]:
                return

            q_obj = questions[run_state["stage_idx"]]
            tunnels = q_obj.get("options") or q_obj.get("tunnels") or []
            letter = (
                LETTERS[chosen_idx]
                if chosen_idx < len(LETTERS)
                else str(chosen_idx + 1)
            )
            label = (
                tunnels[chosen_idx]
                if 0 <= chosen_idx < len(tunnels)
                else f"Option {chosen_idx + 1}"
            )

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

    def build_current_stage_trail(
        tail_x: float, tail_y: float, burrow_dark: str, burrow_edge: str
    ):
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
                paint=ft.Paint(
                    color="#7f1d1d", stroke_width=2.0, style=ft.PaintingStyle.STROKE
                ),
            ),
            cv.Circle(ax - 3.5, ay - 3.5, 2.5, paint=ft.Paint(color="#fca5a5")),
        ]

    def render_canvas_shapes():
        w = canvas_width["w"]
        h = canvas_height["h"]
        hy = worm["visual_y"]
        phase = worm["crawl_phase"]

        total_lanes = get_tunnel_count_for_stage(run_state["stage_idx"])
        q_obj = (
            questions[run_state["stage_idx"]]
            if 0 <= run_state["stage_idx"] < len(questions)
            else {}
        )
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

        horizon_y = get_horizon_y(h)
        band_h = 16.0 if is_compact_landscape() else 24.0

        shapes = [
            cv.Rect(0, horizon_y, w, h - horizon_y, paint=ft.Paint(color=subsoil_main)),
            cv.Rect(
                0,
                horizon_y + (h - horizon_y) * 0.45,
                w,
                (h - horizon_y) * 0.55,
                paint=ft.Paint(color=subsoil_deep),
            ),
            cv.Rect(0, 0, w, horizon_y - band_h, paint=ft.Paint(color=grass_top)),
            cv.Rect(
                0,
                horizon_y - band_h,
                w,
                band_h,
                paint=ft.Paint(color=topsoil_band),
            ),
        ]

        for i in range(28):
            px = hash1(i * 3.1) * max(100.0, w - 40.0) + 20.0
            py = (horizon_y + 14.0) + hash1(i * 7.7) * max(
                80.0, h - horizon_y - 40.0
            )
            shapes.append(
                cv.Circle(
                    px,
                    py,
                    2.0 + hash1(i * 11.3) * 3.2,
                    paint=ft.Paint(color="#472915"),
                )
            )

        if worm["mode"] != "FINISHED" and not run_state["finished"]:
            shapes.extend(
                build_current_stage_trail(tail_x, tail_y, burrow_dark, burrow_edge)
            )

        if run_state["slowmo_timer"] > 0.0 and not run_state["dig_boost"]:
            sm_x = max(16.0, head_x - 42.0)
            sm_y = max(horizon_y + 8.0, head_y - 42.0)
            shapes.append(
                cv.Rect(
                    sm_x - 8.0,
                    sm_y - 4.0,
                    100.0,
                    22.0,
                    border_radius=11,
                    paint=ft.Paint(color=TOAST_INK),
                )
            )
            shapes.append(
                cv.Text(
                    sm_x,
                    sm_y,
                    f"Slow-mo {run_state['slowmo_timer']:.1f}s",
                    style=ft.TextStyle(
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color="#fde047",
                    ),
                )
            )

        tunnel_x, tunnel_w = get_tunnel_geometry(w)
        box_h = 32.0 if is_compact_landscape() else 38.0
        half_h = box_h * 0.5
        label_limit = max(8, int((tunnel_w - 56.0) / 7.0))

        for lane_i in range(lane_count):
            ly = get_lane_y(lane_i, lane_count)
            is_locked = lane_i == run_state["locked_lane"]
            letter = LETTERS[lane_i] if lane_i < len(LETTERS) else str(lane_i + 1)
            answer_label = _truncate(
                tunnels[lane_i] if lane_i < len(tunnels) else f"Option {letter}",
                label_limit,
            )

            shapes.append(
                cv.Rect(
                    tunnel_x,
                    ly - half_h,
                    tunnel_w,
                    box_h,
                    border_radius=10,
                    paint=ft.Paint(color="#fef3c7" if is_locked else "#3f2412"),
                )
            )
            shapes.append(
                cv.Rect(
                    tunnel_x,
                    ly - half_h,
                    tunnel_w,
                    box_h,
                    border_radius=10,
                    paint=ft.Paint(
                        color=LOCK_YELLOW if is_locked else INK_BLACK,
                        stroke_width=3.0 if is_locked else 2.0,
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Circle(
                    tunnel_x + 19,
                    ly,
                    10.5,
                    paint=ft.Paint(color=INK_BLACK if is_locked else "#6b4a2f"),
                )
            )
            shapes.append(
                cv.Text(
                    tunnel_x + 15,
                    ly - 7,
                    letter,
                    style=ft.TextStyle(
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color="#fef3c7" if is_locked else "#f5d0a9",
                    ),
                )
            )
            shapes.append(
                cv.Text(
                    tunnel_x + 38,
                    ly - 8,
                    answer_label,
                    style=ft.TextStyle(
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color=INK_BLACK if is_locked else "#f5d0a9",
                    ),
                )
            )

            if (
                worm["mode"] != "FINISHED"
                and not run_state["finished"]
                and run_state["total_questions"] > 0
            ):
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
                    paint=ft.Paint(
                        color=body_shade,
                        stroke_width=3.2,
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )
            shapes.append(
                cv.Circle(
                    sx,
                    sy,
                    rad,
                    paint=ft.Paint(
                        color=body_outline,
                        stroke_width=2.2,
                        style=ft.PaintingStyle.STROKE,
                    ),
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
                paint=ft.Paint(
                    color=body_outline,
                    stroke_width=2.5,
                    style=ft.PaintingStyle.STROKE,
                ),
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
                paint=ft.Paint(
                    color=body_outline,
                    stroke_width=1.8,
                    style=ft.PaintingStyle.STROKE,
                ),
            )
        )
        shapes.append(
            cv.Circle(
                eye_x + 1.8, eye_y + 0.5, 2.8, paint=ft.Paint(color="#1a1614")
            )
        )
        shapes.append(
            cv.Circle(
                eye_x + 0.9, eye_y - 1.1, 1.1, paint=ft.Paint(color="#ffffff")
            )
        )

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
                    paint=ft.Paint(
                        color=body_outline,
                        stroke_width=2.0,
                        style=ft.PaintingStyle.STROKE,
                    ),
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
                    paint=ft.Paint(
                        color=body_outline,
                        stroke_width=2.0,
                        style=ft.PaintingStyle.STROKE,
                    ),
                )
            )

        game_canvas.shapes = shapes

    def on_resize(e):
        if not mounted:
            return
        old_w = canvas_width["w"]
        old_start = get_start_x(old_w)
        old_tunnel_x, _ = get_tunnel_geometry(old_w)
        old_span = max(1.0, old_tunnel_x - old_start)
        progress_ratio = max(0.0, min(0.95, (worm["x"] - old_start) / old_span))

        canvas_width["w"] = max(320.0, float(page.width or 960))
        canvas_height["h"] = max(320.0, float(page.height or 600))

        new_start = get_start_x(canvas_width["w"])
        new_tunnel_x, _ = get_tunnel_geometry(canvas_width["w"])
        worm["x"] = new_start + progress_ratio * max(1.0, new_tunnel_x - new_start)
        worm["trail"] = []

        apply_responsive_hud()
        refresh_hud()
        worm["y"] = worm["target_y"]
        worm["visual_y"] = worm["target_y"]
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
                    run_state["slowmo_timer"] = max(
                        0.0, run_state["slowmo_timer"] - dt
                    )
                    forward_speed = 32.0
                    crawl_rate = 6.0
                else:
                    forward_speed = 135.0
                    crawl_rate = 12.0

                worm["x"] += forward_speed * dt
                worm["crawl_phase"] += dt * crawl_rate

                glide_rate = min(
                    1.0, dt * (16.0 if run_state["dig_boost"] else 11.0)
                )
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

                if (
                    run_state["total_questions"] > 0
                    and (worm["x"] + 18.0) >= tunnel_x
                ):
                    resolve_tunnel_arrival()

            render_canvas_shapes()
            if mounted and getattr(game_canvas, "page", None) is not None:
                try:
                    game_canvas.update()
                except RuntimeError:
                    pass
            await asyncio.sleep(dt)

    apply_responsive_hud()
    refresh_hud()
    reset_worm_for_stage()
    render_canvas_shapes()
    mounted = True
    page.run_task(game_loop)

    hud_padding_container.content = ft.Column(
        [
            top_row,
            standalone_question_row,
            ft.Container(expand=True),
            compact_bottom_row,
            standard_bottom_col,
        ],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        expand=True,
        spacing=8,
    )

    return ft.Stack(
        [
            game_canvas,
            hud_padding_container,
            results_modal,
        ],
        expand=True,
    )