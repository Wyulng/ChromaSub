from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from chromasub.color.convert import (
    clamp,
    contrast_ratio,
    hex_to_rgb,
    hsv_to_rgb,
    rgb_to_hex,
    rgb_to_hsv,
)
from chromasub.models import CharacterPalette, SampleResult
from chromasub.text.cleaner import normalize_speaker_key

WHITE = (255, 255, 255)

FALLBACKS = {
    "default": CharacterPalette(
        name="",
        key="",
        hair="#C8D0DC",
        outline="#1E2A44",
        glow="#8FA4C8",
        source="fallback",
    ),
    "black": CharacterPalette(
        name="",
        key="",
        hair="#2C2C32",
        outline="#121218",
        glow="#7A7A88",
        source="fallback",
    ),
    "silver": CharacterPalette(
        name="",
        key="",
        hair="#E4E6EE",
        outline="#3A3F4A",
        glow="#B8BCC8",
        source="fallback",
    ),
    "narration": CharacterPalette(
        name="",
        key="",
        hair="#D8D2C8",
        outline="#2A2724",
        glow="#8A847C",
        source="fallback",
    ),
}


def slugify_game(name: str) -> str:
    text = (name or "default").strip().lower()
    text = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", text, flags=re.U)
    text = re.sub(r"_+", "_", text).strip("_")
    return text or "default"


def derive_outline_and_glow(hair: str | tuple[int, int, int]) -> tuple[str, str]:
    """Turn a sampled hair color into a dark-saturated outline and a subtle glow.

    Example from the Style A brief: #E3AEB0 -> outline #6B292D, glow #EB7C81.
    """
    rgb = hex_to_rgb(hair) if isinstance(hair, str) else tuple(int(c) for c in hair)
    h, s, v = rgb_to_hsv(rgb)  # h in 0..1

    if s < 0.12:
        # Achromatic hair: keep a readable neutral outline.
        if v < 0.35:
            return FALLBACKS["black"].outline, FALLBACKS["black"].glow
        if v > 0.78:
            return FALLBACKS["silver"].outline, FALLBACKS["silver"].glow
        return FALLBACKS["default"].outline, FALLBACKS["default"].glow

    outline_s = clamp(max(s * 2.55, 0.52), 0.52, 0.78)
    outline_v = 0.42
    glow_s = clamp(max(s * 2.05, 0.42), 0.42, 0.62)
    glow_v = 0.91

    outline = hsv_to_rgb(h, outline_s, outline_v)
    glow = hsv_to_rgb(h, glow_s, glow_v)

    # Guarantee white text remains readable against the outline.
    if contrast_ratio(outline, WHITE) < 4.5:
        outline_v = 0.32
        outline = hsv_to_rgb(h, min(0.82, outline_s + 0.06), outline_v)

    return rgb_to_hex(outline), rgb_to_hex(glow)


def fallback_palette(kind: str = "default") -> CharacterPalette:
    base = FALLBACKS.get(kind) or FALLBACKS["default"]
    return CharacterPalette(
        name="",
        key="",
        hair=base.hair,
        outline=base.outline,
        glow=base.glow,
        source="fallback",
    )


def palette_from_sample(
    sample: SampleResult,
    name: str = "",
    key: str = "",
) -> CharacterPalette:
    if sample.fallback:
        kind = "default"
        reason = sample.reason or ""
        if "black" in reason:
            kind = "black"
        elif "silver" in reason or "white" in reason:
            kind = "silver"
        pal = fallback_palette(kind)
        pal.name = name
        pal.key = key or normalize_speaker_key(name)
        pal.updated_at = _now()
        return pal

    hair_hex = rgb_to_hex(sample.hair)
    outline, glow = derive_outline_and_glow(sample.hair)
    return CharacterPalette(
        name=name,
        key=key or normalize_speaker_key(name),
        hair=hair_hex,
        outline=outline,
        glow=glow,
        source="sampled",
        updated_at=_now(),
    )


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class PaletteStore:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path_for(self, game_slug: str) -> Path:
        return self.directory / f"{slugify_game(game_slug)}.json"

    def load_game(self, game_slug: str) -> dict:
        path = self.path_for(game_slug)
        if not path.exists():
            return {"game": slugify_game(game_slug), "characters": {}}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"game": slugify_game(game_slug), "characters": {}}
        if not isinstance(data, dict):
            return {"game": slugify_game(game_slug), "characters": {}}
        data.setdefault("game", slugify_game(game_slug))
        data.setdefault("characters", {})
        return data

    def save_game(self, game_slug: str, data: dict) -> Path:
        path = self.path_for(game_slug)
        payload = {
            "game": slugify_game(game_slug),
            "characters": data.get("characters") or {},
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def get(self, game_slug: str, speaker_key: str) -> Optional[CharacterPalette]:
        if not speaker_key:
            return None
        data = self.load_game(game_slug)
        raw = (data.get("characters") or {}).get(speaker_key)
        if not raw:
            # Also try normalized lookup against stored keys.
            for key, value in (data.get("characters") or {}).items():
                if normalize_speaker_key(key) == speaker_key:
                    raw = value
                    speaker_key = key
                    break
        if not raw:
            return None
        return CharacterPalette.from_dict(raw, fallback_key=speaker_key)

    def put(self, game_slug: str, palette: CharacterPalette) -> CharacterPalette:
        data = self.load_game(game_slug)
        key = palette.key or normalize_speaker_key(palette.name)
        palette.key = key
        if not palette.updated_at:
            palette.updated_at = _now()
        data.setdefault("characters", {})[key] = palette.to_dict()
        self.save_game(game_slug, data)
        return palette

    def override(
        self,
        game_slug: str,
        speaker_key: str,
        hair: str,
        name: str = "",
    ) -> CharacterPalette:
        outline, glow = derive_outline_and_glow(hair)
        palette = CharacterPalette(
            name=name or speaker_key,
            key=speaker_key,
            hair=hair if hair.startswith("#") else f"#{hair}",
            outline=outline,
            glow=glow,
            source="override",
            updated_at=_now(),
        )
        return self.put(game_slug, palette)
