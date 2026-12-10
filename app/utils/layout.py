from __future__ import annotations

import flet as ft


def safe_area(content: ft.Control) -> ft.SafeArea:
    """Keep a view clear of system UI such as the status bar, notch and nav bar.

    The surrounding container keeps painting its background edge to edge, while
    this control insets only the content so it never renders underneath the
    platform's system intrusions.
    """
    return ft.SafeArea(
        content=content,
        expand=True,
        avoid_intrusions_left=True,
        avoid_intrusions_right=True,
        avoid_intrusions_top=True,
        avoid_intrusions_bottom=True,
    )
