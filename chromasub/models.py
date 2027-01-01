from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ParsedText:
    speaker: Optional[str]
    speaker_key: Optional[str]
    dialogue: str
    jp: str
    cn: str
    narration: bool
    raw: str = ""


@dataclass
class SubtitleCue:
    speaker: Optional[str]
    speaker_key: Optional[str]
    jp: str
    cn: str
    narration: bool
    raw_origin: str = ""
    raw_trans: str = ""

    @property
    def has_dialogue(self) -> bool:
        return bool((self.jp or "").strip() or (self.cn or "").strip())

    @property
    def has_text(self) -> bool:
        return bool(self.has_dialogue or (self.speaker or "").strip())


@dataclass
class CharacterPalette:
    name: str
    key: str
    hair: str
    outline: str
    glow: str
    source: str = "sampled"
    updated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "key": self.key,
            "hair": self.hair,
            "outline": self.outline,
            "glow": self.glow,
            "source": self.source,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict, fallback_key: str = "") -> "CharacterPalette":
        key = str(data.get("key") or fallback_key)
        return cls(
            name=str(data.get("name") or key),
            key=key,
            hair=str(data.get("hair") or "#C8D0DC"),
            outline=str(data.get("outline") or "#1E2A44"),
            glow=str(data.get("glow") or "#8FA4C8"),
            source=str(data.get("source") or "sampled"),
            updated_at=str(data.get("updated_at") or ""),
        )


@dataclass
class SampleResult:
    hair: tuple[int, int, int]
    region: str
    fallback: bool
    reason: str = ""
    hair_pixels: int = 0
    skin_ratio: float = 0.0


@dataclass
class OverlayStyle:
    speaker_px: int = 18
    jp_px: int = 14
    cn_px: int = 20
    y_offset: int = 0
    jp_first: bool = True
    mask_mode: str = "transparent"  # transparent | gradient
    narration_serif: bool = True
    avoid_left_avatar: bool = True


@dataclass
class AppConfig:
    input_source: str = "luna"  # luna | textractor | clipboard
    luna_host: str = "127.0.0.1"
    luna_port: int = 2333
    textractor_cli: str = ""
    target_hwnd: int = 0
    target_title: str = ""
    game_slug: str = "default"
    demo_mode: bool = False
    style: OverlayStyle = field(default_factory=OverlayStyle)
