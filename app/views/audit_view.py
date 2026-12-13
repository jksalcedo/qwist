import flet as ft
from app import db
from app.errors import AppError
from app.services import audit as audit_service
from app.services import auth
from app.utils.layout import safe_area

PAGE_SIZE = 50

# Palette (shared with the other views)
BG_BEIGE = "#efe7da"
CARD_WHITE = "#ffffff"
FIELD_BEIGE = "#faf6ef"
INK_BLACK = "#111111"
MUTED_BLACK = "#4a4640"
SUBTLE_BORDER = "#c9bfa9"
HINT_GREY = "#7c756b"
HOVER_INK = "#2e2b27"
OK_FG = "#1f5a37"
OK_BG = "#dcebdd"
ERROR_FG = "#a62b1f"
ERROR_BG = "#fbece8"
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


def _tab_style(active: bool) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        bgcolor={
            ft.ControlState.DEFAULT: INK_BLACK if active else CARD_WHITE,
            ft.ControlState.HOVERED: HOVER_INK if active else FIELD_BEIGE,
        },
        color=CARD_WHITE if active else INK_BLACK,
        elevation=0,
        side=ft.BorderSide(1.5, INK_BLACK),
        shape=ft.RoundedRectangleBorder(radius=999),
    )


def _stat_card(
    label: str, value: ft.Text, sub: ft.Text, col: dict
) -> ft.Container:
    return ft.Container(
        content=ft.Column(
            [ft.Text(label, size=12, color=MUTED_BLACK), value, sub],
            spacing=2,
            tight=True,
        ),
        bgcolor=CARD_WHITE,
        padding=ft.Padding.symmetric(horizontal=18, vertical=14),
        border_radius=16,
        border=ft.Border.all(2, INK_BLACK),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=0,
            color=INK_BLACK,
            offset=ft.Offset(3, 3),
        ),
        col=col,
    )


def build_audit_view(app_state: dict, navigate):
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
    can_read_audit = "audit:read" in perms
    can_verify_audit = "audit:verify" in perms

    filter_state = {"decision": "ALL"}
    visible = {"n": PAGE_SIZE}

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

    menu_btn = ft.OutlinedButton(
        "Menu",
        icon=ft.Icons.ARROW_BACK,
        style=_outline_style(),
        on_click=lambda e: navigate("menu"),
    )

    title_block = ft.Column(
        [
            ft.Text("Audit log", size=30, weight=ft.FontWeight.BOLD, color=INK_BLACK),
            ft.Text(
                "Review every access decision and check that the log hasn't been altered.",
                size=13,
                color=MUTED_BLACK,
            ),
        ],
        spacing=4,
        tight=True,
    )

    # Stacks on phones (xs/sm), sits on a single bar on tablet/desktop (md+)
    header_section = ft.ResponsiveRow(
        [
            ft.Container(
                content=title_block,
                col={"xs": 12, "md": 7},
            ),
            ft.Container(
                content=ft.Row(
                    [menu_btn, user_block],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                col={"xs": 12, "md": 5},
            ),
        ],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        run_spacing=12,
    )

    # ------------------------------------------------------------- summary cards
    total_count_text = ft.Text("0", size=26, weight=ft.FontWeight.BOLD, color=INK_BLACK)
    allow_count_text = ft.Text("0", size=26, weight=ft.FontWeight.BOLD, color=OK_FG)
    deny_count_text = ft.Text("0", size=26, weight=ft.FontWeight.BOLD, color=ERROR_FG)
    total_sub_text = ft.Text("", size=11, color=MUTED_BLACK)
    allow_sub_text = ft.Text("", size=11, color=MUTED_BLACK)
    deny_sub_text = ft.Text("", size=11, color=MUTED_BLACK)

    # Phones: stacked (12) | Tablets: 3-across (4) | Desktop sidebar: stacked (12)
    card_col = {"xs": 12, "sm": 4, "lg": 12}
    metrics_row = ft.ResponsiveRow(
        [
            _stat_card("Total events", total_count_text, total_sub_text, card_col),
            _stat_card("Allowed", allow_count_text, allow_sub_text, card_col),
            _stat_card("Denied", deny_count_text, deny_sub_text, card_col),
        ],
        run_spacing=12,
        spacing=12,
    )

    # ------------------------------------------------------------------ controls
    search_input = _styled_field(
        label="Search",
        hint_text="Actor, action, target, or reason",
        prefix_icon=ft.Icons.SEARCH,
        disabled=not can_read_audit,
    )
    tab_all_btn = ft.Button("All", style=_tab_style(True), height=40)
    tab_allow_btn = ft.Button("Allowed", style=_tab_style(False), height=40)
    tab_deny_btn = ft.Button("Denied", style=_tab_style(False), height=40)
    for _btn in (tab_all_btn, tab_allow_btn, tab_deny_btn):
        _btn.disabled = not can_read_audit

    verify_btn = ft.OutlinedButton(
        "Verify chain",
        icon=ft.Icons.VERIFIED_OUTLINED,
        height=44,
        style=_outline_style(),
    )

    status_icon = ft.Icon(ft.Icons.INFO_OUTLINE, size=18, color=CARD_WHITE)
    status_banner_text = ft.Text(
        "", size=13, weight=ft.FontWeight.W_600, color=CARD_WHITE, expand=True
    )
    status_banner = ft.Container(
        content=ft.Row(
            [status_icon, status_banner_text],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        bgcolor=INK_BLACK,
        padding=ft.Padding.symmetric(horizontal=16, vertical=12),
        border_radius=14,
        visible=False,
    )

    results_text = ft.Text("", size=12, color=MUTED_BLACK)
    log_list_col = ft.Column(spacing=8, tight=True)

    # ------------------------------------------------------------------ helpers
    def safe_update(ctrl: ft.Control):
        if getattr(ctrl, "page", None) is not None:
            ctrl.update()

    def show_status(msg: str, kind: str = "info"):
        status_banner_text.value = msg
        status_banner.visible = bool(msg)
        if kind == "err":
            status_banner.bgcolor = ERROR_FG
            status_icon.icon = ft.Icons.ERROR_OUTLINE
        elif kind == "ok":
            status_banner.bgcolor = OK_FG
            status_icon.icon = ft.Icons.CHECK_CIRCLE_OUTLINE
        else:
            status_banner.bgcolor = INK_BLACK
            status_icon.icon = ft.Icons.INFO_OUTLINE

    def update_filter_tab_styles():
        active_dec = filter_state["decision"]
        for btn, key in [
            (tab_all_btn, "ALL"),
            (tab_allow_btn, "ALLOW"),
            (tab_deny_btn, "DENY"),
        ]:
            btn.style = _tab_style(active_dec == key)

    def fetch_logs() -> list[dict]:
        if not can_read_audit:
            return []
        try:
            return audit_service.list_events(conn, token, limit=200)
        except AppError:
            return []

    def _pct(part: int, whole: int) -> str:
        return f"{round(100 * part / whole)}% of events" if whole else "No events yet"

    def refresh_logs():
        all_logs = fetch_logs()
        total = len(all_logs)
        allow_n = sum(1 for item in all_logs if item.get("decision") == "ALLOW")
        deny_n = sum(1 for item in all_logs if item.get("decision") == "DENY")

        total_count_text.value = str(total)
        allow_count_text.value = str(allow_n)
        deny_count_text.value = str(deny_n)
        total_sub_text.value = (
            "Latest 200 loaded" if total >= 200 else "All loaded events"
        )
        allow_sub_text.value = _pct(allow_n, total)
        deny_sub_text.value = _pct(deny_n, total)

        log_list_col.controls.clear()

        if not can_read_audit:
            results_text.value = ""
            log_list_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.LOCK_OUTLINE, size=20, color=ERROR_FG),
                            ft.Column(
                                [
                                    ft.Text(
                                        f"Access restricted: {roles_label} lacks audit:read",
                                        size=14,
                                        weight=ft.FontWeight.BOLD,
                                        color=ERROR_FG,
                                    ),
                                    ft.Text(
                                        "Sign in with an Admin or Auditor account to inspect the audit trail.",
                                        size=12,
                                        color=ERROR_FG,
                                    ),
                                ],
                                spacing=4,
                                tight=True,
                                expand=True,
                            ),
                        ],
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    bgcolor=ERROR_BG,
                    padding=16,
                    border_radius=14,
                    border=ft.Border.all(1.5, ERROR_FG),
                )
            )
            return

        query = (search_input.value or "").strip().lower()
        dec_filter = filter_state["decision"]

        filtered = []
        for entry in all_logs:
            dec = entry.get("decision", "")
            if dec_filter != "ALL" and dec != dec_filter:
                continue
            haystack = " ".join(
                [
                    str(entry.get("occurred_at") or entry.get("created_at") or ""),
                    str(entry.get("actor_user_id") or ""),
                    str(entry.get("actor_role") or ""),
                    str(entry.get("action") or ""),
                    str(entry.get("resource_type") or ""),
                    str(entry.get("resource_id") or ""),
                    str(entry.get("decision") or ""),
                    str(entry.get("outcome") or ""),
                    str(entry.get("reason") or ""),
                ]
            ).lower()
            if query and query not in haystack:
                continue
            filtered.append(entry)

        if not filtered:
            results_text.value = ""
            log_list_col.controls.append(
                ft.Text(
                    "No events match these filters. Clear the search or choose All.",
                    size=12,
                    color=MUTED_BLACK,
                )
            )
            return

        shown = filtered[: visible["n"]]
        results_text.value = f"Showing {len(shown)} of {len(filtered)} events"

        for entry in shown:
            is_allow = entry.get("decision") == "ALLOW"
            ts_val = entry.get("occurred_at") or entry.get("created_at") or "--:--:--"
            actor_val = entry.get("actor_user_id") or "System"
            role_val = entry.get("actor_role") or "Guest"
            target_val = entry.get("resource_id") or entry.get("resource_type") or ""
            reason_val = entry.get("reason") or ""
            detail = f"Target: {target_val}" + (
                f" - {reason_val}" if reason_val else ""
            )

            log_list_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(
                                ft.Icons.CHECK_CIRCLE_OUTLINE
                                if is_allow
                                else ft.Icons.BLOCK,
                                size=18,
                                color=OK_FG if is_allow else ERROR_FG,
                            ),
                            ft.Column(
                                [
                                    ft.Row(
                                        [
                                            ft.Text(
                                                f"{actor_val} ({role_val})",
                                                size=13,
                                                weight=ft.FontWeight.BOLD,
                                                color=INK_BLACK,
                                            ),
                                            ft.Container(
                                                content=ft.Text(
                                                    entry.get("action", ""),
                                                    size=11,
                                                    weight=ft.FontWeight.W_600,
                                                    color=INK_BLACK,
                                                ),
                                                bgcolor=CARD_WHITE,
                                                padding=ft.Padding.symmetric(
                                                    horizontal=8, vertical=2
                                                ),
                                                border_radius=8,
                                                border=ft.Border.all(1, SUBTLE_BORDER),
                                            ),
                                        ],
                                        spacing=8,
                                        run_spacing=4,
                                        wrap=True,
                                    ),
                                    ft.Text(
                                        detail,
                                        size=12,
                                        color=MUTED_BLACK,
                                        max_lines=2,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                    ft.Text(str(ts_val), size=11, color=HINT_GREY),
                                ],
                                spacing=3,
                                tight=True,
                                expand=True,
                            ),
                            ft.Container(
                                content=ft.Text(
                                    "Allowed" if is_allow else "Denied",
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color=OK_FG if is_allow else ERROR_FG,
                                ),
                                bgcolor=OK_BG if is_allow else ERROR_BG,
                                padding=ft.Padding.symmetric(
                                    horizontal=10, vertical=4
                                ),
                                border_radius=999,
                            ),
                        ],
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    bgcolor=FIELD_BEIGE,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                    border_radius=12,
                    border=ft.Border.all(1, SUBTLE_BORDER),
                )
            )

        remaining = len(filtered) - len(shown)
        if remaining > 0:

            def on_show_more(e):
                visible["n"] += PAGE_SIZE
                refresh_logs()
                safe_update(root_container)

            log_list_col.controls.append(
                ft.Row(
                    [
                        ft.OutlinedButton(
                            f"Show more ({remaining} left)",
                            icon=ft.Icons.EXPAND_MORE,
                            style=_outline_style(),
                            on_click=on_show_more,
                        )
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                )
            )

    # ----------------------------------------------------------------- handlers
    def handle_set_filter(dec: str):
        filter_state["decision"] = dec
        visible["n"] = PAGE_SIZE
        update_filter_tab_styles()
        refresh_logs()
        safe_update(root_container)

    def handle_search_change(e):
        visible["n"] = PAGE_SIZE
        refresh_logs()
        safe_update(root_container)

    def handle_verify_integrity(e):
        if not can_verify_audit:
            show_status("Denied: current role lacks audit:verify permission.", "err")
            safe_update(root_container)
            return
        try:
            result = audit_service.verify(conn, token)
        except AppError as exc:
            show_status(str(exc), "err")
            safe_update(root_container)
            return

        refresh_logs()
        show_status(
            f"{result.get('message', 'Chain checked')} ({result.get('entries', 0)} entries)",
            "ok" if result.get("ok") else "err",
        )
        safe_update(root_container)

    def refresh_all():
        update_filter_tab_styles()
        refresh_logs()

    tab_all_btn.on_click = lambda e: handle_set_filter("ALL")
    tab_allow_btn.on_click = lambda e: handle_set_filter("ALLOW")
    tab_deny_btn.on_click = lambda e: handle_set_filter("DENY")
    search_input.on_change = handle_search_change
    verify_btn.on_click = handle_verify_integrity
    verify_btn.disabled = not can_verify_audit

    refresh_all()

    # ------------------------------------------------------------------- layout
    integrity_card = ft.Container(
        content=ft.Column(
            [
                ft.Text(
                    "Chain integrity",
                    size=16,
                    weight=ft.FontWeight.BOLD,
                    color=INK_BLACK,
                ),
                ft.Text(
                    "Verify that no audit records were modified or deleted.",
                    size=12,
                    color=MUTED_BLACK,
                ),
                verify_btn,
                status_banner,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=12,
            tight=True,
        ),
        bgcolor=CARD_WHITE,
        padding=20,
        border_radius=20,
        border=ft.Border.all(2, INK_BLACK),
        shadow=ft.BoxShadow(
            spread_radius=0,
            blur_radius=0,
            color=INK_BLACK,
            offset=ft.Offset(4, 4),
        ),
    )

    filter_row = ft.ResponsiveRow(
        [
            ft.Container(content=search_input, col={"xs": 12, "md": 7}),
            ft.Container(
                content=ft.Row(
                    [tab_all_btn, tab_allow_btn, tab_deny_btn],
                    spacing=6,
                    wrap=True,
                    run_spacing=6,
                ),
                col={"xs": 12, "md": 5},
                alignment=ft.Alignment.CENTER_LEFT,
            ),
        ],
        run_spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    log_card = ft.Container(
        content=ft.Column(
            [
                ft.Column(
                    [
                        ft.Text(
                            "Audit trail",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                            color=INK_BLACK,
                        ),
                        results_text,
                    ],
                    spacing=2,
                    tight=True,
                ),
                filter_row,
                log_list_col,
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

    # Stacked on phones/portrait tablets (xs-md);
    # Two-column dashboard on landscape tablets & desktops (lg+):
    #   Left (4 cols): Summary metrics + Chain integrity check
    #   Right (8 cols): Searchable audit trail
    workspace_grid = ft.ResponsiveRow(
        [
            ft.Container(
                content=ft.Column(
                    [metrics_row, integrity_card],
                    spacing=16,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    tight=True,
                ),
                col={"xs": 12, "lg": 4},
            ),
            ft.Container(
                content=log_card,
                col={"xs": 12, "lg": 8},
            ),
        ],
        vertical_alignment=ft.CrossAxisAlignment.START,
        spacing=20,
        run_spacing=20,
    )

    page_col = ft.Column(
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
                        content=page_col,
                        col={
                            "xs": 12,
                            "sm": 11,
                            "md": 11,
                            "lg": 11,
                            "xl": 10,
                            "xxl": 10,
                        },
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