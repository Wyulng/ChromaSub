from __future__ import annotations

import sys
from ctypes import byref, create_unicode_buffer, wintypes
from typing import Optional

from chromasub.win32 import api
from chromasub.win32.dpi import map_physical_client_rect_to_qt


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        api.user32.SetProcessDpiAwarenessContext(wintypes.HANDLE(-4))  # PER_MONITOR_AWARE_V2
        return
    except Exception:
        pass
    try:
        from ctypes import windll

        windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            api.user32.SetProcessDPIAware()
        except Exception:
            pass


def get_window_title(hwnd: int) -> str:
    if sys.platform != "win32" or not hwnd:
        return ""
    length = api.user32.GetWindowTextLengthW(hwnd)
    buf = create_unicode_buffer(length + 1)
    api.user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def get_window_pid(hwnd: int) -> int:
    if sys.platform != "win32" or not hwnd:
        return 0
    pid = wintypes.DWORD()
    api.user32.GetWindowThreadProcessId(hwnd, byref(pid))
    return int(pid.value)


def is_window_alive(hwnd: int) -> bool:
    if sys.platform != "win32" or not hwnd:
        return False
    return bool(api.user32.IsWindow(hwnd) and api.user32.IsWindowVisible(hwnd))


def get_client_rect_screen(hwnd: int) -> Optional[tuple[int, int, int, int]]:
    """Return (x, y, width, height) of the window client area in physical screen pixels.

    With Per-Monitor DPI awareness, GetClientRect / ClientToScreen report physical
    pixels. Capture and hair-color sampling must keep using this physical rect.
    Overlay placement should call :func:`get_client_rect_qt` instead.
    """
    if sys.platform != "win32" or not hwnd:
        return None
    rect = api.RECT()
    if not api.user32.GetClientRect(hwnd, byref(rect)):
        return None
    pt = api.POINT(0, 0)
    if not api.user32.ClientToScreen(hwnd, byref(pt)):
        return None
    width = int(rect.right - rect.left)
    height = int(rect.bottom - rect.top)
    if width <= 0 or height <= 0:
        return None
    return int(pt.x), int(pt.y), width, height


def get_client_rect_qt(hwnd: int) -> Optional[tuple[int, int, int, int]]:
    """Return the client area mapped into Qt logical coordinates."""
    physical = get_client_rect_screen(hwnd)
    if not physical:
        return None
    return map_physical_client_rect_to_qt(hwnd, physical)


def list_windows() -> list[dict]:
    if sys.platform != "win32":
        return []
    results: list[dict] = []

    @api.WNDENUMPROC
    def _callback(hwnd, _lparam):
        if not api.user32.IsWindowVisible(hwnd):
            return True
        title = get_window_title(hwnd)
        if not title.strip():
            return True
        rect = get_client_rect_screen(hwnd)
        if not rect or rect[2] < 200 or rect[3] < 150:
            return True
        results.append(
            {
                "hwnd": int(hwnd),
                "title": title,
                "pid": get_window_pid(hwnd),
                "rect": rect,
            }
        )
        return True

    api.user32.EnumWindows(_callback, 0)
    results.sort(key=lambda item: item["title"].lower())
    return results


def find_window_by_title(substr: str) -> Optional[dict]:
    needle = (substr or "").strip().lower()
    if not needle:
        return None
    for item in list_windows():
        if needle in item["title"].lower():
            return item
    return None


def make_click_through(hwnd: int) -> None:
    """Apply WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST click-through styles."""
    if sys.platform != "win32" or not hwnd:
        return
    style = api.user32.GetWindowLongW(hwnd, api.GWL_EXSTYLE)
    style |= (
        api.WS_EX_LAYERED
        | api.WS_EX_TRANSPARENT
        | api.WS_EX_TOPMOST
        | api.WS_EX_TOOLWINDOW
        | api.WS_EX_NOACTIVATE
    )
    api.user32.SetWindowLongW(hwnd, api.GWL_EXSTYLE, style)
    api.user32.SetWindowPos(
        hwnd,
        api.HWND_TOPMOST,
        0,
        0,
        0,
        0,
        api.SWP_NOMOVE | api.SWP_NOSIZE | api.SWP_NOACTIVATE | api.SWP_SHOWWINDOW,
    )
