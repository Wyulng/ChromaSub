from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase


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
