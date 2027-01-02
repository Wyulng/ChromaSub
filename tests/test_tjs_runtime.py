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
        "textLayer",
        "piledCopy",
        "invalidate",
        "plugin.log",
        "drawName speaker=",
        "self.__chromasubOrigDrawText",
        "receipt.save",
        "ml.__chromasubOrigProcessCh incontextof ml",
        "__ChromaSubLogPath",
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

    # Dialogue body in 橘光柠水随想曲 is drawn on messages[0].textLayer.
    if "csWrapDrawText(ml.textLayer" not in text:
        fail("runtime must wrap ml.textLayer.drawText")
    if "csBadge(" in stripped or "csWrapDrawText(ml.nameLayer" not in text or "csUnwrapDrawText(ml.nameLayer" not in text:
        fail("style and restore the bracketed name without a badge")
    if "global.kag.__chromasubOrigDrawName incontextof global.kag" not in text:
        fail("forward the original speaker label to the game")
    if "csWrapDrawText(ml.lineLayer" not in text:
        fail("runtime must keep ml.lineLayer.drawText as a compatibility fallback")
    if "csWrapDrawText(ml," not in text and 'csWrapDrawText(ml, pageTag' not in text:
        fail("runtime must keep wrapping ml.drawText as a compatibility fallback")

    hook = text.split("function csHookMessageLayer", 1)[-1].split("function csEachMessage0", 1)[0]
    if hook.count("csWrapDrawText(ml.lineLayer") != 1:
        fail("csHookMessageLayer must wrap lineLayer once (duplicate lineLayer wrap is a bug)")
    if "csWrapDrawText(ml.textLayer" not in hook:
        fail("csHookMessageLayer must wrap textLayer")

    if "piledCopy" not in text or "csCaptureLayer" not in text:
        fail("1x1 EnvGraphicLayer sampling must capture via piledCopy")
    if "csReleaseTempLayer" not in text or "invalidate" not in text:
        fail("temporary capture layers must be invalidated after sampling")
    if "hair=" not in text or "outline=" not in text or "glow=" not in text:
        fail("runtime must log sampled hair / outline / glow HEX values")

    # Native plugin / loader must not use std::thread (destructor can std::terminate).
    root = pathlib.Path(__file__).resolve().parents[1]
    for rel in ("src/plugin/chromasub_krkr.cpp", "src/loader/chromasub_loader.cpp"):
        src = (root / rel).read_text(encoding="utf-8")
        if "std::thread" in src:
            fail(f"{rel} must not use std::thread")
        if "CreateThread" not in src and rel.endswith("chromasub_krkr.cpp"):
            fail("plugin must start with native CreateThread")
        if "catch (...)" not in src:
            fail(f"{rel} must swallow C++ exceptions at ABI boundaries")
        if "TVPExecuteScript" in src and "(__stdcall* fn_TVPExecuteScript)" not in src:
            fail("TVPExecuteScript must stay __stdcall like the zero-crash probe")
        if "TJSAllocVariantString" in src and "(__stdcall* fn_TJSAllocVariantString)" not in src:
            fail("TJSAllocVariantString must stay __stdcall like the zero-crash probe")

    plugin = (root / "src/plugin/chromasub_krkr.cpp").read_text(encoding="utf-8")
    if "g_inTjs" not in plugin:
        fail("plugin must guard re-entrant TVPExecuteScript")
    if "already owned" not in plugin and "Subclass skipped" not in plugin:
        fail("plugin must refuse duplicate WndProc subclassing")
    if "WM_SYSKEYDOWN" not in plugin or "WM_SYSKEYUP" not in plugin or "VK_MENU" not in plugin:
        fail("plugin shortcut must handle Alt+F8 as a system key")
    if "VK_F9" not in plugin or "alt_only_chord" not in plugin or "GetKeyState(VK_MENU)" not in plugin:
        fail("plugin shortcut must require Alt+F8")
    if "GetKeyState(VK_CONTROL) & 0x8000) &&" in plugin:
        fail("plugin shortcut must not stay on Ctrl+F8")
    if "global.ChromaSub.toggle()" not in plugin:
        fail("plugin must toggle styled subtitles from the window shortcut")

    if "orig incontextof self" in stripped or "return orig(x, y, text" not in stripped:
        fail("preserve the game's own font renderer")
    if "TextWriteStream" in stripped or "lines.save(" not in stripped:
        fail("use the game-supported Array.save logger")
    if plugin.count("InterlockedExchange(&g_ready, 1)") != 2 or plugin.count("if (!run_runtime())") != 2:
        fail("both init and reload must require runtime confirmation")
    loader = (root / "src/loader/chromasub_loader.cpp").read_text(encoding="utf-8")
    if "send_msg(hwnd, WM_CHROMASUB_INIT)" in loader:
        fail("only the plugin should initialize its runtime")

    print(f"TJS runtime checks passed ({TJS}, {len(text)} bytes, try/catch={try_count})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
