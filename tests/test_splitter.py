from chromasub.text.pipeline import build_cue
from chromasub.text.splitter import is_chinese, is_japanese, split_bilingual


def test_split_quoted_cn_then_jp():
    jp, cn = split_bilingual("「做饭吗…」「料理か…。」")
    assert cn == "做饭吗…"
    assert jp == "料理か…。"


def test_split_quoted_jp_then_cn():
    jp, cn = split_bilingual("「あ、いえ。全然。」「啊、不，完全不会。」")
    assert jp.startswith("あ、いえ")
    assert cn.startswith("啊、不")


def test_split_newline_bilingual():
    text = "あ、いえ。全然。美味しそうだなーって見る専門です。\n啊、不，完全不会。只是好像很好吃就看了。"
    jp, cn = split_bilingual(text)
    assert is_japanese(jp)
    assert is_chinese(cn)


def test_japanese_only():
    jp, cn = split_bilingual("夜が更けていく。")
    assert jp == "夜が更けていく。"
    assert cn == ""


def test_chinese_only():
    jp, cn = split_bilingual("夜深了。")
    assert cn == "夜深了。"
    assert jp == ""


def test_pipeline_pairs_luna_origin_and_trans():
    cue = build_cue("【恵凪】「あ、いえ。全然。」", "「啊、不，完全不会。」")
    assert cue.speaker == "恵凪"
    assert cue.speaker_key == "惠凪"
    assert "あ、いえ" in cue.jp
    assert "完全不会" in cue.cn
    assert cue.narration is False


def test_pipeline_narration_from_origin_only():
    cue = build_cue("静かな夜だった。", "")
    assert cue.narration is True
    assert cue.jp
