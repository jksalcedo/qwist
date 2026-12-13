import asyncio
import flet as ft
from app import config, db
from app.errors import AppError
from app.services import auth
from app.utils.layout import safe_area
from app.validation import clean_username, parse_utc, utc_now

# Palette (same beige + black identity, plus one error color)
BG_BEIGE = "#efe7da"
CARD_WHITE = "#ffffff"
FIELD_BEIGE = "#faf6ef"
INK_BLACK = "#111111"
MUTED_BLACK = "#4a4640"
BORDER_BLACK = "#111111"
SUBTLE_BORDER = "#c9bfa9"
HINT_GREY = "#7c756b"
HOVER_INK = "#2e2b27"
DISABLED_INK = "#8c867a"
ERROR_RED = "#a62b1f"
ERROR_BG = "#fbece8"


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


def _format_timer(seconds: int) -> str:
    mins, secs = divmod(max(0, int(seconds)), 60)
    return f"{mins:02d}:{secs:02d}"


def _read_lockout_state(
    conn, raw_username: str, max_attempts: int, fallback_failures: int
) -> tuple[int, int]:
    """Read failed_login_count and remaining locked_until seconds from users."""
    try:
        norm_username = clean_username(raw_username)
    except AppError:
        return max(0, max_attempts - fallback_failures), 0

    row = conn.execute(
        "SELECT failed_login_count, locked_until FROM users WHERE username = ? COLLATE NOCASE",
        (norm_username,),
    ).fetchone()

    if row is None:
        return max(0, max_attempts - fallback_failures), 0

    failures = int(row["failed_login_count"] or 0)
    locked_until = row["locked_until"]
    lock_seconds = 0

    if locked_until:
        try:
            target = parse_utc(locked_until)
            now = parse_utc(utc_now())
            lock_seconds = max(0, int((target - now).total_seconds()))
        except ValueError:
            lock_seconds = 0

    if lock_seconds > 0:
        return 0, lock_seconds

    return max(0, max_attempts - failures), 0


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


def build_login_view(app_state: dict, navigate):
    try:
        settings = config.get_settings()
        max_attempts = settings.login_max_attempts
        lock_minutes = settings.login_lock_minutes
    except AppError:
        max_attempts = 5
        lock_minutes = 15

    mounted = True
    lockout_remaining = {"seconds": 0, "total": lock_minutes * 60}
    countdown_running = {"active": False}
    local_failures_by_user: dict[str, int] = {}

    # ------------------------------------------------------------------ header
    brand_mark = ft.Container(
        content=ft.Icon(ft.Icons.TERRAIN, color=CARD_WHITE, size=22),
        width=42,
        height=42,
        bgcolor=INK_BLACK,
        border_radius=12,
        alignment=ft.Alignment.CENTER,
    )
    header = ft.Column(
        [
            ft.Row(
                [
                    brand_mark,
                    ft.Column(
                        [
                            ft.Text(
                                "QWIST LMS",
                                size=15,
                                weight=ft.FontWeight.BOLD,
                                color=INK_BLACK,
                            ),
                        ],
                        spacing=0,
                        tight=True,
                    ),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Container(height=10),
            ft.Text("Log in", size=30, weight=ft.FontWeight.BOLD, color=INK_BLACK),
            ft.Text(
                "Enter your username and password to access the cavern.",
                size=13,
                color=MUTED_BLACK,
            ),
        ],
        spacing=4,
        tight=True,
    )

    # ------------------------------------------------------------------ inputs
    username_input = _styled_field(
        label="Username",
        hint_text="Enter your username",
        prefix_icon=ft.Icons.PERSON_OUTLINE,
        autofocus=True,
    )
    password_input = _styled_field(
        label="Password",
        hint_text="Enter your password",
        prefix_icon=ft.Icons.LOCK_OUTLINE,
        password=True,
        can_reveal_password=True,
    )

    # ---------------------------------------------------------------- feedback
    error_msg = ft.Text(
        "",
        size=13,
        color=ERROR_RED,
        weight=ft.FontWeight.BOLD,
    )
    attempts_text = ft.Text("", size=12, color=MUTED_BLACK, visible=False)

    feedback_box = ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.ERROR_OUTLINE, color=ERROR_RED, size=18),
                ft.Column(
                    [error_msg, attempts_text],
                    spacing=2,
                    tight=True,
                    expand=True,
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        bgcolor=ERROR_BG,
        padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        border_radius=12,
        border=ft.Border.all(1.5, ERROR_RED),
        visible=False,
    )

    timer_badge_text = ft.Text(
        _format_timer(lockout_remaining["total"]),
        size=20,
        color=CARD_WHITE,
        weight=ft.FontWeight.BOLD,
    )
    lock_progress = ft.ProgressBar(
        value=1,
        color=BG_BEIGE,
        bgcolor=MUTED_BLACK,
        bar_height=4,
        border_radius=2,
    )
    lock_panel = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(ft.Icons.LOCK_CLOCK, color=CARD_WHITE, size=20),
                        ft.Text(
                            "Too many failed attempts. Try again in",
                            size=12,
                            color=BG_BEIGE,
                            expand=True,
                        ),
                        timer_badge_text,
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                lock_progress,
            ],
            spacing=10,
            tight=True,
        ),
        bgcolor=INK_BLACK,
        padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        border_radius=12,
        visible=False,
    )

    # ------------------------------------------------------------------ button
    submit_label = ft.Text("Log in", size=14, weight=ft.FontWeight.BOLD, color=CARD_WHITE)
    submit_spinner = ft.ProgressRing(
        width=16, height=16, stroke_width=2, color=CARD_WHITE, visible=False
    )
    submit_icon = ft.Icon(ft.Icons.LOGIN, color=CARD_WHITE, size=18)

    submit_btn = ft.Button(
        content=ft.Row(
            [submit_icon, submit_spinner, submit_label],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
            tight=True,
        ),
        height=48,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: INK_BLACK,
                ft.ControlState.HOVERED: HOVER_INK,
                ft.ControlState.DISABLED: DISABLED_INK,
            },
            color=CARD_WHITE,
            elevation=0,
            shape=ft.RoundedRectangleBorder(radius=12),
        ),
    )

    policy_hint = ft.Text(
        f"Accounts lock for {lock_minutes} minutes after {max_attempts} failed attempts.",
        size=11,
        color=HINT_GREY,
        text_align=ft.TextAlign.CENTER,
    )

    # ----------------------------------------------------------------- helpers
    def _safe_update():
        if not mounted:
            return
        for ctrl in (
            feedback_box,
            lock_panel,
            username_input,
            password_input,
            submit_btn,
        ):
            try:
                page = ctrl.page
            except RuntimeError:
                continue
            if page is not None:
                ctrl.update()

    def _set_busy(busy: bool):
        submit_spinner.visible = busy
        submit_icon.visible = not busy
        submit_label.value = "Checking…" if busy else "Log in"
        submit_btn.disabled = busy

    def _show_error(message: str):
        error_msg.value = message
        feedback_box.visible = True

    def _apply_lockout_state(seconds: int):
        lockout_remaining["seconds"] = max(0, int(seconds))
        lockout_remaining["total"] = max(
            lockout_remaining["total"], lockout_remaining["seconds"]
        )
        is_locked = lockout_remaining["seconds"] > 0

        username_input.disabled = is_locked
        password_input.disabled = is_locked
        submit_btn.disabled = is_locked

        if is_locked:
            error_msg.value = "Invalid credentials."
            feedback_box.visible = False  # the lock panel carries the message
            timer_badge_text.value = _format_timer(lockout_remaining["seconds"])
            lock_progress.value = lockout_remaining["seconds"] / lockout_remaining["total"]
            lock_panel.visible = True
        else:
            lock_panel.visible = False

    async def _run_lockout_timer():
        if countdown_running["active"]:
            return
        countdown_running["active"] = True
        try:
            page = getattr(submit_btn, "page", None)
            while mounted and lockout_remaining["seconds"] > 0:
                await asyncio.sleep(1)
                if not mounted or lockout_remaining["seconds"] <= 0:
                    break
                lockout_remaining["seconds"] -= 1
                timer_badge_text.value = _format_timer(lockout_remaining["seconds"])
                lock_progress.value = (
                    lockout_remaining["seconds"] / lockout_remaining["total"]
                )

                if lockout_remaining["seconds"] <= 0:
                    _apply_lockout_state(0)
                    attempts_text.visible = False
                    feedback_box.visible = False

                if page is not None and getattr(page, "controls", None) is not None:
                    page.update()
        finally:
            countdown_running["active"] = False

    # ---------------------------------------------------------------- handlers
    def handle_submit(e):
        if lockout_remaining["seconds"] > 0:
            _apply_lockout_state(lockout_remaining["seconds"])
            _safe_update()
            return

        feedback_box.visible = False
        attempts_text.visible = False
        lock_panel.visible = False

        raw_user = username_input.value or ""
        raw_password = password_input.value or ""
        user_key = raw_user.strip().lower()

        # Empty fields are a form mistake, not a failed login: don't count them.
        if not user_key or not raw_password:
            _show_error("Enter your username and password.")
            _safe_update()
            return

        _set_busy(True)
        _safe_update()

        conn = _get_conn(app_state)

        try:
            session = auth.login(conn, raw_user, raw_password)
        except AppError as exc:
            _set_busy(False)
            local_failures_by_user[user_key] = local_failures_by_user.get(user_key, 0) + 1
            attempts_left, lock_secs = _read_lockout_state(
                conn,
                raw_user,
                max_attempts,
                local_failures_by_user[user_key],
            )

            if lock_secs == 0 and attempts_left == 0:
                lock_secs = lock_minutes * 60

            _show_error(str(exc) or "Invalid credentials.")

            if lock_secs > 0:
                _apply_lockout_state(lock_secs)
                page = getattr(submit_btn, "page", None)
                if page is not None and not countdown_running["active"]:
                    page.run_task(_run_lockout_timer)
            else:
                unit = "attempt" if attempts_left == 1 else "attempts"
                attempts_text.value = f"{attempts_left} {unit} left before lockout"
                attempts_text.color = ERROR_RED if attempts_left <= 2 else MUTED_BLACK
                attempts_text.visible = True

            _safe_update()
            return
        except Exception:
            _set_busy(False)
            _safe_update()
            raise

        nonlocal mounted
        mounted = False
        local_failures_by_user.pop(user_key, None)
        app_state["token"] = session["token"]
        app_state["session"] = session
        app_state["current_user"] = session["user"]
        app_state["currentUserId"] = session["user_id"]
        navigate(
            "change_password" if session.get("must_change_password") else "menu"
        )

    submit_btn.on_click = handle_submit
    username_input.on_submit = handle_submit
    password_input.on_submit = handle_submit

    # ------------------------------------------------------------------ layout
    form_column = ft.Column(
        [
            header,
            ft.Container(height=6),
            username_input,
            password_input,
            feedback_box,
            lock_panel,
            submit_btn,
            policy_hint,
        ],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        spacing=14,
        tight=True,
    )

    card = ft.Container(
        content=form_column,
        padding=ft.Padding.symmetric(horizontal=30, vertical=32),
        bgcolor=CARD_WHITE,
        border_radius=24,
        border=ft.Border.all(2, BORDER_BLACK),
        # Hard offset shadow: matches the black-outline look instead of a soft blur
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=0,
            color=INK_BLACK,
            offset=ft.Offset(6, 6),
        ),
    )

    # ResponsiveRow keeps the card readable on narrow windows (the old fixed
    # width=520 would overflow) and the outer Column scrolls on short ones.
    shell = ft.Column(
        [
            ft.ResponsiveRow(
                [
                    ft.Container(
                        content=card,
                        col={"xs": 12, "sm": 9, "md": 7, "lg": 5, "xl": 4, "xxl": 3},
                    )
                ],
                alignment=ft.MainAxisAlignment.CENTER,
            )
        ],
        alignment=ft.MainAxisAlignment.CENTER,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    return ft.Container(
        content=safe_area(shell),
        bgcolor=BG_BEIGE,
        expand=True,
        padding=24,
    )