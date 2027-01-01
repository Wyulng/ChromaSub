from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase

from chromasub.models import OverlayStyle

# Defaults are tuned for a 1440×810 client. Overlay paint scales them with height.
REFERENCE_FONT_HEIGHT = 810
DEFAULT_SPEAKER_PX = 18
DEFAULT_JP_PX = 14
DEFAULT_CN_PX = 20

DIALOGUE_FAMILIES = [
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "WenQuanYi Micro Hei",
    "Sans Serif",
]

SERIF_FAMILIES = [
    "SimSun",
    "NSimSun",
    "Noto Serif CJK SC",
    "Source Han Serif SC",
    "Songti SC",
    "Serif",
]


def _pick_family(candidates: list[str]) -> str:
    available = set(QFontDatabase.families())
    for name in candidates:
        if name in available:
            return name
    return candidates[-1]


def scaled_overlay_fonts(style: OverlayStyle, height: int) -> tuple[int, int, int]:
    """Scale configured base sizes with the game client height.

    At the 810 px reference height the defaults resolve to speaker 18,
    Japanese 14, and Chinese 20 logical pixels.
    """
    height = max(1, int(height))
    # One step smaller than the old 26/20/30 sizes. Scale gently around the
    # 810 px reference so 150% DPI clients stay in the readable target band.
    ratio = height / float(REFERENCE_FONT_HEIGHT)
    ratio = min(1.20, max(0.95, ratio))
    speaker = max(12, int(round(int(style.speaker_px) * ratio)))
    jp = max(10, int(round(int(style.jp_px) * ratio)))
    cn = max(12, int(round(int(style.cn_px) * ratio)))
    return speaker, jp, cn


def dialogue_font(px: int, bold: bool = False) -> QFont:
    font = QFont(_pick_family(DIALOGUE_FAMILIES))
    font.setPixelSize(max(10, int(px)))
    font.setBold(bold)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


def narration_font(px: int, bold: bool = False) -> QFont:
    font = QFont(_pick_family(SERIF_FAMILIES))
    font.setPixelSize(max(10, int(px)))
    font.setBold(bold)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font
