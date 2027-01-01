import os
from pathlib import Path

import pytest

from chromasub.config import load_config, save_config
from chromasub.models import AppConfig, OverlayStyle
from chromasub.ui.overlay import (
    AVATAR_LEFT_INSET_RATIO,
    GRADIENT_BOTTOM_OPACITY,
    GRADIENT_TOP_OPACITY,
    gradient_mask_box,
    subtitle_layout_box,
)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from chromasub.ui.fonts import (  # noqa: E402
    DEFAULT_CN_PX,
    DEFAULT_JP_PX,
    DEFAULT_SPEAKER_PX,
    scaled_overlay_fonts,
)


def test_default_left_inset_avoids_bottom_left_avatar():
    width, height = 1440, 810
    left, max_width, _ = subtitle_layout_box(width, height, avoid_left_avatar=True)
    flush, flush_width, _ = subtitle_layout_box(width, height, avoid_left_avatar=False)

    assert abs(left / width - AVATAR_LEFT_INSET_RATIO) < 0.01
    assert left == int(round(width * 0.19))
    assert flush < left
    assert flush_width > max_width
    assert left + max_width < width


def test_gradient_mask_starts_at_left_inset_and_deepens_to_085():
    width, height = 1440, 810
    start_x, y, mask_w, mask_h = gradient_mask_box(width, height, avoid_left_avatar=True)
    flush_x, _, flush_w, _ = gradient_mask_box(width, height, avoid_left_avatar=False)
    left, _, _ = subtitle_layout_box(width, height, avoid_left_avatar=True)

    assert start_x == left
    assert start_x == int(round(width * 0.19))
    assert y == 0
    assert mask_w == width - start_x
    assert mask_h == height
    assert flush_x == 0
    assert flush_w == width
    assert GRADIENT_TOP_OPACITY == 0.0
    assert abs(GRADIENT_BOTTOM_OPACITY - 0.85) < 1e-9


def test_avatar_avoidance_roundtrips_in_config(tmp_path: Path):
    path = tmp_path / "config.json"
    cfg = AppConfig()
    assert cfg.style.avoid_left_avatar is True
    cfg.style.avoid_left_avatar = False
    save_config(cfg, path)
    loaded = load_config(path)
    assert loaded.style.avoid_left_avatar is False

    cfg.style.avoid_left_avatar = True
    save_config(cfg, path)
    assert load_config(path).style.avoid_left_avatar is True


def test_default_fonts_scale_down_at_1440x810():
    style = OverlayStyle()
    assert style.speaker_px == DEFAULT_SPEAKER_PX == 18
    assert style.jp_px == DEFAULT_JP_PX == 14
    assert style.cn_px == DEFAULT_CN_PX == 20

    speaker, jp, cn = scaled_overlay_fonts(style, 810)
    assert 17 <= speaker <= 19
    assert 13 <= jp <= 14
    assert 19 <= cn <= 21

    compact = scaled_overlay_fonts(style, 540)
    assert 17 <= compact[0] <= 19
    assert 13 <= compact[1] <= 14
    assert 19 <= compact[2] <= 21
    taller = scaled_overlay_fonts(style, 1080)
    assert taller[0] >= speaker
    assert taller[1] >= jp
    assert taller[2] >= cn
