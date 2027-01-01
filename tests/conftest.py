from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PIL import Image, ImageDraw

from chromasub.demo import make_demo_frame


@pytest.fixture
def demo_frame() -> Image.Image:
    return make_demo_frame(1280, 720)


@pytest.fixture
def pink_bust_frame() -> Image.Image:
    return make_demo_frame(1280, 720)


@pytest.fixture
def black_hair_frame() -> Image.Image:
    img = Image.new("RGB", (1280, 720), (210, 204, 190))
    draw = ImageDraw.Draw(img)
    draw.rectangle([280, 90, 1180, 420], fill=(48, 58, 52))
    # Bottom-left bust with black hair and skin face.
    draw.ellipse([40, 430, 250, 690], fill=(28, 28, 32))
    draw.ellipse([88, 488, 202, 618], fill=(236, 206, 190))
    # Upper-center portrait
    draw.ellipse([500, 70, 800, 360], fill=(24, 24, 28))
    draw.ellipse([560, 130, 740, 320], fill=(236, 206, 190))
    return img


@pytest.fixture
def silver_hair_frame() -> Image.Image:
    img = Image.new("RGB", (1280, 720), (210, 204, 190))
    draw = ImageDraw.Draw(img)
    draw.rectangle([280, 90, 1180, 420], fill=(48, 58, 52))
    draw.ellipse([40, 430, 250, 690], fill=(228, 230, 236))
    draw.ellipse([88, 488, 202, 618], fill=(236, 206, 190))
    draw.ellipse([500, 70, 800, 360], fill=(232, 234, 240))
    draw.ellipse([560, 130, 740, 320], fill=(236, 206, 190))
    return img


@pytest.fixture
def cg_only_frame() -> Image.Image:
    img = Image.new("RGB", (1280, 720), (86, 112, 148))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 420, 1280, 720], fill=(46, 78, 64))
    draw.ellipse([900, 80, 1040, 220], fill=(240, 220, 120))
    return img


@pytest.fixture
def live_frame_path() -> Path | None:
    candidates = [
        Path("/workspace/limelight_live_frame.png"),
        Path("/home/ubuntu/.cursor/projects/workspace/uploads/limelight_live_frame_553f.png"),
        Path("/tmp/chromasub_probe/live.png"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return None
