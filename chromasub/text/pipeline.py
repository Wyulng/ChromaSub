from __future__ import annotations

from chromasub.models import SubtitleCue
from chromasub.text.cleaner import parse_game_text
from chromasub.text.splitter import is_chinese, is_japanese, split_bilingual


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
