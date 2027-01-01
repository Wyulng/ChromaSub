from __future__ import annotations

import sys
from ctypes import byref, create_string_buffer, sizeof
from typing import Optional

from PIL import Image

from chromasub.win32 import api
from chromasub.win32.dpi import dpi_scale_for_window, logical_point_to_capture_pixel
from chromasub.win32.windows import get_client_rect_screen


def capture_client(hwnd: int) -> Optional[Image.Image]:
    """Capture the target window client area as a PIL RGB image.

    The bitmap stays in physical pixels so hair-color sampling boxes remain
    aligned with the game client even when the overlay is placed in Qt logical
    coordinates.
    """
    if sys.platform != "win32" or not hwnd:
        return None
    rect = get_client_rect_screen(hwnd)
    if not rect:
        return None
    image = _print_window(hwnd, rect[2], rect[3])
    if image is None or _is_mostly_black(image):
        image = _bitblt_screen(rect)
    return image


def _print_window(hwnd: int, width: int, height: int) -> Optional[Image.Image]:
    hwnd_dc = api.user32.GetDC(hwnd)
    if not hwnd_dc:
        return None
    mem_dc = api.gdi32.CreateCompatibleDC(hwnd_dc)
    bmp = api.gdi32.CreateCompatibleBitmap(hwnd_dc, width, height)
    old = api.gdi32.SelectObject(mem_dc, bmp)
    try:
        ok = api.user32.PrintWindow(hwnd, mem_dc, api.PW_CLIENTONLY | api.PW_RENDERFULLCONTENT)
        if not ok:
            ok = api.user32.PrintWindow(hwnd, mem_dc, api.PW_CLIENTONLY)
        if not ok:
            return None
        return _bitmap_to_image(mem_dc, bmp, width, height)
    finally:
        api.gdi32.SelectObject(mem_dc, old)
        api.gdi32.DeleteObject(bmp)
        api.gdi32.DeleteDC(mem_dc)
        api.user32.ReleaseDC(hwnd, hwnd_dc)


def _bitblt_screen(rect: tuple[int, int, int, int]) -> Optional[Image.Image]:
    x, y, width, height = rect
    screen_dc = api.user32.GetDC(0)
    if not screen_dc:
        return None
    mem_dc = api.gdi32.CreateCompatibleDC(screen_dc)
    bmp = api.gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    old = api.gdi32.SelectObject(mem_dc, bmp)
    try:
        api.gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc, x, y, api.SRCCOPY)
        return _bitmap_to_image(mem_dc, bmp, width, height)
    finally:
        api.gdi32.SelectObject(mem_dc, old)
        api.gdi32.DeleteObject(bmp)
        api.gdi32.DeleteDC(mem_dc)
        api.user32.ReleaseDC(0, screen_dc)


def _bitmap_to_image(mem_dc, bmp, width: int, height: int) -> Optional[Image.Image]:
    bmi = api.BITMAPINFO()
    bmi.bmiHeader.biSize = sizeof(api.BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height  # top-down
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = api.BI_RGB
    buf = create_string_buffer(width * height * 4)
    bits = api.gdi32.GetDIBits(mem_dc, bmp, 0, height, buf, byref(bmi), api.DIB_RGB_COLORS)
    if not bits:
        return None
    image = Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1)
    return image.copy()


def overlay_point_to_capture_pixel(
    hwnd: int,
    logical_x: float,
    logical_y: float,
    image: Optional[Image.Image] = None,
) -> tuple[int, int]:
    """Convert an overlay logical point to a pixel in the physical capture."""
    scale = dpi_scale_for_window(hwnd)
    px, py = logical_point_to_capture_pixel(logical_x, logical_y, scale)
    if image is not None:
        px = max(0, min(image.size[0] - 1, px))
        py = max(0, min(image.size[1] - 1, py))
    return px, py


def _is_mostly_black(image: Image.Image, threshold: float = 0.98) -> bool:
    extrema = image.convert("L").getextrema()
    if extrema == (0, 0):
        return True
    hist = image.convert("L").histogram()
    dark = sum(hist[:8])
    total = image.size[0] * image.size[1]
    return total > 0 and (dark / total) >= threshold
