from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from chromasub.models import AppConfig, OverlayStyle


def user_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home()) / "ChromaSub"
    else:
        base = Path.home() / ".chromasub"
    base.mkdir(parents=True, exist_ok=True)
    return base


def palettes_dir() -> Path:
    path = user_data_dir() / "palettes"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return user_data_dir() / "config.json"


def load_config(path: Path | None = None) -> AppConfig:
    cfg_path = path or config_path()
    cfg = AppConfig()
    if not cfg_path.exists():
        return cfg
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cfg
    style_data = data.get("style") or {}
    cfg.input_source = str(data.get("input_source") or cfg.input_source)
    cfg.luna_host = str(data.get("luna_host") or cfg.luna_host)
    cfg.luna_port = int(data.get("luna_port") or cfg.luna_port)
    cfg.textractor_cli = str(data.get("textractor_cli") or "")
    cfg.target_hwnd = int(data.get("target_hwnd") or 0)
    cfg.target_title = str(data.get("target_title") or "")
    cfg.game_slug = str(data.get("game_slug") or "default")
    cfg.demo_mode = bool(data.get("demo_mode") or False)
    cfg.style = OverlayStyle(
        speaker_px=int(style_data.get("speaker_px") or 18),
        jp_px=int(style_data.get("jp_px") or 14),
        cn_px=int(style_data.get("cn_px") or 20),
        y_offset=int(style_data.get("y_offset") or 0),
        jp_first=bool(style_data.get("jp_first", True)),
        mask_mode=str(style_data.get("mask_mode") or "transparent"),
        narration_serif=bool(style_data.get("narration_serif", True)),
        avoid_left_avatar=bool(style_data.get("avoid_left_avatar", True)),
    )
    return cfg


def save_config(cfg: AppConfig, path: Path | None = None) -> None:
    cfg_path = path or config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "input_source": cfg.input_source,
        "luna_host": cfg.luna_host,
        "luna_port": cfg.luna_port,
        "textractor_cli": cfg.textractor_cli,
        "target_hwnd": cfg.target_hwnd,
        "target_title": cfg.target_title,
        "game_slug": cfg.game_slug,
        "demo_mode": cfg.demo_mode,
        "style": {
            "speaker_px": cfg.style.speaker_px,
            "jp_px": cfg.style.jp_px,
            "cn_px": cfg.style.cn_px,
            "y_offset": cfg.style.y_offset,
            "jp_first": cfg.style.jp_first,
            "mask_mode": cfg.style.mask_mode,
            "narration_serif": cfg.style.narration_serif,
            "avoid_left_avatar": cfg.style.avoid_left_avatar,
        },
    }
    cfg_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
