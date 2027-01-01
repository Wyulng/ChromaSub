from __future__ import annotations

import re

_QUOTE_RE = re.compile(r"[「『“\"](.+?)[」』”\"]", re.S)
_KANA_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_HANGUL_RE = re.compile(r"[\uac00-\ud7af]")


def has_kana(text: str) -> bool:
    return bool(_KANA_RE.search(text or ""))


def has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text or ""))


def is_japanese(text: str) -> bool:
    return has_kana(text)


def is_chinese(text: str) -> bool:
    if not text or has_kana(text) or _HANGUL_RE.search(text):
        return False
    return has_cjk(text)


def _strip_quotes(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] in "「『“\"" and text[-1] in "」』”\"":
        return text[1:-1].strip()
    return text


def extract_quoted_segments(text: str) -> list[str]:
    return [seg.strip() for seg in _QUOTE_RE.findall(text or "") if seg.strip()]


def _classify_lines(lines: list[str]) -> tuple[str, str]:
    jp_parts: list[str] = []
    cn_parts: list[str] = []
    other: list[str] = []
    for line in lines:
        body = _strip_quotes(line)
        if not body:
            continue
        if is_japanese(body):
            jp_parts.append(body)
        elif is_chinese(body):
            cn_parts.append(body)
        else:
            other.append(body)
    jp = "\n".join(jp_parts).strip()
    cn = "\n".join(cn_parts).strip()
    if not jp and not cn and other:
        # Unknown language: keep as JP original by default.
        jp = "\n".join(other).strip()
    elif other and jp and not cn:
        cn = "\n".join(other).strip()
    elif other and cn and not jp:
        jp = "\n".join(other).strip()
    return jp, cn


def split_bilingual(text: str) -> tuple[str, str]:
    """Return (jp, cn) from mixed or quoted visual-novel text."""
    raw = (text or "").strip()
    if not raw:
        return "", ""

    quotes = extract_quoted_segments(raw)
    if len(quotes) >= 2:
        jp, cn = _classify_lines(quotes)
        if jp or cn:
            return jp, cn

    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if len(lines) >= 2:
        jp, cn = _classify_lines(lines)
        if jp and cn:
            return jp, cn
        if jp or cn:
            # One language across multiple lines.
            return jp, cn

    if quotes:
        return _classify_lines(quotes)

    body = _strip_quotes(raw)
    if is_japanese(body):
        return body, ""
    if is_chinese(body):
        return "", body
    return body, ""
