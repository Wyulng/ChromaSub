from chromasub.text.cleaner import (
    clean_text,
    normalize_speaker_key,
    parse_game_text,
    strip_trailing_fragments,
)


def test_dedupe_repeated_speaker_tags():
    parsed = parse_game_text("【 惠凪 】【 惠凪 】【 惠凪 】")
    assert parsed.speaker == "惠凪"
    assert parsed.speaker_key == "惠凪"
    cleaned = clean_text("【 惠凪 】【 惠凪 】")
    assert cleaned.count("惠凪") == 1


def test_variant_kanji_cache_key():
    assert normalize_speaker_key("恵凪") == normalize_speaker_key("惠凪")
    assert normalize_speaker_key("恵凪") == "惠凪"
    parsed = parse_game_text("【 恵凪 】\n「あ、いえ。」")
    assert parsed.speaker == "恵凪"
    assert parsed.speaker_key == "惠凪"


def test_strip_unquoted_trailing_fragments():
    raw = "【 雪鹰 】 「做饭吗…」「料理か…。」做饭吗…料理か…。"
    cleaned = clean_text(raw)
    assert "做饭吗…料理か" not in cleaned.replace("「做饭吗…」「料理か…。」", "")
    parsed = parse_game_text(raw)
    assert parsed.speaker == "雪鹰"
    assert parsed.cn == "做饭吗…"
    assert parsed.jp == "料理か…。"


def test_strip_interleaved_quoted_trailing_fragments():
    raw = "【 雪鹰 】 「做饭吗…」「料理か…。」「做饭吗…」料理か…。"
    parsed = parse_game_text(raw)
    assert parsed.speaker == "雪鹰"
    assert parsed.cn == "做饭吗…"
    assert parsed.jp == "料理か…。"
    assert parsed.cn.count("做饭吗") == 1


def test_live_style_bilingual_block():
    raw = (
        "【 恵凪 】\n"
        "「啊、不，完全不会。只是好像很好吃就看了，别说做糕点了，连随便做两个菜都不会」\n"
        "「あ、いえ。全然。美味しそうだなーって見る専門です。お菓子作りはおろか、簡単な料理もしないので」"
    )
    parsed = parse_game_text(raw)
    assert parsed.speaker == "恵凪"
    assert parsed.narration is False
    assert "完全不会" in parsed.cn
    assert "美味しそう" in parsed.jp
    assert "，" in parsed.cn  # original punctuation preserved


def test_narration_without_speaker():
    parsed = parse_game_text("放課後の教室に、夕方の光が差し込んでいた。")
    assert parsed.speaker is None
    assert parsed.narration is True
    assert "教室" in parsed.jp


def test_strip_trailing_fragments_keeps_clean_quotes():
    text = "「做饭吗…」「料理か…。」"
    assert strip_trailing_fragments(text) == text
