from pathlib import Path

from chromasub.color.convert import contrast_ratio, hex_to_rgb, relative_luminance, rgb_to_hsv
from chromasub.color.palette import PaletteStore, derive_outline_and_glow, fallback_palette, palette_from_sample
from chromasub.color.sampler import sample_hair_color
from chromasub.models import SampleResult


def test_derive_outline_and_glow_from_style_a_sample():
    outline, glow = derive_outline_and_glow("#E3AEB0")
    o = hex_to_rgb(outline)
    g = hex_to_rgb(glow)
    target_o = hex_to_rgb("#6B292D")
    target_g = hex_to_rgb("#EB7C81")
    for got, expected in ((o, target_o), (g, target_g)):
        assert all(abs(a - b) <= 16 for a, b in zip(got, expected))

    # Outline must stay dark and saturated enough for white text.
    assert relative_luminance(o) < 0.20
    assert contrast_ratio(o, (255, 255, 255)) >= 4.5
    _, osat, oval = rgb_to_hsv(o)
    assert osat >= 0.45
    assert oval <= 0.50

    # Glow is more saturated than the source hair, but not a heavy neon.
    _, hair_s, _ = rgb_to_hsv(hex_to_rgb("#E3AEB0"))
    _, glow_s, glow_v = rgb_to_hsv(g)
    assert glow_s > hair_s
    assert glow_s <= 0.70
    assert glow_v >= 0.80


def test_achromatic_fallback_palettes():
    black = fallback_palette("black")
    silver = fallback_palette("silver")
    assert contrast_ratio(hex_to_rgb(black.outline), (255, 255, 255)) >= 4.5
    assert contrast_ratio(hex_to_rgb(silver.outline), (255, 255, 255)) >= 4.5


def test_palette_json_persistence(tmp_path: Path):
    store = PaletteStore(tmp_path)
    sample = SampleResult(hair=(227, 174, 176), region="bust", fallback=False, reason="ok")
    palette = palette_from_sample(sample, name="恵凪", key="惠凪")
    store.put("limelight_lj", palette)

    loaded = store.get("limelight_lj", "惠凪")
    assert loaded is not None
    assert loaded.hair == palette.hair
    assert loaded.outline == palette.outline
    assert loaded.glow == palette.glow
    assert loaded.source == "sampled"

    path = store.path_for("limelight_lj")
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert "惠凪" in text
    assert palette.hair in text

    overridden = store.override("limelight_lj", "惠凪", "#E3AEB0", name="惠凪")
    assert overridden.source == "override"
    again = store.get("limelight_lj", "惠凪")
    assert again is not None
    assert again.source == "override"
    assert again.hair.upper() == "#E3AEB0"


def test_sampled_demo_palette_roundtrip(tmp_path: Path, pink_bust_frame):
    store = PaletteStore(tmp_path)
    sample = sample_hair_color(pink_bust_frame)
    palette = palette_from_sample(sample, name="惠凪", key="惠凪")
    store.put("demo", palette)
    loaded = store.get("demo", "惠凪")
    assert loaded is not None
    assert loaded.hair.startswith("#")
    assert loaded.outline.startswith("#")
