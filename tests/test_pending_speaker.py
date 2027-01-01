from chromasub.models import SubtitleCue
from chromasub.text.pipeline import apply_incoming_cue, build_cue


def _palette_token(cue: SubtitleCue) -> tuple[str | None, str | None]:
    return cue.speaker, cue.speaker_key


def test_speaker_only_buffers_without_mutating_current_line_or_palette():
    current = build_cue("【雪鹰】「どうしてですか？」", "为什么呢？")
    incoming = build_cue("惠凪", "")
    update = apply_incoming_cue(current, incoming, origin="惠凪")

    assert update.changed is False
    assert update.cue is current or (
        update.cue.speaker == current.speaker
        and update.cue.jp == current.jp
        and update.cue.cn == current.cn
    )
    assert update.cue.speaker == "雪鹰"
    assert update.cue.speaker_key == current.speaker_key
    assert "どうして" in update.cue.jp
    assert update.pending_speaker == "惠凪"
    assert _palette_token(update.cue) == _palette_token(current)

    tagged = apply_incoming_cue(current, build_cue("【惠凪】", ""), origin="【惠凪】")
    assert tagged.changed is False
    assert tagged.cue.speaker == "雪鹰"
    assert tagged.pending_speaker == "惠凪"


def test_dialogue_speaker_overrides_pending_speaker():
    current = build_cue("【雪鹰】「どうしてですか？」", "为什么呢？")
    buffered = apply_incoming_cue(current, build_cue("惠凪", ""), origin="惠凪")
    nxt = build_cue("【雪鹰】「まだ終わってない。」", "还没结束。")
    update = apply_incoming_cue(
        buffered.cue,
        nxt,
        origin="【雪鹰】「まだ終わってない。」",
        pending_speaker=buffered.pending_speaker,
        pending_speaker_key=buffered.pending_speaker_key,
    )
    assert update.changed is True
    assert update.cue.speaker == "雪鹰"
    assert "还没结束" in update.cue.cn
    assert update.pending_speaker is None
    assert update.pending_speaker_key is None


def test_pending_speaker_applies_when_next_dialogue_has_no_speaker():
    current = build_cue("【雪鹰】「どうしてですか？」", "为什么呢？")
    buffered = apply_incoming_cue(current, build_cue("【惠凪】", ""), origin="【惠凪】")
    nxt = build_cue("「あ、いえ。全然。」", "啊、不，完全不会。")
    update = apply_incoming_cue(
        buffered.cue,
        nxt,
        origin="「あ、いえ。全然。」",
        pending_speaker=buffered.pending_speaker,
        pending_speaker_key=buffered.pending_speaker_key,
    )
    assert update.changed is True
    assert update.cue.speaker == "惠凪"
    assert update.cue.speaker_key == "惠凪"
    assert "あ、いえ" in update.cue.jp
    assert "完全不会" in update.cue.cn
    assert update.cue.narration is False
    assert update.pending_speaker is None
