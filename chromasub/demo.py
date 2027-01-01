from __future__ import annotations

from PIL import Image, ImageDraw

from chromasub.models import SubtitleCue

DEMO_CUES = [
    SubtitleCue(
        speaker="惠凪",
        speaker_key="惠凪",
        jp="あ、いえ。全然。美味しそうだなーって見る専門です。お菓子作りはおろか、簡単な料理もしないので",
        cn="啊、不，完全不会。只是好像很好吃就看了，别说做糕点了，连随便做两个菜都不会",
        narration=False,
    ),
    SubtitleCue(
        speaker="惠凪",
        speaker_key="惠凪",
        jp="料理か…。私は見る専門です。",
        cn="做饭吗…我只是负责看的。",
        narration=False,
    ),
    SubtitleCue(
        speaker=None,
        speaker_key=None,
        jp="放課後の教室に、夕方の光が差し込んでいた。",
        cn="放学后的教室里，洒进了傍晚的光线。",
        narration=True,
    ),
]


def make_demo_frame(width: int = 1280, height: int = 720) -> Image.Image:
    """Synthetic classroom frame with a pink-haired bust. No copyrighted assets."""
    img = Image.new("RGB", (width, height), (214, 206, 190))
    draw = ImageDraw.Draw(img)

    # Ceiling lights
    draw.rectangle([0, 0, width, 70], fill=(232, 228, 220))
    for x in (80, 420, 760, 1100):
        draw.rectangle([x, 18, x + 180, 34], fill=(250, 250, 246))

    # Chalkboard
    draw.rectangle([int(width * 0.22), 110, int(width * 0.92), int(height * 0.58)], fill=(46, 58, 52))
    draw.rectangle(
        [int(width * 0.22), 110, int(width * 0.92), int(height * 0.58)],
        outline=(92, 78, 58),
        width=8,
    )

    # Clock
    cx, cy, r = int(width * 0.78), 150, 28
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(230, 230, 226), outline=(90, 90, 90), width=3)

    # Floor / dialogue band
    draw.rectangle([0, int(height * 0.62), width, height], fill=(92, 78, 64))
    draw.rectangle([0, int(height * 0.70), width, height], fill=(28, 42, 78))

    _draw_bust(draw, origin=(36, int(height * 0.58)), scale=1.0)
    _draw_portrait(draw, center=(int(width * 0.50), int(height * 0.34)), scale=1.15)
    return img


def _draw_portrait(draw: ImageDraw.ImageDraw, center: tuple[int, int], scale: float) -> None:
    cx, cy = center
    hair = (227, 174, 176)
    hair_dark = (196, 132, 140)
    skin = (244, 214, 198)
    # Hair mass
    draw.ellipse(
        [cx - int(150 * scale), cy - int(170 * scale), cx + int(150 * scale), cy + int(150 * scale)],
        fill=hair,
    )
    draw.pieslice(
        [cx - int(160 * scale), cy - int(40 * scale), cx - int(40 * scale), cy + int(210 * scale)],
        80,
        280,
        fill=hair_dark,
    )
    draw.pieslice(
        [cx + int(40 * scale), cy - int(40 * scale), cx + int(160 * scale), cy + int(210 * scale)],
        260,
        100,
        fill=hair_dark,
    )
    # Face
    draw.ellipse(
        [cx - int(78 * scale), cy - int(70 * scale), cx + int(78 * scale), cy + int(100 * scale)],
        fill=skin,
    )
    # Eyes
    eye_y = cy + int(8 * scale)
    draw.ellipse([cx - int(42 * scale), eye_y, cx - int(18 * scale), eye_y + int(22 * scale)], fill=(92, 42, 78))
    draw.ellipse([cx + int(18 * scale), eye_y, cx + int(42 * scale), eye_y + int(22 * scale)], fill=(92, 42, 78))
    # Clip
    draw.rectangle(
        [cx - int(92 * scale), cy - int(78 * scale), cx - int(62 * scale), cy - int(64 * scale)],
        fill=(64, 168, 164),
    )


def _draw_bust(draw: ImageDraw.ImageDraw, origin: tuple[int, int], scale: float) -> None:
    x, y = origin
    hair = (227, 174, 176)
    skin = (244, 214, 198)
    draw.ellipse([x, y, x + int(210 * scale), y + int(250 * scale)], fill=hair)
    draw.ellipse(
        [x + int(48 * scale), y + int(58 * scale), x + int(162 * scale), y + int(188 * scale)],
        fill=skin,
    )
    draw.ellipse(
        [x + int(70 * scale), y + int(108 * scale), x + int(92 * scale), y + int(128 * scale)],
        fill=(92, 42, 78),
    )
    draw.ellipse(
        [x + int(118 * scale), y + int(108 * scale), x + int(140 * scale), y + int(128 * scale)],
        fill=(92, 42, 78),
    )
    draw.polygon(
        [
            (x + int(40 * scale), y + int(200 * scale)),
            (x + int(170 * scale), y + int(200 * scale)),
            (x + int(200 * scale), y + int(280 * scale)),
            (x + int(10 * scale), y + int(280 * scale)),
        ],
        fill=(92, 104, 128),
    )
