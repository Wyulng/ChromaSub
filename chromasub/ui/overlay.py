from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QWidget

from chromasub.color.convert import hex_to_rgb
from chromasub.color.palette import fallback_palette
from chromasub.models import CharacterPalette, OverlayStyle, SubtitleCue
from chromasub.ui.fonts import dialogue_font, narration_font, scaled_overlay_fonts
from chromasub.win32.windows import get_client_rect_qt, is_window_alive, make_click_through

# Extra inset so stroked / glowing glyphs never kiss the client edge.
STROKE_INSET = 12
# Game dialogue starts to the right of the bottom-left speaker bust.
AVATAR_LEFT_INSET_RATIO = 0.19
GRADIENT_MASK_RGB = (0x10, 0x1C, 0x3E)
GRADIENT_TOP_OPACITY = 0.0
GRADIENT_BOTTOM_OPACITY = 0.92
GRADIENT_BAND_TOP_RATIO = 0.72
GRADIENT_LEFT_FEATHER_PX = 42


def _qcolor(value: str, alpha: int = 255) -> QColor:
    r, g, b = hex_to_rgb(value)
    return QColor(r, g, b, alpha)


def subtitle_layout_box(
    width: int,
    height: int,
    avoid_left_avatar: bool = True,
) -> tuple[int, int, int]:
    """Return (left_inset, max_text_width, bottom_pad) that stay inside the client.

    By default the left inset is ~19% of client width so the speaker badge and
    bilingual lines sit in the game dialogue area and leave the bottom-left
    bust uncovered. Flush-left mode keeps the older edge margin.
    """
    width = max(1, int(width))
    height = max(1, int(height))
    right_margin = max(36, int(width * 0.045)) + STROKE_INSET
    if avoid_left_avatar:
        left_inset = max(right_margin, int(round(width * AVATAR_LEFT_INSET_RATIO)))
    else:
        left_inset = right_margin
    max_width = max(48, width - left_inset - right_margin)
    bottom_pad = max(32, int(height * 0.06)) + STROKE_INSET
    return left_inset, max_width, bottom_pad


def gradient_band_top(height: int) -> int:
    height = max(1, int(height))
    return min(height - 1, max(0, int(round(height * GRADIENT_BAND_TOP_RATIO))))


def gradient_left_inset(width: int, avoid_left_avatar: bool = True) -> int:
    left_inset, _, _ = subtitle_layout_box(width, 1, avoid_left_avatar)
    return left_inset if avoid_left_avatar else 0


def gradient_mask_box(
    width: int,
    height: int,
    avoid_left_avatar: bool = True,
) -> tuple[int, int, int, int]:
    """Return (x, y, w, h) of the optional deep-blue gradient fill.

    The mask is confined to the bottom dialogue band. When avatar avoidance is
    on, painting begins a short feather before the ~19% inset so the left edge
    fades in instead of cutting vertically through the sprites.
    """
    width = max(1, int(width))
    height = max(1, int(height))
    top = gradient_band_top(height)
    inset = gradient_left_inset(width, avoid_left_avatar)
    if avoid_left_avatar:
        start_x = max(0, inset - GRADIENT_LEFT_FEATHER_PX)
    else:
        start_x = 0
    return start_x, top, max(1, width - start_x), max(1, height - top)


def gradient_vertical_alpha(y: int, height: int) -> float:
    """Alpha of the dialogue-band gradient: 0 above/at the band top, ~0.92 at bottom."""
    height = max(1, int(height))
    y = int(y)
    top = gradient_band_top(height)
    if y < top:
        return 0.0
    span = max(1, height - 1 - top)
    t = min(1.0, max(0.0, (y - top) / span))
    return GRADIENT_TOP_OPACITY + (GRADIENT_BOTTOM_OPACITY - GRADIENT_TOP_OPACITY) * t


def gradient_horizontal_factor(
    x: int,
    width: int,
    avoid_left_avatar: bool = True,
) -> float:
    """Horizontal feather: 0 left of the fade, 1.0 at/after the avatar inset."""
    if not avoid_left_avatar:
        return 1.0
    inset = gradient_left_inset(width, True)
    feather = max(1, GRADIENT_LEFT_FEATHER_PX)
    start = max(0, inset - feather)
    x = int(x)
    if x < start:
        return 0.0
    if x >= inset:
        return 1.0
    return (x - start) / float(max(1, inset - start))


def gradient_mask_alpha(
    x: int,
    y: int,
    width: int,
    height: int,
    avoid_left_avatar: bool = True,
) -> float:
    return gradient_vertical_alpha(y, height) * gradient_horizontal_factor(
        x, width, avoid_left_avatar
    )


class OverlayWindow(QWidget):
    def __init__(self, style: Optional[OverlayStyle] = None):
        super().__init__(None)
        self.style = style or OverlayStyle()
        self.cue = SubtitleCue(None, None, "", "", True)
        self.palette = fallback_palette("default")
        self.target_hwnd = 0
        self.demo_rect: Optional[tuple[int, int, int, int]] = None
        self.click_through = True

        self.setWindowTitle("ChromaSub Overlay")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._track_timer = QTimer(self)
        self._track_timer.setInterval(50)
        self._track_timer.timeout.connect(self._track_target)
        self._track_timer.start()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_native_styles()

    def set_style(self, style: OverlayStyle) -> None:
        self.style = style
        self.update()

    def set_cue(self, cue: SubtitleCue, palette: Optional[CharacterPalette] = None) -> None:
        self.cue = cue
        if palette is not None:
            self.palette = palette
        elif cue.narration:
            self.palette = fallback_palette("narration")
        self.update()

    def attach_hwnd(self, hwnd: int) -> None:
        self.target_hwnd = int(hwnd or 0)
        self.demo_rect = None
        self._track_target()

    def set_demo_rect(self, rect: tuple[int, int, int, int]) -> None:
        self.demo_rect = rect
        self.target_hwnd = 0
        self.setGeometry(*rect)
        self.keep_on_top()

    def keep_on_top(self) -> None:
        self.raise_()
        self._apply_native_styles()

    def _apply_native_styles(self) -> None:
        if self.click_through:
            make_click_through(int(self.winId()))

    def _track_target(self) -> None:
        if self.demo_rect:
            if self.geometry().getRect() != self.demo_rect:
                self.setGeometry(*self.demo_rect)
            self.keep_on_top()
            return
        if not self.target_hwnd:
            return
        if not is_window_alive(self.target_hwnd):
            return
        rect = get_client_rect_qt(self.target_hwnd)
        if not rect:
            return
        x, y, w, h = rect
        geo = self.geometry()
        if (geo.x(), geo.y(), geo.width(), geo.height()) != (x, y, w, h):
            self.setGeometry(x, y, w, h)
        self._apply_native_styles()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setRenderHint(QPainter.TextAntialiasing, True)
            rect = self.rect()

            if self.style.mask_mode == "gradient":
                self._paint_gradient_mask(painter, rect)

            if self.cue.has_text:
                self._paint_style_a(painter, rect)
        except Exception:
            # A single paint failure must never kill the overlay update loop.
            pass
        finally:
            painter.end()

    def _paint_gradient_mask(self, painter: QPainter, rect: QRect) -> None:
        # Optional mode only. Bottom dialogue band, transparent upper screen.
        width = max(1, rect.width())
        height = max(1, rect.height())
        start_x, start_y, mask_w, mask_h = gradient_mask_box(
            width,
            height,
            self.style.avoid_left_avatar,
        )
        red, green, blue = GRADIENT_MASK_RGB
        image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        for y in range(start_y, height):
            vertical = gradient_vertical_alpha(y, height)
            if vertical <= 0.0:
                continue
            for x in range(start_x, width):
                alpha = vertical * gradient_horizontal_factor(
                    x, width, self.style.avoid_left_avatar
                )
                if alpha <= 0.0:
                    continue
                a = int(round(alpha * 255))
                image.setPixel(
                    x,
                    y,
                    QColor(
                        (red * a) // 255,
                        (green * a) // 255,
                        (blue * a) // 255,
                        a,
                    ).rgba(),
                )
        painter.drawImage(0, 0, image)

    def _paint_style_a(self, painter: QPainter, rect: QRect) -> None:
        margin_x, max_width, bottom_pad = subtitle_layout_box(
            rect.width(),
            rect.height(),
            self.style.avoid_left_avatar,
        )
        narration = self.cue.narration
        palette = fallback_palette("narration") if narration else self.palette

        speaker_px, jp_px, cn_px = scaled_overlay_fonts(self.style, rect.height())
        speaker_font = dialogue_font(speaker_px, bold=True)
        if narration and self.style.narration_serif:
            jp_font = narration_font(jp_px, bold=False)
            cn_font = narration_font(cn_px, bold=True)
        else:
            jp_font = dialogue_font(jp_px, bold=False)
            cn_font = dialogue_font(cn_px, bold=True)

        jp_lines = self._wrap(self.cue.jp, jp_font, max_width) if self.cue.jp else []
        cn_lines = self._wrap(self.cue.cn, cn_font, max_width) if self.cue.cn else []
        first, second = (jp_lines, cn_lines) if self.style.jp_first else (cn_lines, jp_lines)
        first_font, second_font = (jp_font, cn_font) if self.style.jp_first else (cn_font, jp_font)

        first_h = QFontMetrics(first_font).height()
        second_h = QFontMetrics(second_font).height()
        speaker_h = QFontMetrics(speaker_font).height()

        block_h = 0
        if self.cue.speaker and not narration:
            block_h += speaker_h + 14
        if first:
            block_h += len(first) * (first_h + 4)
        if second:
            block_h += 6 + len(second) * (second_h + 4)

        y = rect.height() - bottom_pad - block_h - int(self.style.y_offset)
        y = max(12 + STROKE_INSET, y)
        # Keep the last baseline above the bottom inset even after wrapping.
        overflow = (y + block_h + bottom_pad) - rect.height()
        if overflow > 0:
            y = max(8, y - overflow)

        if self.cue.speaker and not narration:
            y = self._paint_speaker(painter, margin_x, y, self.cue.speaker, speaker_font, palette)
            y += 10

        outline = _qcolor(palette.outline)
        glow = _qcolor(palette.glow)
        if first:
            for line in first:
                self._paint_stroked_text(painter, margin_x, y, line, first_font, outline, glow, narration)
                y += first_h + 4
        if second:
            y += 4
            for line in second:
                self._paint_stroked_text(painter, margin_x, y, line, second_font, outline, glow, narration)
                y += second_h + 4

    def _paint_speaker(
        self,
        painter: QPainter,
        x: int,
        y: int,
        name: str,
        font: QFont,
        palette: CharacterPalette,
    ) -> int:
        metrics = QFontMetrics(font)
        text_w = metrics.horizontalAdvance(name)
        text_h = metrics.height()
        pad_x, pad_y = 12, 5
        badge = QRectF(x, y, text_w + pad_x * 2 + 4, text_h + pad_y * 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(_qcolor(palette.outline, 118))
        painter.drawRoundedRect(badge, 4, 4)
        painter.setBrush(_qcolor(palette.hair, 235))
        painter.drawRect(QRectF(x, y, 4, badge.height()))
        baseline = y + pad_y + metrics.ascent()
        self._paint_stroked_text(
            painter,
            int(x + 4 + pad_x),
            int(y + pad_y),
            name,
            font,
            _qcolor(palette.outline),
            _qcolor(palette.glow),
            narration=False,
        )
        return int(badge.bottom())

    def _paint_stroked_text(
        self,
        painter: QPainter,
        x: int,
        y: int,
        text: str,
        font: QFont,
        outline: QColor,
        glow: QColor,
        narration: bool,
    ) -> None:
        metrics = QFontMetrics(font)
        baseline = y + metrics.ascent()
        path = QPainterPath()
        path.addText(QPointF(x, baseline), font, text)

        # Subtle low-intensity glow, restrained rather than neon.
        glow_alpha = 36 if narration else 52
        for width, alpha in ((8.0, glow_alpha // 2), (5.0, glow_alpha)):
            pen = QPen(QColor(glow.red(), glow.green(), glow.blue(), alpha))
            pen.setWidthF(width)
            pen.setJoinStyle(Qt.RoundJoin)
            pen.setCapStyle(Qt.RoundCap)
            painter.strokePath(path, pen)

        stroke = QPen(QColor(outline.red(), outline.green(), outline.blue(), 235))
        stroke.setWidthF(3.4 if not narration else 2.6)
        stroke.setJoinStyle(Qt.RoundJoin)
        stroke.setCapStyle(Qt.RoundCap)
        painter.strokePath(path, stroke)
        painter.fillPath(path, QColor(255, 255, 255))

    def _wrap(self, text: str, font: QFont, max_width: int) -> list[str]:
        metrics = QFontMetrics(font)
        usable = max(24, int(max_width) - STROKE_INSET)
        lines: list[str] = []
        for paragraph in (text or "").splitlines() or [""]:
            if not paragraph:
                continue
            current = ""
            for ch in paragraph:
                trial = current + ch
                if current and metrics.horizontalAdvance(trial) > usable:
                    lines.append(current)
                    current = ch
                else:
                    current = trial
            if current:
                lines.append(current)
        return lines
