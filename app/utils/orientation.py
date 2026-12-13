from __future__ import annotations

import flet as ft

MOBILE_PLATFORMS = (
    ft.PagePlatform.ANDROID,
    ft.PagePlatform.IOS,
)

LANDSCAPE_ORIENTATIONS = [
    ft.DeviceOrientation.LANDSCAPE_LEFT,
    ft.DeviceOrientation.LANDSCAPE_RIGHT,
]

ALL_ORIENTATIONS = [
    ft.DeviceOrientation.PORTRAIT_UP,
    ft.DeviceOrientation.PORTRAIT_DOWN,
    ft.DeviceOrientation.LANDSCAPE_LEFT,
    ft.DeviceOrientation.LANDSCAPE_RIGHT,
]


def _resolve_page(page_or_event) -> ft.Page | None:
    if page_or_event is None:
        return None
    if isinstance(page_or_event, ft.Page):
        return page_or_event
    event_page = getattr(page_or_event, "page", None)
    if isinstance(event_page, ft.Page):
        return event_page
    control = getattr(page_or_event, "control", None)
    control_page = getattr(control, "page", None)
    if isinstance(control_page, ft.Page):
        return control_page
    return None


def is_mobile_page(page: ft.Page | None) -> bool:
    if page is None:
        return False
    return getattr(page, "platform", None) in MOBILE_PLATFORMS


def _set_orientations(page: ft.Page | None, orientations: list[ft.DeviceOrientation]) -> None:
    if not is_mobile_page(page):
        return
    setter = getattr(page, "set_allowed_device_orientations", None)
    if callable(setter):
        setter(orientations)


def lock_landscape(page_or_event) -> None:
    """Lock device orientation to landscape on Android/iOS."""
    page = _resolve_page(page_or_event)
    _set_orientations(page, LANDSCAPE_ORIENTATIONS)


def unlock_orientations(page_or_event) -> None:
    """Allow all device orientations again on Android/iOS."""
    page = _resolve_page(page_or_event)
    _set_orientations(page, ALL_ORIENTATIONS)


def sync_route_orientation(page_or_event, route_name: str | None) -> None:
    """Lock to landscape on the game route; unlock on all other routes."""
    if (route_name or "").strip().lower() == "game":
        lock_landscape(page_or_event)
    else:
        unlock_orientations(page_or_event)