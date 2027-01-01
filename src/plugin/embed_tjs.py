#!/usr/bin/env python3
"""Embed tjs/chromasub_runtime.tjs into a C header."""
from __future__ import annotations

import pathlib
import sys


def escape(data: str) -> str:
    out = []
    for ch in data:
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n\"\n\"")
        elif ch == "\r":
            continue
        elif ch == "\t":
            out.append("\\t")
        elif o < 32:
            out.append(f"\\x{o:02x}")
        else:
            out.append(ch)
    return "".join(out)


def main() -> int:
    root = pathlib.Path(__file__).resolve().parents[2]
    src = root / "tjs" / "chromasub_runtime.tjs"
    dst = root / "src" / "plugin" / "embed_tjs.h"
    text = src.read_text(encoding="utf-8")
    body = escape(text)
    dst.write_text(
        "#pragma once\n"
        "// Generated from tjs/chromasub_runtime.tjs — do not edit.\n"
        "static const char kChromasubRuntimeTjs[] =\n"
        f"\"{body}\";\n",
        encoding="utf-8",
    )
    print(f"embedded {src} -> {dst} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
