from __future__ import annotations

import re
import unicodedata
from typing import Optional

from chromasub.models import ParsedText
from chromasub.text.splitter import has_kana, split_bilingual

# Common Japanese / Chinese name variants. Cache lookup uses the right-hand form.
_VARIANT_MAP = str.maketrans(
    {
        "恵": "惠",
        "櫻": "樱",
        "桜": "樱",
        "澤": "泽",
        "沢": "泽",
        "齋": "斋",
        "斎": "斋",
        "國": "国",
        "學": "学",
        "龍": "龙",
        "竜": "龙",
        "濱": "滨",
        "浜": "滨",
        "邊": "边",
        "辺": "边",
        "廣": "广",
        "広": "广",
        "藝": "艺",
        "芸": "艺",
        "實": "实",
        "実": "实",
        "寶": "宝",
        "宝": "宝",
        "萬": "万",
        "與": "与",
        "与": "与",
        "亞": "亚",
        "亜": "亚",
        "條": "条",
        "条": "条",
        "來": "来",
        "来": "来",
        "氣": "气",
        "気": "气",
        "絲": "丝",
        "糸": "丝",
        "繪": "绘",
        "絵": "绘",
        "驛": "驿",
        "駅": "驿",
        "體": "体",
        "体": "体",
        "髮": "发",
        "髪": "发",
        "鬥": "斗",
        "闘": "斗",
        "臺": "台",
        "台": "台",
        "裡": "里",
        "裏": "里",
        "峯": "峰",
        "峰": "峰",
        "嶋": "岛",
        "島": "岛",
        "岛": "岛",
        "瀨": "濑",
        "瀬": "濑",
        "穗": "穗",
        "穂": "穗",
        "眞": "真",
        "真": "真",
        "凜": "凛",
        "凛": "凛",
        "凪": "凪",
    }
)

_SPEAKER_BRACKET_RE = re.compile(r"[【\[]\s*([^【】\[\]]{1,24}?)\s*[】\]]")
_QUOTE_RE = re.compile(r"[「『“\"](.+?)[」』”\"]", re.S)
_NAME_LINE_RE = re.compile(r"^[\u4e00-\u9fff\u3040-\u30ffA-Za-z0-9·・\s]{1,12}$")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_SPACE_RE = re.compile(r"[ \t\u3000]+")
_MULTI_NL_RE = re.compile(r"\n{3,}")
_MENU_ACCEL_RE = re.compile(r"\(&[A-Za-z]\)")
_TIMESTAMP_RE = re.compile(
    r"^\d{4}[./-]\d{1,2}[./-]\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$"
)
_TIME_ONLY_RE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
_THREAD_COUNT_RE = re.compile(r"^\d+\s*线\s*程$")
_BROKEN_BRACKET_RE = re.compile(r"[【】\[\]]+")
_SENTENCE_MARK_RE = re.compile(r"[。．.！!？?…「」『』]")
_UI_LABELS = {
    "快速读档",
    "读档界面",
    "读档",
    "存档",
    "保存",
    "读取",
    "自定义",
    "快进模式",
    "快进",
    "自动",
    "自动模式",
    "跳过",
    "历史",
    "历史记录",
    "回顾",
    "设置",
    "设定",
    "系统",
    "标题",
    "标题画面",
    "返回",
    "确认",
    "取消",
    "确定",
    "画面",
    "语音",
    "音乐",
    "音量",
    "窗口",
    "全屏",
    "线程",
    "配置",
    "选项",
    "菜单",
    "结束",
    "退出",
    "关闭",
    "上一页",
    "下一页",
    "上一句",
    "下一句",
}


def normalize_speaker_key(name: str) -> str:
    text = unicodedata.normalize("NFKC", name or "")
    text = text.translate(_VARIANT_MAP)
    text = _SPACE_RE.sub("", text)
    text = text.strip("【】[]「」『』:： ")
    return text.casefold()


def _normalize_ws(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CTRL_RE.sub("", text)
    text = text.replace("\u3000", " ")
    lines = [_SPACE_RE.sub(" ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    return _MULTI_NL_RE.sub("\n\n", text).strip()


def _compact_for_match(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[「」『』“”\"'\s【】\[\]]+", "", text)
    return text


def extract_speaker_tags(text: str) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for match in _SPEAKER_BRACKET_RE.finditer(text):
        name = _SPACE_RE.sub("", match.group(1)).strip()
        if not name:
            continue
        key = normalize_speaker_key(name)
        if key in seen:
            continue
        seen.add(key)
        names.append(name)
    return names


def dedupe_repeated_speakers(text: str) -> str:
    """Collapse 【 惠凪 】【 惠凪 】 and consecutive identical name lines."""
    if not text:
        return ""

    # Replace runs of the same bracketed speaker with a single occurrence.
    pattern = re.compile(r"((?:[【\[]\s*[^【】\[\]]{1,24}?\s*[】\]]\s*){2,})")

    def _collapse_run(match: re.Match[str]) -> str:
        tags = _SPEAKER_BRACKET_RE.findall(match.group(1))
        keys = [normalize_speaker_key(t) for t in tags]
        if keys and all(k == keys[0] for k in keys):
            name = _SPACE_RE.sub("", tags[0]).strip()
            return f"【{name}】"
        # Mixed speakers: keep unique order.
        out: list[str] = []
        seen_keys: set[str] = set()
        for tag in tags:
            key = normalize_speaker_key(tag)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            out.append(f"【{_SPACE_RE.sub('', tag).strip()}】")
        return "".join(out)

    text = pattern.sub(_collapse_run, text)

    lines = text.split("\n")
    deduped: list[str] = []
    prev_key = None
    for line in lines:
        stripped = line.strip()
        tags = extract_speaker_tags(stripped)
        only_speaker = bool(tags) and not _SPEAKER_BRACKET_RE.sub("", stripped).strip()
        key = normalize_speaker_key(tags[0]) if only_speaker else None
        if key and key == prev_key:
            continue
        if stripped and stripped == (deduped[-1].strip() if deduped else None):
            continue
        deduped.append(line)
        prev_key = key if only_speaker else None
    return "\n".join(deduped).strip()


def _is_composed_of_fragments(tail: str, corpus: str, min_piece: int = 2) -> bool:
    if not tail or not corpus:
        return False
    if tail in corpus:
        return True
    i = 0
    n = len(tail)
    consumed = 0
    while i < n:
        matched = 0
        max_len = min(48, n - i)
        for length in range(max_len, min_piece - 1, -1):
            piece = tail[i : i + length]
            if piece in corpus:
                matched = length
                break
        if matched == 0:
            # Allow a single leftover punctuation character.
            if tail[i] in "。．.！!？?…・、,， ":
                i += 1
                continue
            return False
        i += matched
        consumed += matched
    return consumed >= max(min_piece, int(n * 0.6))


def strip_repeated_quote_tail(text: str) -> str:
    """Drop later quoted repeats such as 「做饭吗…」「料理か…。」「做饭吗…」."""
    matches = list(_QUOTE_RE.finditer(text))
    if len(matches) < 3:
        return text
    seen: list[str] = []
    cut_at = None
    for match in matches:
        key = _compact_for_match(match.group(1))
        if key and key in seen and len(seen) >= 2:
            cut_at = match.start()
            break
        if key:
            seen.append(key)
    if cut_at is None:
        return text
    return text[:cut_at].rstrip()


def _first_quote_index(text: str) -> int:
    indexes = [text.find(ch) for ch in "「『“\"" if ch in text]
    return min(indexes) if indexes else -1


def strip_speaker_measurement_noise(text: str) -> str:
    """Drop progressive speaker-width junk sitting before the first quote."""
    if not text:
        return ""
    quote_at = _first_quote_index(text)
    if quote_at < 0:
        tags = extract_speaker_tags(text)
        if tags and not _SPEAKER_BRACKET_RE.sub("", text).strip("【】[] \t"):
            return f"【{_SPACE_RE.sub('', tags[0]).strip()}】"
        return text.strip()

    prefix = text[:quote_at]
    dialogue = text[quote_at:].strip()
    tags = extract_speaker_tags(prefix)
    if tags:
        name = _SPACE_RE.sub("", tags[0]).strip()
        return f"【{name}】{dialogue}"
    cleaned_prefix = _BROKEN_BRACKET_RE.sub("", prefix)
    cleaned_prefix = _SPACE_RE.sub(" ", cleaned_prefix).strip()
    if cleaned_prefix and _looks_like_name_line(cleaned_prefix):
        return f"{cleaned_prefix}{dialogue}"
    return dialogue


def extract_quoted_dialogue_core(text: str) -> str:
    """Keep the first unique quoted CN/JP pair and drop later measurement repeats."""
    matches = list(_QUOTE_RE.finditer(text or ""))
    if not matches:
        return text
    kept: list[str] = []
    seen: set[str] = set()
    for match in matches:
        body = match.group(1).strip()
        key = _compact_for_match(body)
        if not key or key in seen:
            if len(kept) >= 2:
                break
            continue
        seen.add(key)
        kept.append(body)
        if len(kept) >= 2:
            # Later unique quotes after a bilingual pair are treated as noise
            # only when they repeat; unique extras stay until a repeat appears.
            continue
    if not kept:
        return text
    speaker, _ = extract_speaker(strip_speaker_measurement_noise(text))
    quoted = "".join(f"「{part}」" for part in kept[:2] if part)
    if speaker:
        return f"【{speaker}】{quoted}"
    return quoted


def extract_hook_dialogue(text: str) -> str:
    """Extract displayable dialogue from noisy Kirikiri / GetTextExtent lines."""
    raw = _normalize_ws(text or "")
    if not raw:
        return ""
    raw = dedupe_repeated_speakers(raw)
    raw = strip_repeated_quote_tail(raw)
    raw = strip_trailing_fragments(raw)
    if _QUOTE_RE.search(raw):
        raw = strip_speaker_measurement_noise(raw)
        raw = extract_quoted_dialogue_core(raw)
    return _normalize_ws(raw)


def strip_trailing_fragments(text: str) -> str:
    """Drop GetTextExtentPoint32W duplicated / interleaved trailing fragments."""
    if not text:
        return ""
    text = text.strip()
    text = strip_repeated_quote_tail(text)

    # Whole-string duplication: ABCABC
    compact = _compact_for_match(text)
    if len(compact) >= 8 and len(compact) % 2 == 0:
        half = len(compact) // 2
        if compact[:half] == compact[half:]:
            # Keep the first visual half by finding a split near the midpoint.
            mid = len(text) // 2
            left, right = text[:mid].strip(), text[mid:].strip()
            if _compact_for_match(left) == _compact_for_match(right):
                text = left

    last_close = max(text.rfind(ch) for ch in "」』”\"")
    if last_close < 0:
        return text.strip()

    head = text[: last_close + 1].rstrip()
    tail = text[last_close + 1 :].strip()
    if not tail:
        return head

    corpus = _compact_for_match(head)
    tail_compact = _compact_for_match(tail)
    if tail_compact and _is_composed_of_fragments(tail_compact, corpus):
        return head
    return text.strip()


def _looks_like_name_line(line: str) -> bool:
    stripped = line.strip().strip("【】[]「」『』")
    if not stripped or len(stripped) > 12:
        return False
    if has_kana(stripped) and len(stripped) > 8:
        return False
    if any(ch in stripped for ch in "。．.！!？?…「」『』"):
        return False
    return bool(_NAME_LINE_RE.match(stripped))


def extract_speaker(text: str) -> tuple[Optional[str], str]:
    tags = extract_speaker_tags(text)
    remainder = _SPEAKER_BRACKET_RE.sub("", text)
    remainder = re.sub(r"[ \t]+\n", "\n", remainder).strip()
    if tags:
        return tags[0], remainder

    lines = [ln.strip() for ln in remainder.split("\n") if ln.strip()]
    if len(lines) >= 2 and _looks_like_name_line(lines[0]):
        rest = "\n".join(lines[1:]).strip()
        if rest:
            return lines[0].strip("【】[]「」『』 "), rest
    return None, remainder


def clean_text(text: str) -> str:
    text = extract_hook_dialogue(text or "")
    text = _normalize_ws(text)
    return text


def prepare_hook_text(text: str) -> str:
    """Clean/extract dialogue before repetition checks and quality scoring."""
    return clean_text(text or "")


def is_timestamp_text(text: str) -> bool:
    compact = _SPACE_RE.sub(" ", (text or "").strip())
    compact = compact.replace("\u3000", " ").strip()
    if not compact:
        return False
    return bool(_TIMESTAMP_RE.match(compact) or _TIME_ONLY_RE.match(compact))


def is_progressive_prefix_stutter(text: str) -> bool:
    """True for Kirikiri typewriter junk such as 自自定自定义 / 快快进快进模快进模式."""
    compact = re.sub(r"\s+", "", text or "")
    compact = compact.strip("【】[]「」『』")
    if len(compact) < 4 or _SENTENCE_MARK_RE.search(compact):
        return False
    if has_kana(compact):
        return False
    n = len(compact)
    for final_len in range(2, min(12, n)):
        target = compact[-final_len:]
        if len(set(target)) < 2 and final_len > 2:
            continue
        built: list[str] = []
        cursor = 0
        last_len = 0
        grew = False
        while cursor < n:
            matched = 0
            max_len = min(final_len, n - cursor)
            for plen in range(max_len, 0, -1):
                if compact[cursor : cursor + plen] == target[:plen]:
                    matched = plen
                    break
            if matched == 0:
                break
            if last_len and matched > last_len:
                grew = True
            built.append(compact[cursor : cursor + matched])
            last_len = matched
            cursor += matched
        if cursor == n and len(built) >= 2 and grew and compact.endswith(target):
            if any(len(piece) < final_len for piece in built):
                return True
    return False


def is_ui_label_text(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    compact = compact.strip("【】[]「」『』:：")
    if not compact:
        return False
    if compact in _UI_LABELS:
        return True
    if _THREAD_COUNT_RE.match(compact):
        return True
    if is_progressive_prefix_stutter(compact):
        recovered = compact
        for label in _UI_LABELS:
            if recovered.endswith(label) or label in recovered:
                return True
        # Progressive measurement of a short menu caption, even if unlabeled.
        if 4 <= len(compact) <= 24:
            return True
    return False


def is_non_dialogue_ui_text(text: str) -> bool:
    """Timestamps, menu chrome, UI buttons, and progressive-prefix stutter."""
    raw = (text or "").strip()
    if not raw:
        return False
    if is_win32_menu_bar_text(raw):
        return True
    cleaned = _normalize_ws(raw)
    if is_timestamp_text(cleaned) or is_timestamp_text(raw):
        return True
    if is_ui_label_text(cleaned) or is_ui_label_text(raw):
        return True
    if is_progressive_prefix_stutter(cleaned) or is_progressive_prefix_stutter(raw):
        return True
    return False


def looks_like_speaker_name(line: str) -> bool:
    return _looks_like_name_line(line)


def is_win32_menu_bar_text(text: str) -> bool:
    """True for Win32 menu-bar captions such as 文件(&F)显示(&S)..."""
    return len(_MENU_ACCEL_RE.findall(text or "")) >= 2


def is_speaker_only_text(text: str) -> bool:
    """True when a hook line is only a character name and carries no dialogue."""
    if is_non_dialogue_ui_text(text or ""):
        return False
    cleaned = clean_text(text or "")
    if not cleaned:
        return False
    if is_non_dialogue_ui_text(cleaned):
        return False
    parsed_speaker, remainder = extract_speaker(cleaned)
    jp, cn = split_bilingual(remainder)
    if parsed_speaker and not (jp or "").strip() and not (cn or "").strip():
        return True
    if parsed_speaker:
        return False
    compact = cleaned.strip("【】[]「」『』 \t")
    if looks_like_speaker_name(compact) and not has_kana(compact):
        # Bare Kirikiri speaker-thread output such as "惠凪".
        if not any(ch in compact for ch in "。．.！!？?…「」『』"):
            return True
    return False


def parse_game_text(text: str) -> ParsedText:
    raw = text or ""
    cleaned = clean_text(raw)
    speaker, dialogue = extract_speaker(cleaned)
    jp, cn = split_bilingual(dialogue)
    if not jp and not cn:
        jp, cn = split_bilingual(cleaned)
        if speaker:
            # split_bilingual may have kept the speaker line; drop it.
            if jp and normalize_speaker_key(jp) == normalize_speaker_key(speaker):
                jp = ""
            if cn and normalize_speaker_key(cn) == normalize_speaker_key(speaker):
                cn = ""
    narration = speaker is None
    return ParsedText(
        speaker=speaker,
        speaker_key=normalize_speaker_key(speaker) if speaker else None,
        dialogue=dialogue,
        jp=jp,
        cn=cn,
        narration=narration,
        raw=raw,
    )
