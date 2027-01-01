from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from chromasub.models import SubtitleCue
from chromasub.text.cleaner import (
    is_non_dialogue_ui_text,
    is_speaker_only_text,
    normalize_speaker_key,
    parse_game_text,
)
from chromasub.text.splitter import is_chinese, is_japanese, split_bilingual


@dataclass
class DisplayUpdate:
    """Result of applying one hooked line to the overlay display state."""

    cue: SubtitleCue
    pending_speaker: Optional[str] = None
    pending_speaker_key: Optional[str] = None
    changed: bool = True


def build_cue(origin: str = "", trans: str = "") -> SubtitleCue:
    origin = origin or ""
    trans = trans or ""
    parsed_origin = parse_game_text(origin) if origin.strip() else None
    parsed_trans = parse_game_text(trans) if trans.strip() else None

    speaker = None
    speaker_key = None
    jp = ""
    cn = ""

    if parsed_origin:
        speaker = parsed_origin.speaker
        speaker_key = parsed_origin.speaker_key
        jp = parsed_origin.jp
        cn = parsed_origin.cn

    if parsed_trans:
        if not speaker and parsed_trans.speaker:
            speaker = parsed_trans.speaker
            speaker_key = parsed_trans.speaker_key
        trans_jp, trans_cn = parsed_trans.jp, parsed_trans.cn
        if not trans_jp and not trans_cn:
            trans_jp, trans_cn = split_bilingual(parsed_trans.dialogue or trans)
        # LunaTranslator /api/ws/text/trans is the Chinese translation.
        if trans_cn:
            cn = trans_cn
        elif parsed_trans.dialogue and is_chinese(parsed_trans.dialogue):
            cn = parsed_trans.dialogue
        elif trans_jp and not jp:
            jp = trans_jp
        elif parsed_trans.dialogue and not cn:
            if is_japanese(parsed_trans.dialogue) and not jp:
                jp = parsed_trans.dialogue
            else:
                cn = parsed_trans.dialogue

        if parsed_origin and not jp:
            if parsed_origin.dialogue and is_japanese(parsed_origin.dialogue):
                jp = parsed_origin.dialogue
            elif parsed_origin.jp:
                jp = parsed_origin.jp

    if not jp and not cn and parsed_origin:
        jp, cn = split_bilingual(parsed_origin.dialogue or origin)

    narration = speaker is None
    return SubtitleCue(
        speaker=speaker,
        speaker_key=speaker_key,
        jp=jp.strip(),
        cn=cn.strip(),
        narration=narration,
        raw_origin=origin,
        raw_trans=trans,
    )


def _speaker_only_name(incoming: SubtitleCue, origin: str = "") -> tuple[Optional[str], Optional[str]]:
    if incoming.speaker:
        return incoming.speaker, incoming.speaker_key or normalize_speaker_key(incoming.speaker)
    if origin:
        parsed = parse_game_text(origin)
        if parsed.speaker:
            return parsed.speaker, parsed.speaker_key
        compact = origin.strip("【】[]「」『』 \t")
        if compact:
            return compact, normalize_speaker_key(compact)
    return None, None


def is_speaker_only_update(incoming: SubtitleCue, origin: str = "") -> bool:
    if origin and is_speaker_only_text(origin):
        return True
    return bool(incoming.speaker) and not incoming.has_dialogue


def apply_incoming_cue(
    current: SubtitleCue,
    incoming: SubtitleCue,
    origin: str = "",
    pending_speaker: Optional[str] = None,
    pending_speaker_key: Optional[str] = None,
) -> DisplayUpdate:
    """Buffer speaker-only lines; never restyle the currently displayed cue.

    Speaker-only KiriKiriZ lines often arrive 1–2 seconds before the next
    dialogue. They are stored in ``pending_speaker`` and applied only when the
    following dialogue line has no speaker of its own. A dialogue line that
    already carries ``【名字】`` always wins. ``pending_speaker`` is consumed
    as soon as that next dialogue line arrives.
    """
    if origin and is_non_dialogue_ui_text(origin):
        return DisplayUpdate(
            cue=current,
            pending_speaker=pending_speaker,
            pending_speaker_key=pending_speaker_key,
            changed=False,
        )

    if is_speaker_only_update(incoming, origin):
        name, key = _speaker_only_name(incoming, origin)
        return DisplayUpdate(
            cue=current,
            pending_speaker=name or pending_speaker,
            pending_speaker_key=key or pending_speaker_key,
            changed=False,
        )

    speaker = incoming.speaker
    speaker_key = incoming.speaker_key
    if incoming.has_dialogue and not speaker:
        if pending_speaker:
            speaker = pending_speaker
            speaker_key = pending_speaker_key or normalize_speaker_key(pending_speaker)
        elif current.speaker and current.has_dialogue:
            # Same-speaker continuation when neither the line nor the buffer
            # names a character.
            speaker = current.speaker
            speaker_key = current.speaker_key

    cue = SubtitleCue(
        speaker=speaker,
        speaker_key=speaker_key,
        jp=incoming.jp,
        cn=incoming.cn,
        narration=speaker is None,
        raw_origin=incoming.raw_origin,
        raw_trans=incoming.raw_trans,
    )
    return DisplayUpdate(
        cue=cue,
        pending_speaker=None,
        pending_speaker_key=None,
        changed=True,
    )


def merge_display_cue(
    current: SubtitleCue,
    incoming: SubtitleCue,
    origin: str = "",
    pending_speaker: Optional[str] = None,
    pending_speaker_key: Optional[str] = None,
) -> SubtitleCue:
    """Keep displayed dialogue when a speaker-only hook line arrives."""
    return apply_incoming_cue(
        current,
        incoming,
        origin=origin,
        pending_speaker=pending_speaker,
        pending_speaker_key=pending_speaker_key,
    ).cue
