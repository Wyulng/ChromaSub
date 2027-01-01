import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")


def test_demo_backdrop_is_not_topmost_and_overlay_is():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from chromasub.app import DemoBackdrop
    from chromasub.ui.overlay import OverlayWindow

    app = QApplication.instance() or QApplication([])
    demo = DemoBackdrop()
    overlay = OverlayWindow()
    try:
        assert not bool(demo.windowFlags() & Qt.WindowStaysOnTopHint)
        assert bool(overlay.windowFlags() & Qt.WindowStaysOnTopHint)
        overlay.set_demo_rect((40, 40, 853, 480))
        geo = overlay.geometry()
        assert (geo.x(), geo.y(), geo.width(), geo.height()) == (40, 40, 853, 480)
    finally:
        overlay.close()
        demo.close()
        app.processEvents()
