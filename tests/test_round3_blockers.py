from chromasub.adapters.textractor import (
    TextractorAdapter,
    ThreadSelector,
    is_garbled_text,
    is_high_repetition,
    parse_textractor_line,
    scoring_text,
    text_quality_score,
)
from chromasub.text.cleaner import (
    is_non_dialogue_ui_text,
    is_progressive_prefix_stutter,
    is_timestamp_text,
    parse_game_text,
    prepare_hook_text,
)
from chromasub.text.pipeline import apply_incoming_cue, build_cue
from chromasub.ui.overlay import (
    AVATAR_LEFT_INSET_RATIO,
    GRADIENT_BAND_TOP_RATIO,
    GRADIENT_BOTTOM_OPACITY,
    GRADIENT_LEFT_FEATHER_PX,
    gradient_band_top,
    gradient_left_inset,
    gradient_mask_alpha,
    gradient_mask_box,
    subtitle_layout_box,
)
from chromasub.models import OverlayStyle, SubtitleCue


HUINAI_EXTENT = (
    "　【 惠凪 】【【 【 惠【 惠凪【 惠凪 【 惠凪 】　「我、我知道了…我会努力的…！」　"
    "「わ、わかりました…。頑張ってみます…っ」　「我、我知道了…我会努力的…！」"
    "我わ、、我わ知か道り了ま…し…た…"
)
UI_THREAD = "D:3F68:E5C530:E5EA05:F:KiriKiriZ:HW-8*14"
DIALOGUE_THREAD = "2:3F68:455E0E:0:0:GetTextExtentPoint32W:HBN4@0"
MENU_THREAD = "5:3F68:333333:0:0:DrawTextExW:HB0@0"
SPEAKER_THREAD = "3:3F68:111111:0:0:KiriKiriZ:HB0@0"
MENU_BAR = "文件(&F)显示(&S)文本语言(&L)操作(&M)文字表示(&C)帮助(&H)(ver1.22)x"


def _line(thread: str, text: str) -> str:
    return f"[{thread}] {text}"


def test_gettextentent_huinai_sample_extracts_and_is_not_rejected():
    cleaned = prepare_hook_text(HUINAI_EXTENT)
    parsed = parse_game_text(HUINAI_EXTENT)
    assert parsed.speaker == "惠凪"
    assert parsed.cn == "我、我知道了…我会努力的…！"
    assert parsed.jp == "わ、わかりました…。頑張ってみます…っ"
    assert "我わ、、我わ" not in cleaned
    assert "【【" not in cleaned

    probe = scoring_text(HUINAI_EXTENT)
    assert not is_high_repetition(probe)
    assert not is_garbled_text(HUINAI_EXTENT)
    assert text_quality_score(HUINAI_EXTENT) > 0

    adapter = TextractorAdapter(cli_path="", on_origin=lambda _text: None)
    kept = adapter.handle_cli_line(_line(DIALOGUE_THREAD, HUINAI_EXTENT))
    assert kept is not None
    kept_parsed = parse_game_text(kept)
    assert kept_parsed.speaker == "惠凪"
    assert kept_parsed.cn == "我、我知道了…我会努力的…！"
    assert kept_parsed.jp == "わ、わかりました…。頑張ってみます…っ"


def test_timestamp_and_ui_thread_does_not_lock_and_is_preempted():
    emitted: list[str] = []
    adapter = TextractorAdapter(cli_path="", on_origin=emitted.append)

    for text in ("2026/12/23 02:14", "快速读档", "读档界面", "4线程"):
        assert is_non_dialogue_ui_text(text) or is_timestamp_text(text)
        assert adapter.handle_cli_line(_line(UI_THREAD, text)) is None
        assert adapter.selector.locked_id is None
        assert adapter.selector.threads[UI_THREAD].dialogue_hits == 0

    kept = adapter.handle_cli_line(_line(DIALOGUE_THREAD, HUINAI_EXTENT))
    assert kept is not None
    assert adapter.selector.locked_id == DIALOGUE_THREAD
    assert adapter.selector.manual_lock is False
    parsed = parse_game_text(kept)
    assert parsed.speaker == "惠凪"
    assert "我会努力的" in parsed.cn

    # A later UI timestamp must not steal the overlay back.
    assert adapter.handle_cli_line(_line(UI_THREAD, "2026/12/23 02:14")) is None
    assert adapter.selector.locked_id == DIALOGUE_THREAD
    assert all("2026/12/23" not in item for item in emitted)


def test_manual_lock_is_respected_when_dialogue_thread_arrives():
    selector = ThreadSelector()
    selector.consider(parse_textractor_line(_line(UI_THREAD, "2026/12/23 02:14")))
    selector.lock(UI_THREAD)
    assert selector.manual_lock is True
    chosen = selector.consider(parse_textractor_line(_line(DIALOGUE_THREAD, HUINAI_EXTENT)))
    assert chosen is None
    assert selector.locked_id == UI_THREAD
    assert selector.manual_lock is True


def test_progressive_prefix_stutter_is_filtered():
    assert is_progressive_prefix_stutter("自自定自定义")
    assert is_progressive_prefix_stutter("快快进快进模快进模式")
    assert is_non_dialogue_ui_text("自自定自定义")
    assert is_non_dialogue_ui_text("快快进快进模快进模式")
    assert not is_progressive_prefix_stutter("为什么呢？")
    assert not is_progressive_prefix_stutter("我、我知道了…我会努力的…！")

    adapter = TextractorAdapter(cli_path="", on_origin=lambda _text: None)
    assert adapter.handle_cli_line(_line(UI_THREAD, "自自定自定义")) is None
    assert adapter.handle_cli_line(_line(UI_THREAD, "快快进快进模快进模式")) is None
    assert adapter.selector.locked_id is None


def test_bottom_only_gradient_mask_geometry_and_feather():
    width, height = 1440, 810
    start_x, y, mask_w, mask_h = gradient_mask_box(width, height, avoid_left_avatar=True)
    left, _, _ = subtitle_layout_box(width, height, avoid_left_avatar=True)
    band_top = int(round(height * GRADIENT_BAND_TOP_RATIO))

    assert abs(left / width - AVATAR_LEFT_INSET_RATIO) < 0.01
    assert y == band_top
    assert y >= int(height * 0.71)
    assert mask_h == height - y
    assert start_x == max(0, left - GRADIENT_LEFT_FEATHER_PX)
    assert 36 <= GRADIENT_LEFT_FEATHER_PX <= 48
    assert 0.90 <= GRADIENT_BOTTOM_OPACITY <= 0.94

    # Upper ~72% stays fully transparent.
    for sample_y in (0, int(height * 0.30), int(height * 0.60), band_top - 1):
        assert gradient_mask_alpha(int(width * 0.60), sample_y, width, height) == 0.0

    # Band top edge is transparent; bottom reaches ~0.90–0.94.
    assert gradient_mask_alpha(left + 8, band_top, width, height) == 0.0
    bottom_alpha = gradient_mask_alpha(left + 8, height - 1, width, height)
    assert 0.90 <= bottom_alpha <= 0.94

    # Soft horizontal feather around the 19% inset.
    mid_y = height - 1
    assert gradient_mask_alpha(start_x - 1 if start_x else 0, mid_y, width, height) == 0.0
    feather_mid = start_x + max(1, (left - start_x) // 2)
    mid_alpha = gradient_mask_alpha(feather_mid, mid_y, width, height)
    full_alpha = gradient_mask_alpha(left, mid_y, width, height)
    assert 0.0 < mid_alpha < full_alpha
    assert abs(full_alpha - GRADIENT_BOTTOM_OPACITY) < 1e-9


def test_default_mask_mode_is_transparent():
    assert OverlayStyle().mask_mode == "transparent"


def test_rendered_gradient_mask_is_bottom_only_with_left_feather():
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, QSize, Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QApplication

    from chromasub.ui.overlay import OverlayWindow

    app = QApplication.instance() or QApplication([])
    width, height = 1440, 810
    band_top = gradient_band_top(height)
    inset = gradient_left_inset(width, True)

    def _render(mode: str) -> QImage:
        overlay = OverlayWindow(OverlayStyle(mask_mode=mode))
        overlay.resize(width, height)
        overlay.set_cue(SubtitleCue(None, None, "", "", True))
        image = QImage(QSize(width, height), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        overlay.render(painter, QPoint(0, 0))
        painter.end()
        overlay.close()
        app.processEvents()
        return image

    def _alpha(image: QImage, x: int, y: int) -> int:
        return QColor.fromRgba(image.pixel(x, y)).alpha()

    transparent = _render("transparent")
    assert _alpha(transparent, 800, 200) == 0
    assert _alpha(transparent, 800, height - 1) == 0

    masked = _render("gradient")
    assert _alpha(masked, 800, 200) == 0
    assert _alpha(masked, 800, band_top - 1) == 0
    assert _alpha(masked, 800, band_top) == 0
    bottom = _alpha(masked, inset + 20, height - 1)
    assert 0.90 <= bottom / 255 <= 0.94
    assert _alpha(masked, 10, height - 1) == 0
    feather = _alpha(masked, inset - 20, height - 1)
    assert 0 < feather < bottom


def test_malformed_hook_line_does_not_break_later_dialogue():
    def _boom(_text: str) -> None:
        raise RuntimeError("listener exploded")

    adapter = TextractorAdapter(cli_path="", on_origin=_boom)
    assert adapter.handle_cli_line(None) is None  # type: ignore[arg-type]
    assert adapter.handle_cli_line("[not-a-complete") is None
    kept = adapter.handle_cli_line(_line(DIALOGUE_THREAD, HUINAI_EXTENT))
    assert kept is not None
    parsed = parse_game_text(kept)
    assert parsed.speaker == "惠凪"
    assert parsed.cn == "我、我知道了…我会努力的…！"


class _Session:
    def __init__(self) -> None:
        self.adapter = TextractorAdapter(cli_path="", on_origin=self._on_origin)
        self.cue = SubtitleCue(None, None, "", "", True)
        self.pending_speaker = None
        self.pending_speaker_key = None
        self.displayed: list[SubtitleCue] = []
        self.palette_keys: list[str | None] = []

    def _on_origin(self, text: str) -> None:
        incoming = build_cue(text, "")
        update = apply_incoming_cue(
            self.cue,
            incoming,
            origin=text,
            pending_speaker=self.pending_speaker,
            pending_speaker_key=self.pending_speaker_key,
        )
        self.pending_speaker = update.pending_speaker
        self.pending_speaker_key = update.pending_speaker_key
        if not update.changed:
            return
        self.cue = update.cue
        self.displayed.append(update.cue)
        self.palette_keys.append(update.cue.speaker_key)

    def feed(self, thread: str, text: str) -> None:
        self.adapter.handle_cli_line(_line(thread, text))


def test_ui_screen_switch_then_return_to_dialogue_keeps_subtitles_alive():
    session = _Session()

    startup_ui = [
        (UI_THREAD, "2026/12/23 02:14"),
        (UI_THREAD, "快速读档"),
        (UI_THREAD, "读档界面"),
        (UI_THREAD, "自定义"),
        (UI_THREAD, "快进模式"),
        (UI_THREAD, "4线程"),
        (UI_THREAD, "8线程"),
        (UI_THREAD, "自自定自定义"),
        (UI_THREAD, "快快进快进模快进模式"),
        (MENU_THREAD, MENU_BAR),
        (SPEAKER_THREAD, "【 惠凪 】【 惠凪 】"),
    ]
    for thread, text in startup_ui:
        session.feed(thread, text)

    assert session.displayed == []
    assert session.adapter.selector.locked_id is None
    assert session.cue.has_dialogue is False

    session.feed(DIALOGUE_THREAD, HUINAI_EXTENT)
    assert session.cue.speaker == "惠凪"
    assert session.cue.cn == "我、我知道了…我会努力的…！"
    assert session.cue.jp == "わ、わかりました…。頑張ってみます…っ"
    first_key = session.cue.speaker_key

    session.feed(SPEAKER_THREAD, "雪鹰")
    # Speaker-only must not restyle or clear the current line.
    assert session.cue.speaker == "惠凪"
    assert session.cue.speaker_key == first_key
    assert session.cue.cn == "我、我知道了…我会努力的…！"

    session.feed(DIALOGUE_THREAD, "【雪鹰】「做饭吗…」「料理か…。」")
    assert session.cue.speaker == "雪鹰"
    assert session.cue.cn == "做饭吗…"
    assert session.cue.jp == "料理か…。"
    snow_key = session.cue.speaker_key

    mid_ui = [
        (UI_THREAD, "2026/12/23 02:14"),
        (UI_THREAD, "读档界面"),
        (UI_THREAD, "快速读档"),
        (UI_THREAD, "自定义"),
        (UI_THREAD, "4线程"),
        (MENU_THREAD, MENU_BAR),
        (UI_THREAD, "快快进快进模快进模式"),
        (SPEAKER_THREAD, "惠凪"),
    ]
    for thread, text in mid_ui:
        session.feed(thread, text)

    # Overlay stays on the last real dialogue; UI junk never appears.
    assert session.cue.speaker == "雪鹰"
    assert session.cue.speaker_key == snow_key
    assert session.cue.cn == "做饭吗…"
    assert session.cue.jp == "料理か…。"
    displayed_text = " ".join(
        f"{cue.speaker or ''} {cue.jp} {cue.cn}" for cue in session.displayed
    )
    for junk in (
        "2026/12/23",
        "快速读档",
        "读档界面",
        "自定义",
        "4线程",
        "自自定自定义",
        "快快进快进模快进模式",
        "文件(&F)",
    ):
        assert junk not in displayed_text

    session.feed(
        DIALOGUE_THREAD,
        "【惠凪】「还没结束。」「まだ終わってない。」",
    )
    assert session.cue.speaker == "惠凪"
    assert "还没结束" in session.cue.cn
    assert "まだ終わってない" in session.cue.jp
    assert len(session.displayed) == 3
    assert session.adapter.selector.manual_lock is False
    assert session.adapter.selector.locked_id == DIALOGUE_THREAD
