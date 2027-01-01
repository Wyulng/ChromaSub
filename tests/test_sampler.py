from PIL import Image

from chromasub.color.convert import hex_to_rgb, rgb_to_hsv
from chromasub.color.sampler import sample_hair_color


def _is_pinkish(rgb: tuple[int, int, int]) -> bool:
    h, s, v = rgb_to_hsv(rgb)
    hue = h * 360.0
    return s >= 0.12 and v >= 0.45 and (hue >= 320 or hue <= 20)


def test_sample_pink_hair_from_synthetic_bust(pink_bust_frame):
    result = sample_hair_color(pink_bust_frame)
    assert result.fallback is False
    assert result.region in {"bust", "head"}
    assert _is_pinkish(result.hair)
    # Style A reference hair is around #E3AEB0.
    r, g, b = result.hair
    assert r > g and r > b


def test_bottom_left_bust_preferred(pink_bust_frame):
    result = sample_hair_color(pink_bust_frame)
    assert result.region == "bust"


def test_black_hair_falls_back(black_hair_frame):
    result = sample_hair_color(black_hair_frame)
    assert result.fallback is True
    assert "black" in result.reason


def test_silver_hair_falls_back(silver_hair_frame):
    result = sample_hair_color(silver_hair_frame)
    assert result.fallback is True
    assert "silver" in result.reason or "white" in result.reason


def test_cg_only_falls_back(cg_only_frame):
    result = sample_hair_color(cg_only_frame)
    assert result.fallback is True


def test_optional_live_frame_pink_hair(live_frame_path):
    if live_frame_path is None:
        return
    image = Image.open(live_frame_path)
    result = sample_hair_color(image)
    assert result.fallback is False
    assert _is_pinkish(result.hair)
    # Live limelight bust hair is a light pink close to the Style A sample.
    r, g, b = result.hair
    assert r >= 180 and g >= 130 and b >= 130
