from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from chromasub.color.palette import palette_from_sample
from chromasub.color.sampler import sample_hair_color
from chromasub.demo import DEMO_CUES, make_demo_frame
from chromasub.models import OverlayStyle
from chromasub.ui.overlay import OverlayWindow


def render_style_a_preview(path: str | Path, mask_mode: str = "transparent") -> Path:
    """Render Style A onto the synthetic demo frame and save a PNG."""
    app = QApplication.instance() or QApplication([])
    frame = make_demo_frame(1280, 720)
    cue = DEMO_CUES[0]
    sample = sample_hair_color(frame)
    palette = palette_from_sample(sample, name=cue.speaker or "", key=cue.speaker_key or "")

    overlay = OverlayWindow(OverlayStyle(mask_mode=mask_mode))
    overlay.resize(1280, 720)
    overlay.set_cue(cue, palette)
    overlay.setAttribute(Qt.WA_DontShowOnScreen, True)

    image = QImage(QSize(1280, 720), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)

    from PIL.ImageQt import ImageQt

    backdrop = QPixmap.fromImage(ImageQt(frame.convert("RGBA")))
    painter = QPainter(image)
    try:
        painter.drawPixmap(0, 0, backdrop)
        overlay.render(painter, QPoint(0, 0))
    finally:
        painter.end()
    out = Path(path)
    image.save(str(out))
    overlay.close()
    return out
