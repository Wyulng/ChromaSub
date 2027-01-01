#!/usr/bin/env python3
"""Static syntax / structure checks for the embedded TJS2 runtime."""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TJS = ROOT / "tjs" / "chromasub_runtime.tjs"


def fail(msg: str) -> None:
    print("FAIL:", msg)
    raise SystemExit(1)


def strip_strings_and_comments(src: str) -> str:
    out = []
    i = 0
    n = len(src)
    while i < n:
        if src.startswith("//", i):
            while i < n and src[i] != "\n":
                i += 1
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                fail("unterminated block comment")
            i = j + 2
            continue
        if src[i] in ('"', "'"):
            q = src[i]
            i += 1
            while i < n:
                if src[i] == "\\":
                    i += 2
                    continue
                if src[i] == q:
                    i += 1
                    break
                i += 1
            else:
                fail("unterminated string")
            out.append('""')
            continue
        out.append(src[i])
        i += 1
    return "".join(out)


def check_balanced(src: str) -> None:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    for ch in src:
        if ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack[-1] != pairs[ch]:
                fail(f"unbalanced {ch}")
            stack.pop()
    if stack:
        fail(f"unclosed {stack[-1]}")


def main() -> int:
    if not TJS.exists():
        fail(f"missing {TJS}")
    text = TJS.read_text(encoding="utf-8")
    stripped = strip_strings_and_comments(text)
    check_balanced(stripped)

    required = [
        "kag.drawName",
        "messages[0]",
        "nameLayer",
        "getMainPixel",
        "ChromaSub.shutdown",
        "ChromaSub.reload",
        "ChromaSub.install",
        "processCh",
        "惠",
        "恵",
        "colorOverrides",
        "mainLangFontScale",
        "subLangFontScale",
        "outlineStrength",
        "glowStrength",
        "csIsBlank",
        "L[face]",
        "Dialog",
    ]
    for token in required:
        if token not in text:
            fail(f"runtime missing required token: {token}")

    if re.search(r"\blet\b", stripped) or re.search(r"\bconst\b", stripped):
        fail("TJS2 runtime must not use let/const")
    if "=>" in stripped:
        fail("TJS2 runtime must not use arrow functions")

    try_count = len(re.findall(r"\btry\b", stripped))
    catch_count = len(re.findall(r"\bcatch\b", stripped))
    if try_count < 12 or catch_count < 12:
        fail(f"expected widespread try/catch isolation, got try={try_count} catch={catch_count}")
    if try_count != catch_count:
        fail(f"try/catch mismatch try={try_count} catch={catch_count}")

    # Dialogue-only: never assign to DialogLayer members.
    if re.search(r"DialogLayer\s*\.", stripped):
        fail("runtime must not touch DialogLayer")

    # Empty speaker must switch to narration immediately.
    if "csIsBlank(name)" not in text or "narration: true" not in text:
        fail("blank speaker must enter narration styling")

    print(f"TJS runtime checks passed ({TJS}, {len(text)} bytes, try/catch={try_count})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
