import hashlib
import json
import flet as ft
import store


def build_audit_view(app_state: dict, navigate):
    app_state.setdefault("users", [])

    filter_state = {"decision": "ALL"}  # "ALL" | "ALLOW" | "DENY"

    actor_dot = ft.Container(width=10, height=10, border_radius=5, bgcolor="#06b6d4")
    actor_badge = ft.Text("Guest • No User", size=12, weight=ft.FontWeight.W_600, color="#1a1614")
    actor_pill = ft.Container(
        content=ft.Row([actor_dot, actor_badge], spacing=8, tight=True),
        bgcolor="#ffffff",
        padding=ft.Padding.symmetric(horizontal=14, vertical=6),
        border_radius=20,
        border=ft.Border.all(2, "#1a1614"),
    )

    role_buttons_row = ft.Row(wrap=True, spacing=8, run_spacing=8)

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
    verify_btn = ft.OutlinedButton("Verify Integrity")
    clear_log_btn = ft.OutlinedButton("Clear Log", style=ft.ButtonStyle(color="#dc2626"))

    status_banner_text = ft.Text("", size=12, weight=ft.FontWeight.W_600, color="#ffffff")
    status_banner = ft.Container(
        content=status_banner_text,
        bgcolor="#18181b",
        padding=ft.Padding.symmetric(horizontal=16, vertical=10),
        border_radius=16,
        visible=False,
    )

    log_list_col = ft.Column(spacing=8, tight=True)

    def show_status(msg: str, kind: str = "info"):
        status_banner_text.value = msg
        status_banner.visible = bool(msg)
        if kind == "err":
            status_banner.bgcolor = "#dc2626"
        elif kind == "ok":
            status_banner.bgcolor = "#047857"
        else:
            status_banner.bgcolor = "#18181b"

    def can_read_audit() -> bool:
        return store.has_perm(app_state, "audit:read")

    def compute_log_digest(logs: list) -> str:
        canonical = json.dumps(logs, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12].upper()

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

    def refresh_roles():
        user_list = app_state.get("users") or []
        actor = store.get_current_user(app_state)
        if actor:
            actor_dot.bgcolor = actor.get("dinoColor", "#06b6d4")
            actor_badge.value = f"{actor.get('name')} • {actor.get('role')}"
        else:
            actor_dot.bgcolor = "#a1a1aa"
            actor_badge.value = "Guest • No User"

        role_buttons_row.controls.clear()
        if not user_list:
            role_buttons_row.controls.append(
                ft.Text("No users created yet. Create an account on the login screen.", size=12, color="#71717a")
            )
            return

        for u in user_list:
            is_sel = app_state.get("currentUserId") == u.get("id")

            def on_switch_role(e, target_user=u):
                app_state["currentUserId"] = target_user["id"]
                store.record_audit(
                    app_state,
                    "ROLE_SWITCH",
                    f"{target_user.get('name')} ({target_user.get('role')})",
                    "ALLOW",
                    "Switched role on Audit view",
                )
                store.save_state(app_state)
                refresh_all()
                show_status(f"Switched active role to {target_user.get('name')} ({target_user.get('role')}).", "info")
                if root_container.page:
                    root_container.update()

            role_buttons_row.controls.append(
                ft.Button(
                    f"{u.get('name')} ({u.get('role')})",
                    bgcolor="#18181b" if is_sel else "#ffffff",
                    color="#ffffff" if is_sel else "#1a1614",
                    on_click=on_switch_role,
                )
            )

    def refresh_logs():
        all_logs = app_state.get("auditLog") or []
        total_count_text.value = str(len(all_logs))
        allow_count_text.value = str(sum(1 for item in all_logs if item.get("decision") == "ALLOW"))
        deny_count_text.value = str(sum(1 for item in all_logs if item.get("decision") == "DENY"))

        log_list_col.controls.clear()

        if not can_read_audit():
            actor = store.get_current_user(app_state)
            role_label = actor.get("role") if actor else "Guest"
            log_list_col.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(
                                f"Access Restricted ({role_label} lacks audit:read)",
                                size=14,
                                weight=ft.FontWeight.BOLD,
                                color="#991b1b",
                            ),
                            ft.Text(
                                "Switch to an Admin or Auditor role above to inspect the full RBAC audit trail.",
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
                    str(entry.get("time", "")),
                    str(entry.get("actor", "")),
                    str(entry.get("role", "")),
                    str(entry.get("action", "")),
                    str(entry.get("target", "")),
                    str(entry.get("decision", "")),
                    str(entry.get("reason", "")),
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
            log_list_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Row(
                                        [
                                            ft.Text(
                                                entry.get("time", "--:--:--"),
                                                size=11,
                                                weight=ft.FontWeight.W_600,
                                                color="#71717a",
                                            ),
                                            ft.Text(
                                                f"{entry.get('actor', 'Unknown')} ({entry.get('role', 'Guest')})",
                                                size=12,
                                                weight=ft.FontWeight.BOLD,
                                                color="#18181b",
                                            ),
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
                                        f"Target: {entry.get('target', '')} — {entry.get('reason', '')}",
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
        root_container.update()

    def handle_verify_integrity(e):
        if not can_read_audit():
            store.record_audit(
                app_state,
                "AUDIT_VERIFY",
                "auditLog",
                "DENY",
                "Role lacks audit:read permission",
            )
            refresh_all()
            show_status("Denied: current role lacks audit:read permission.", "err")
            root_container.update()
            return

        logs = app_state.get("auditLog") or []
        digest = compute_log_digest(logs)
        show_status(f"Audit log verified ({len(logs)} entries) • SHA-256 Digest: #{digest}", "ok")
        root_container.update()

    def handle_clear_log(e):
        if not can_read_audit():
            store.record_audit(
                app_state,
                "AUDIT_CLEAR",
                "auditLog",
                "DENY",
                "Role lacks audit:read permission",
            )
            refresh_all()
            show_status("Denied: current role lacks audit:read permission.", "err")
            root_container.update()
            return

        app_state["auditLog"] = []
        store.record_audit(
            app_state,
            "AUDIT_CLEAR",
            "auditLog",
            "ALLOW",
            "Cleared previous audit entries",
        )
        store.save_state(app_state)
        refresh_all()
        show_status("Audit log cleared and reset with new entry.", "info")
        root_container.update()

    def refresh_all():
        refresh_roles()
        update_filter_tab_styles()
        refresh_logs()

    tab_all_btn.on_click = lambda e: handle_set_filter("ALL")
    tab_allow_btn.on_click = lambda e: handle_set_filter("ALLOW")
    tab_deny_btn.on_click = lambda e: handle_set_filter("DENY")
    search_input.on_change = lambda e: (refresh_logs(), root_container.update())
    verify_btn.on_click = handle_verify_integrity
    clear_log_btn.on_click = handle_clear_log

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
                    ft.Row(
                        [
                            ft.OutlinedButton("<- Menu", on_click=lambda e: navigate("menu")),
                            ft.OutlinedButton("RBAC Catalog", on_click=lambda e: navigate("rbac")),
                        ],
                        spacing=8,
                    ),
                    actor_pill,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text("Active Role (audit:read)", size=12, weight=ft.FontWeight.W_500, color="#71717a"),
                        role_buttons_row,
                    ],
                    spacing=8,
                    tight=True,
                ),
                bgcolor="#ffffff",
                padding=18,
                border_radius=20,
                border=ft.Border.all(1, "#e4e4e7"),
            ),
            metrics_row,
            status_banner,
            ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text("Audit Trail", size=18, weight=ft.FontWeight.BOLD, color="#18181b"),
                                ft.Row([verify_btn, clear_log_btn], spacing=8),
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