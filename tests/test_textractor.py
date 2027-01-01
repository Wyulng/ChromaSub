from chromasub.adapters.textractor import (
    TextractorAdapter,
    ThreadSelector,
    encode_cli_command,
    hook_score,
    is_garbled_text,
    is_high_repetition,
    is_system_or_usage_line,
    parse_textractor_line,
    text_quality_score,
    thread_quality_score,
)
from chromasub.text.cleaner import is_win32_menu_bar_text
from chromasub.text.pipeline import apply_incoming_cue, build_cue, merge_display_cue


def _line(thread: str, text: str) -> str:
    return f"[{thread}] {text}"


DIALOGUE_THREAD = "2:2F3C:455E0E:0:0:GetTextExtentPoint32W:HBN4@0"
SPEAKER_THREAD = "3:2F3C:111111:0:0:KiriKiriZ:HB0@0"
NOISE_THREAD = "4:2F3C:222222:0:0:TextOutW:HB0@0"


def test_utf16le_command_encoding():
    raw = encode_cli_command("attach -P1234")
    assert raw.decode("utf-16le").startswith("attach -P1234")
    assert raw.endswith("\r\n".encode("utf-16le"))
    # UTF-16LE 'a' is 61 00
    assert raw[:2] == b"a\x00"


def test_parse_textractor_line():
    line = "[2:2F3C:455E0E:0:0:GetTextExtentPoint32W:HBN4@0] 【 惠凪 】 「做饭吗…」"
    parsed = parse_textractor_line(line)
    assert parsed is not None
    assert parsed["hook"] == "GetTextExtentPoint32W"
    assert parsed["thread_id"] == DIALOGUE_THREAD
    assert "惠凪" in parsed["text"]
    assert parsed["console"] is False


def test_console_lines_are_marked():
    line = "[0:0:FFFFFFFFFFFFFFFF:FFFFFFFFFFFFFFFF:FFFFFFFFFFFFFFFF:Console:HB0@0] Textractor: inserting hook"
    parsed = parse_textractor_line(line)
    assert parsed["console"] is True


def test_preferred_hook_score():
    assert hook_score("GetTextExtentPoint32W") > hook_score("TextOutW")
    assert hook_score("Console") == 0


def test_usage_and_system_lines_are_filtered():
    assert is_system_or_usage_line("")
    assert is_system_or_usage_line("Usage: TextractorCLI.exe")
    assert is_system_or_usage_line("Usage:")
    assert is_system_or_usage_line("attach -P1234")
    assert is_system_or_usage_line(
        "[0:0:FFFFFFFFFFFFFFFF:FFFFFFFFFFFFFFFF:FFFFFFFFFFFFFFFF:Console:HB0@0] Textractor: attaching"
    )
    adapter = TextractorAdapter(cli_path="", on_origin=lambda _text: None)
    assert adapter.handle_cli_line("Usage: select a process") is None
    assert adapter.handle_cli_line("Textractor: injecting") is None
    assert adapter.handle_cli_line("") is None


def test_repetition_and_garbled_text_are_rejected():
    repeated = "ああああああああああ"
    garbled = "\ufffd\ufffd夜\ufffd"
    assert is_high_repetition(repeated)
    assert is_garbled_text(repeated)
    assert is_garbled_text(garbled)
    assert text_quality_score(repeated) < 0
    clean = "「あ、いえ。全然。」"
    assert text_quality_score(clean) > text_quality_score(repeated)
    assert thread_quality_score("GetTextExtentPoint32W", clean) > thread_quality_score(
        "TextOutW", repeated
    )


def test_primary_thread_locks_and_ignores_later_noise():
    emitted: list[str] = []
    adapter = TextractorAdapter(cli_path="", on_origin=emitted.append)
    first = adapter.handle_cli_line(_line(DIALOGUE_THREAD, "【惠凪】「あ、いえ。全然。」"))
    assert first is not None
    assert adapter.selector.locked_id == DIALOGUE_THREAD

    noise = adapter.handle_cli_line(_line(NOISE_THREAD, "ああああああああああ"))
    assert noise is None
    overwrite = adapter.handle_cli_line(_line(NOISE_THREAD, "別の壊れた行ですこれは使わない"))
    assert overwrite is None
    assert emitted == ["【惠凪】「あ、いえ。全然。」"]

    nxt = adapter.handle_cli_line(_line(DIALOGUE_THREAD, "【惠凪】「料理か…。」"))
    assert nxt == "【惠凪】「料理か…。」"


def test_manual_lock_and_unlock():
    selector = ThreadSelector()
    selector.consider(parse_textractor_line(_line(DIALOGUE_THREAD, "「あ、いえ。全然。」")))
    selector.consider(parse_textractor_line(_line(SPEAKER_THREAD, "惠凪")))
    selector.lock(SPEAKER_THREAD)
    assert selector.manual_lock is True
    assert selector.locked_id == SPEAKER_THREAD
    selector.unlock()
    assert selector.locked_id is None
    assert selector.manual_lock is False


def test_speaker_only_does_not_overwrite_dialogue():
    current = build_cue("【雪鹰】「料理か…。」", "")
    incoming = build_cue("惠凪", "")
    update = apply_incoming_cue(current, incoming, origin="惠凪")
    assert update.changed is False
    assert update.cue.speaker == "雪鹰"
    assert update.cue.jp == current.jp
    assert update.pending_speaker == "惠凪"

    merged = merge_display_cue(current, incoming, origin="惠凪")
    assert merged.speaker == "雪鹰"
    assert "料理か" in merged.jp
    assert merged.has_dialogue

    tagged = merge_display_cue(current, build_cue("【惠凪】", ""), origin="【惠凪】")
    assert tagged.jp == current.jp
    assert tagged.speaker == "雪鹰"

    adapter = TextractorAdapter(cli_path="", on_origin=lambda _text: None)
    adapter.handle_cli_line(_line(DIALOGUE_THREAD, "【惠凪】「あ、いえ。全然。」"))
    speaker = adapter.handle_cli_line(_line(SPEAKER_THREAD, "惠凪"))
    assert speaker == "惠凪"


def test_selector_quality_prefers_clean_dialogue_thread():
    selector = ThreadSelector()
    selector.consider(parse_textractor_line(_line(NOISE_THREAD, "你你你你你你你你")))
    chosen = selector.consider(
        parse_textractor_line(_line(DIALOGUE_THREAD, "「放課後の教室に光が差し込んでいた。」"))
    )
    assert chosen is not None
    threads = selector.list_threads()
    assert threads[0]["hook"] == "GetTextExtentPoint32W"
    assert threads[0]["score"] > 0
