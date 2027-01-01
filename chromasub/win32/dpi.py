from __future__ import annotations

import sys
from ctypes import byref, wintypes
from typing import Optional

from chromasub.win32 import api

# Win32 USER default DPI. 100% scaling == 96 DPI.
DEFAULT_DPI = 96.0


def scale_from_dpi(dpi: float | int | None) -> float:
    value = float(dpi or DEFAULT_DPI)
    if value <= 0:
        return 1.0
    return value / DEFAULT_DPI


def scale_from_percent(percent: float | int) -> float:
    return max(0.01, float(percent) / 100.0)


def resolve_dpi_scale(
    dpi: float | int | None = None,
    device_pixel_ratio: float | None = None,
) -> float:
    """Prefer the target window DPI; fall back to Qt's devicePixelRatio."""
    if dpi:
        return scale_from_dpi(dpi)
    if device_pixel_ratio and device_pixel_ratio > 0:
        return float(device_pixel_ratio)
    return 1.0


def _round_div(value: float, scale: float) -> int:
    return int(round(float(value) / float(scale)))


def physical_rect_to_logical(
    x: int,
    y: int,
    width: int,
    height: int,
    scale: float,
    monitor_physical: Optional[tuple[int, int, int, int]] = None,
    screen_logical: Optional[tuple[int, int, int, int]] = None,
) -> tuple[int, int, int, int]:
    """Convert a Win32 physical rect to Qt logical coordinates.

    ``monitor_physical`` is ``(left, top, width, height)`` in physical pixels.
    ``screen_logical`` is the matching Qt screen geometry in logical pixels.
    When both are provided, mapping is monitor-relative so mixed-DPI desktops
    stay aligned. Otherwise the whole virtual desktop is divided by ``scale``.
    """
    scale = float(scale) if scale and scale > 0 else 1.0
    if monitor_physical and screen_logical:
        mx, my, _mw, _mh = monitor_physical
        sx, sy, _sw, _sh = screen_logical
        left = sx + _round_div(x - mx, scale)
        top = sy + _round_div(y - my, scale)
        right = sx + _round_div((x + width) - mx, scale)
        bottom = sy + _round_div((y + height) - my, scale)
    else:
        left = _round_div(x, scale)
        top = _round_div(y, scale)
        right = _round_div(x + width, scale)
        bottom = _round_div(y + height, scale)
    return left, top, max(1, right - left), max(1, bottom - top)


def logical_rect_to_physical(
    x: int,
    y: int,
    width: int,
    height: int,
    scale: float,
    monitor_physical: Optional[tuple[int, int, int, int]] = None,
    screen_logical: Optional[tuple[int, int, int, int]] = None,
) -> tuple[int, int, int, int]:
    """Inverse of :func:`physical_rect_to_logical` for capture / sampling."""
    scale = float(scale) if scale and scale > 0 else 1.0
    if monitor_physical and screen_logical:
        mx, my, _mw, _mh = monitor_physical
        sx, sy, _sw, _sh = screen_logical
        left = mx + int(round((x - sx) * scale))
        top = my + int(round((y - sy) * scale))
        right = mx + int(round((x + width - sx) * scale))
        bottom = my + int(round((y + height - sy) * scale))
    else:
        left = int(round(x * scale))
        top = int(round(y * scale))
        right = int(round((x + width) * scale))
        bottom = int(round((y + height) * scale))
    return left, top, max(1, right - left), max(1, bottom - top)


def logical_point_to_capture_pixel(
    logical_x: float,
    logical_y: float,
    scale: float,
) -> tuple[int, int]:
    """Map an overlay logical point onto a physical client-capture pixel."""
    scale = float(scale) if scale and scale > 0 else 1.0
    return int(round(logical_x * scale)), int(round(logical_y * scale))


def capture_pixel_to_logical_point(
    pixel_x: float,
    pixel_y: float,
    scale: float,
) -> tuple[float, float]:
    scale = float(scale) if scale and scale > 0 else 1.0
    return float(pixel_x) / scale, float(pixel_y) / scale


def get_dpi_for_window(hwnd: int) -> int:
    if sys.platform != "win32" or not hwnd or api.user32 is None:
        return int(DEFAULT_DPI)
    try:
        dpi = int(api.user32.GetDpiForWindow(hwnd) or 0)
        if dpi > 0:
            return dpi
    except Exception:
        pass
    monitor = _monitor_info_for_window(hwnd)
    if monitor and monitor.get("dpi"):
        return int(monitor["dpi"])
    try:
        dpi = int(api.user32.GetDpiForSystem() or 0)
        if dpi > 0:
            return dpi
    except Exception:
        pass
    return int(DEFAULT_DPI)


def dpi_scale_for_window(hwnd: int, device_pixel_ratio: float | None = None) -> float:
    dpi = get_dpi_for_window(hwnd) if hwnd else 0
    if dpi and dpi != int(DEFAULT_DPI):
        return scale_from_dpi(dpi)
    if dpi == int(DEFAULT_DPI) and not device_pixel_ratio:
        return 1.0
    return resolve_dpi_scale(dpi or None, device_pixel_ratio)


def _monitor_info_for_window(hwnd: int) -> Optional[dict]:
    if sys.platform != "win32" or not hwnd or api.user32 is None:
        return None
    try:
        hmon = api.user32.MonitorFromWindow(hwnd, api.MONITOR_DEFAULTTONEAREST)
        if not hmon:
            return None
        info = api.MONITORINFO()
        info.cbSize = ctypes_sizeof_monitorinfo()
        if not api.user32.GetMonitorInfoW(hmon, byref(info)):
            return None
        dpi = 0
        if api.shcore is not None:
            dpi_x = wintypes.UINT()
            dpi_y = wintypes.UINT()
            try:
                hr = api.shcore.GetDpiForMonitor(
                    hmon, api.MDT_EFFECTIVE_DPI, byref(dpi_x), byref(dpi_y)
                )
                if hr == 0:
                    dpi = int(dpi_x.value or 0)
            except Exception:
                dpi = 0
        left = int(info.rcMonitor.left)
        top = int(info.rcMonitor.top)
        width = int(info.rcMonitor.right - info.rcMonitor.left)
        height = int(info.rcMonitor.bottom - info.rcMonitor.top)
        return {
            "device": str(info.szDevice or ""),
            "physical": (left, top, width, height),
            "dpi": dpi,
        }
    except Exception:
        return None


def ctypes_sizeof_monitorinfo() -> int:
    from ctypes import sizeof

    return sizeof(api.MONITORINFO)


def _qt_screen_geometry_for_monitor(device: str, fallback_point: tuple[int, int]) -> Optional[tuple[int, int, int, int]]:
    try:
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QGuiApplication
    except Exception:
        return None
    app = QGuiApplication.instance()
    if app is None:
        return None
    screens = list(app.screens() or [])
    needle = (device or "").lower()
    for screen in screens:
        name = (screen.name() or "").lower()
        if needle and (name == needle or needle in name or name in needle):
            geo = screen.geometry()
            return geo.x(), geo.y(), geo.width(), geo.height()
    screen = QGuiApplication.screenAt(QPoint(int(fallback_point[0]), int(fallback_point[1])))
    if screen is None and screens:
        screen = screens[0]
    if screen is None:
        return None
    geo = screen.geometry()
    return geo.x(), geo.y(), geo.width(), geo.height()


def qt_device_pixel_ratio_for_window(hwnd: int = 0) -> Optional[float]:
    try:
        from PySide6.QtGui import QGuiApplication
    except Exception:
        return None
    app = QGuiApplication.instance()
    if app is None:
        return None
    monitor = _monitor_info_for_window(hwnd) if hwnd else None
    if monitor:
        phys = monitor["physical"]
        scale = scale_from_dpi(monitor.get("dpi") or get_dpi_for_window(hwnd))
        guess = (
            int(round(phys[0] / scale)),
            int(round(phys[1] / scale)),
        )
        geo = _qt_screen_geometry_for_monitor(monitor.get("device") or "", guess)
        if geo:
            try:
                from PySide6.QtCore import QPoint

                screen = QGuiApplication.screenAt(QPoint(geo[0] + 1, geo[1] + 1))
                if screen is not None:
                    return float(screen.devicePixelRatio())
            except Exception:
                pass
    screen = app.primaryScreen()
    if screen is None:
        return None
    return float(screen.devicePixelRatio())


def map_physical_client_rect_to_qt(
    hwnd: int,
    physical_rect: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    """Map a Win32 physical client rect onto Qt logical overlay geometry."""
    x, y, w, h = physical_rect
    dpr = qt_device_pixel_ratio_for_window(hwnd)
    dpi = get_dpi_for_window(hwnd) if hwnd else 0
    scale = resolve_dpi_scale(dpi or None, dpr)
    monitor = _monitor_info_for_window(hwnd) if hwnd else None
    monitor_physical = monitor["physical"] if monitor else None
    screen_logical = None
    if monitor_physical:
        guess = physical_rect_to_logical(x, y, w, h, scale)
        screen_logical = _qt_screen_geometry_for_monitor(
            (monitor or {}).get("device") or "",
            (guess[0], guess[1]),
        )
        if monitor and monitor.get("dpi"):
            scale = resolve_dpi_scale(monitor["dpi"], dpr)
    elif dpr and (not dpi or dpi == int(DEFAULT_DPI)):
        scale = resolve_dpi_scale(None, dpr)
    return physical_rect_to_logical(
        x,
        y,
        w,
        h,
        scale,
        monitor_physical=monitor_physical,
        screen_logical=screen_logical,
    )
