from chromasub.adapters.textractor import (
    TextractorAdapter,
    is_garbled_text,
    is_high_repetition,
)
from chromasub.text.cleaner import is_win32_menu_bar_text


MENU_BAR = "文件(&F)显示(&S)文本语言(&L)操作(&M)文字表示(&C)帮助(&H)(ver1.22)x"
DRAWTEXT_THREAD = "5:2F3C:333333:0:0:DrawTextExW:HB0@0"
DIALOGUE_THREAD = "2:2F3C:455E0E:0:0:GetTextExtentPoint32W:HBN4@0"


def _line(thread: str, text: str) -> str:
    return f"[{thread}] {text}"


def test_menu_bar_accelerator_text_is_filtered():
    assert is_win32_menu_bar_text(MENU_BAR)
    assert is_win32_menu_bar_text("文件(&F)显示(&S)")
    assert not is_win32_menu_bar_text("为什么呢？")
    assert not is_win32_menu_bar_text("按(&F)继续")
    assert is_garbled_text(MENU_BAR)

    adapter = TextractorAdapter(cli_path="", on_origin=lambda _text: None)
    assert adapter.handle_cli_line(_line(DRAWTEXT_THREAD, MENU_BAR)) is None
    kept = adapter.handle_cli_line(_line(DIALOGUE_THREAD, "【惠凪】「あ、いえ。全然。」"))
    assert kept is not None
    assert "あ、いえ" in kept


def test_short_repeated_character_bursts_are_rejected():
    assert is_high_repetition("什什什什什")
    assert is_high_repetition("啊啊啊啊")
    assert is_garbled_text("什什什什什")
    assert not is_high_repetition("为什么呢？")
    assert not is_high_repetition("好好")
    assert not is_high_repetition("「あ、いえ。」")
    assert not is_garbled_text("为什么呢？")

    adapter = TextractorAdapter(cli_path="", on_origin=lambda _text: None)
    assert adapter.handle_cli_line(_line(DRAWTEXT_THREAD, "什什什什什")) is None
    kept = adapter.handle_cli_line(_line(DIALOGUE_THREAD, "为什么呢？"))
    assert kept == "为什么呢？"
