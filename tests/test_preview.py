import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")


def test_style_a_preview_renders(tmp_path: Path):
    from chromasub.ui.preview import render_style_a_preview

    out = render_style_a_preview(tmp_path / "style_a.png", mask_mode="transparent")
    assert out.exists()
    assert out.stat().st_size > 1000

    masked = render_style_a_preview(tmp_path / "style_a_mask.png", mask_mode="gradient")
    assert masked.exists()
