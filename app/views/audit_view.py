import flet as ft
from app import db
from app.errors import AppError
from app.services import audit as audit_service
from app.services import auth


def _get_conn(app_state: dict):
    conn = app_state.get("conn") or app_state.get("db_conn")
    if conn is None:
        conn = db.connect()
        app_state["conn"] = conn
    return conn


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

    actor_dot = ft.Container(width=10, height=10, border_radius=5, bgcolor="#06b6d4")
    actor_badge = ft.Text(
        f"{actor.get('display_name') or actor.get('username')} • {roles_label}",
        size=12,
        weight=ft.FontWeight.W_600,
        color="#1a1614",
    )
    actor_pill = ft.Container(
        content=ft.Row([actor_dot, actor_badge], spacing=8, tight=True),
        bgcolor="#ffffff",
        padding=ft.Padding.symmetric(horizontal=14, vertical=6),
        border_radius=20,
        border=ft.Border.all(2, "#1a1614"),
    )

    total_count_text = ft.Text("0", size=22, weight=ft.FontWeight.BOLD, color="#18181b")
    allow_count_text = ft.Text("0", size=22, weight=ft.FontWeight.BOLD, color="#047857")
    deny_count_text = ft.Text("0", size=22, weight=ft.FontWeight.BOLD, color="#dc2626")

    search_input = ft.TextField(
        label="Search actor, action, target, or reason...",
        hint_text="Type to filter logs",
        bgcolor="#ffffff",
        color="#1a1614",
        expand=True,
    )

    tab_all_btn = ft.Button("All", bgcolor="#18181b", color="#ffffff")
    tab_allow_btn = ft.OutlinedButton("ALLOW")
    tab_deny_btn = ft.OutlinedButton("DENY")
    verify_btn = ft.OutlinedButton("Verify Chain")

    status_banner_text = ft.Text("", size=12, weight=ft.FontWeight.W_600, color="#ffffff")
    status_banner = ft.Container(
        content=status_banner_text,
        bgcolor="#18181b",
        padding=ft.Padding.symmetric(horizontal=16, vertical=10),
        border_radius=16,
        visible=False,
    )

    log_list_col = ft.Column(spacing=8, tight=True)

    def safe_update(ctrl: ft.Control):
        if getattr(ctrl, "page", None) is not None:
            ctrl.update()

    def show_status(msg: str, kind: str = "info"):
        status_banner_text.value = msg
        status_banner.visible = bool(msg)
        if kind == "err":
            status_banner.bgcolor = "#dc2626"
        elif kind == "ok":
            status_banner.bgcolor = "#047857"
        else:
            status_banner.bgcolor = "#18181b"

    def update_filter_tab_styles():
        active_dec = filter_state["decision"]
        for btn, key in [
            (tab_all_btn, "ALL"),
            (tab_allow_btn, "ALLOW"),
            (tab_deny_btn, "DENY"),
        ]:
            if active_dec == key:
                btn.bgcolor = "#18181b"
                btn.color = "#ffffff"
            else:
                btn.bgcolor = "#ffffff"
                btn.color = "#1a1614"

    def fetch_logs() -> list[dict]:
        if not can_read_audit:
            return []
        try:
            return audit_service.list_events(conn, token, limit=200)
        except AppError:
            return []

    def refresh_logs():
        all_logs = fetch_logs()
        total_count_text.value = str(len(all_logs))
        allow_count_text.value = str(sum(1 for item in all_logs if item.get("decision") == "ALLOW"))
        deny_count_text.value = str(sum(1 for item in all_logs if item.get("decision") == "DENY"))

        log_list_col.controls.clear()

        if not can_read_audit:
            log_list_col.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(
                                f"Access Restricted ({roles_label} lacks audit:read)",
                                size=14,
                                weight=ft.FontWeight.BOLD,
                                color="#991b1b",
                            ),
                            ft.Text(
                                "Sign in with an Admin or Auditor account to inspect the RBAC audit trail.",
                                size=12,
                                color="#7f1d1d",
                            ),
                        ],
                        spacing=4,
                        tight=True,
                    ),
                    bgcolor="#fef2f2",
                    padding=16,
                    border_radius=14,
                    border=ft.Border.all(1.5, "#fca5a5"),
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
            log_list_col.controls.append(
                ft.Text("No matching audit entries found.", size=12, color="#71717a")
            )
            return

        for entry in filtered:
            is_allow = entry.get("decision") == "ALLOW"
            ts_val = entry.get("occurred_at") or entry.get("created_at") or "--:--:--"
            actor_val = entry.get("actor_user_id") or "System"
            role_val = entry.get("actor_role") or "Guest"
            target_val = entry.get("resource_id") or entry.get("resource_type") or ""
            log_list_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Row(
                                        [
                                            ft.Text(str(ts_val), size=11, weight=ft.FontWeight.W_600, color="#71717a"),
                                            ft.Text(f"{actor_val} ({role_val})", size=12, weight=ft.FontWeight.BOLD, color="#18181b"),
                                            ft.Container(
                                                content=ft.Text(
                                                    entry.get("action", ""),
                                                    size=10,
                                                    weight=ft.FontWeight.W_600,
                                                    color="#27272a",
                                                ),
                                                bgcolor="#f4f4f5",
                                                padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                                                border_radius=8,
                                            ),
                                        ],
                                        spacing=8,
                                        wrap=True,
                                    ),
                                    ft.Text(
                                        f"Target: {target_val} — {entry.get('reason', '')}",
                                        size=12,
                                        color="#52525b",
                                    ),
                                ],
                                spacing=4,
                                tight=True,
                                expand=True,
                            ),
                            ft.Container(
                                content=ft.Text(
                                    entry.get("decision", ""),
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color="#065f46" if is_allow else "#991b1b",
                                ),
                                bgcolor="#d1fae5" if is_allow else "#fee2e2",
                                padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                                border_radius=12,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=10,
                    ),
                    bgcolor="#ffffff",
                    padding=12,
                    border_radius=12,
                    border=ft.Border.all(1, "#e4e4e7"),
                )
            )

    def handle_set_filter(dec: str):
        filter_state["decision"] = dec
        update_filter_tab_styles()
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
    search_input.on_change = lambda e: (refresh_logs(), safe_update(root_container))
    verify_btn.on_click = handle_verify_integrity
    verify_btn.disabled = not can_verify_audit

    refresh_all()

    metrics_row = ft.ResponsiveRow(
        [
            ft.Column(
                [
                    ft.Container(
                        content=ft.Column(
                            [ft.Text("Total Events", size=11, color="#71717a"), total_count_text],
                            spacing=2,
                            tight=True,
                        ),
                        bgcolor="#ffffff",
                        padding=14,
                        border_radius=16,
                        border=ft.Border.all(1, "#e4e4e7"),
                    )
                ],
                col={"xs": 4},
            ),
            ft.Column(
                [
                    ft.Container(
                        content=ft.Column(
                            [ft.Text("Allowed", size=11, color="#71717a"), allow_count_text],
                            spacing=2,
                            tight=True,
                        ),
                        bgcolor="#ffffff",
                        padding=14,
                        border_radius=16,
                        border=ft.Border.all(1, "#e4e4e7"),
                    )
                ],
                col={"xs": 4},
            ),
            ft.Column(
                [
                    ft.Container(
                        content=ft.Column(
                            [ft.Text("Denied", size=11, color="#71717a"), deny_count_text],
                            spacing=2,
                            tight=True,
                        ),
                        bgcolor="#ffffff",
                        padding=14,
                        border_radius=16,
                        border=ft.Border.all(1, "#e4e4e7"),
                    )
                ],
                col={"xs": 4},
            ),
        ],
        run_spacing=10,
    )

    page_col = ft.Column(
        [
            ft.Row(
                [
                    ft.OutlinedButton("<- Menu", on_click=lambda e: navigate("menu")),
                    actor_pill,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            metrics_row,
            status_banner,
            ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text("Audit Trail", size=18, weight=ft.FontWeight.BOLD, color="#18181b"),
                                ft.Row([verify_btn], spacing=8),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            wrap=True,
                        ),
                        ft.Row(
                            [
                                search_input,
                                ft.Row([tab_all_btn, tab_allow_btn, tab_deny_btn], spacing=6),
                            ],
                            spacing=10,
                            wrap=True,
                        ),
                        log_list_col,
                    ],
                    spacing=12,
                    tight=True,
                ),
                bgcolor="#ffffff",
                padding=18,
                border_radius=20,
                border=ft.Border.all(1, "#e4e4e7"),
            ),
        ],
        spacing=14,
        scroll=ft.ScrollMode.AUTO,
    )

    root_container = ft.Container(
        content=ft.Container(content=page_col, width=820),
        bgcolor="#f4f4f6",
        expand=True,
        padding=20,
        alignment=ft.Alignment.TOP_CENTER,
    )
    return root_container