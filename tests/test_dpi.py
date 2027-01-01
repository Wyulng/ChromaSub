from chromasub.ui.overlay import subtitle_layout_box
from chromasub.win32.dpi import (
    capture_pixel_to_logical_point,
    logical_point_to_capture_pixel,
    logical_rect_to_physical,
    physical_rect_to_logical,
    resolve_dpi_scale,
    scale_from_dpi,
    scale_from_percent,
)


def test_scale_from_common_windows_dpi():
    assert scale_from_dpi(96) == 1.0
    assert scale_from_dpi(120) == 1.25
    assert scale_from_dpi(144) == 1.5
    assert scale_from_dpi(192) == 2.0
    assert scale_from_percent(150) == 1.5
    assert resolve_dpi_scale(dpi=144) == 1.5
    assert resolve_dpi_scale(device_pixel_ratio=1.25) == 1.25


def test_physical_to_logical_100_125_150_200():
    physical = (0, 0, 1920, 1080)
    assert physical_rect_to_logical(*physical, 1.0) == (0, 0, 1920, 1080)
    assert physical_rect_to_logical(*physical, 1.25) == (0, 0, 1536, 864)
    assert physical_rect_to_logical(*physical, 1.5) == (0, 0, 1280, 720)
    assert physical_rect_to_logical(*physical, 2.0) == (0, 0, 960, 540)


def test_physical_to_logical_nonzero_offsets():
    # Game client not at the desktop origin, typical after a window drag.
    cases = (
        (1.0, (120, 80, 1280, 720), (120, 80, 1280, 720)),
        (1.25, (150, 90, 1280, 720), (120, 72, 1024, 576)),
        (1.5, (150, 90, 1280, 720), (100, 60, 853, 480)),
        (2.0, (200, 100, 1280, 720), (100, 50, 640, 360)),
    )
    for scale, physical, expected in cases:
        assert physical_rect_to_logical(*physical, scale) == expected
        back = logical_rect_to_physical(*expected, scale)
        # Round-trip stays within 1 physical pixel after integer rounding.
        for got, want in zip(back, physical):
            assert abs(got - want) <= 1


def test_per_monitor_mapping_uses_local_scale_and_screen_origin():
    # Primary 1920x1080 @ 100%, secondary starts at physical x=1920 @ 150%.
    logical = physical_rect_to_logical(
        1920 + 150,
        90,
        1280,
        720,
        1.5,
        monitor_physical=(1920, 0, 1920, 1080),
        screen_logical=(1920, 0, 1280, 720),
    )
    assert logical == (2020, 60, 853, 480)


def test_capture_sampling_coords_roundtrip_with_overlay_logical():
    for scale in (1.0, 1.25, 1.5, 2.0):
        px, py = logical_point_to_capture_pixel(100, 40, scale)
        lx, ly = capture_pixel_to_logical_point(px, py, scale)
        assert abs(lx - 100) < 1.0
        assert abs(ly - 40) < 1.0
        if scale == 1.5:
            assert (px, py) == (150, 60)


def test_subtitle_margins_leave_room_at_common_logical_sizes():
    # Logical sizes that correspond to a 1280x720 physical client at each scale.
    sizes = (
        (1280, 720),  # 100%
        (1024, 576),  # 125%
        (853, 480),  # 150%
        (640, 360),  # 200%
    )
    for width, height in sizes:
        left_inset, max_width, bottom_pad = subtitle_layout_box(width, height)
        flush_left, flush_width, _ = subtitle_layout_box(width, height, avoid_left_avatar=False)
        assert left_inset >= int(round(width * 0.19)) - 1
        assert flush_left >= 36
        assert flush_left < left_inset
        assert bottom_pad >= 32
        assert left_inset + max_width < width
        assert flush_left + flush_width < width
        assert bottom_pad < height
