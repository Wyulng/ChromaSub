from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from typing import Optional

from chromasub.adapters.base import TextAdapter

_LINE_RE = re.compile(r"^\[(.*?)\]\s?(.*)$", re.S)
_PREFERRED_HOOKS = (
    "GetTextExtentPoint32W",
    "GetTextExtentPoint32A",
    "KiriKiri",
    "KiriKiriZ",
    "TextOutW",
    "TextOutA",
    "DrawTextW",
)


def encode_cli_command(command: str) -> bytes:
    """TextractorCLI expects UTF-16LE commands on stdin."""
    if not command.endswith("\n"):
        command += "\r\n"
    return command.encode("utf-16le")


def parse_textractor_line(line: str) -> Optional[dict]:
    text = (line or "").strip("\x00").rstrip("\r\n")
    if not text:
        return None
    match = _LINE_RE.match(text)
    if not match:
        return {"hook": "", "pid": 0, "text": text, "console": False}
    info = match.group(1)
    body = match.group(2)
    parts = info.split(":")
    hook = parts[5] if len(parts) >= 6 else ""
    pid = 0
    if len(parts) >= 2:
        try:
            pid = int(parts[1], 16)
        except ValueError:
            pid = 0
    console = hook.lower() == "console"
    return {"hook": hook, "pid": pid, "text": body, "console": console, "info": info}


def hook_score(hook: str) -> int:
    name = hook or ""
    for index, preferred in enumerate(_PREFERRED_HOOKS):
        if preferred.lower() in name.lower():
            return 100 - index
    if name.lower() in {"console", "clipboard"}:
        return 0
    return 10


class TextractorAdapter(TextAdapter):
    name = "textractor"

    def __init__(
        self,
        cli_path: str,
        pid: int = 0,
        on_origin=None,
        on_trans=None,
        on_status=None,
    ):
        super().__init__(on_origin, on_trans, on_status)
        self.cli_path = cli_path
        self.pid = int(pid or 0)
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._best_score = -1
        self._last_text = ""

    def start(self) -> None:
        if sys.platform != "win32":
            self.emit_status("TextractorCLI is Windows-only")
            return
        if not self.cli_path or not os.path.isfile(self.cli_path):
            self.emit_status("TextractorCLI.exe path is not set")
            return
        super().start()
        workdir = os.path.dirname(os.path.abspath(self.cli_path)) or None
        self._proc = subprocess.Popen(
            [self.cli_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=workdir,
            bufsize=0,
        )
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()
        if self.pid:
            self.attach(self.pid)
        self.emit_status("TextractorCLI started")

    def attach(self, pid: int) -> None:
        self.pid = int(pid)
        self._write(f"attach -P{self.pid}")
        self.emit_status(f"Textractor attach -P{self.pid}")

    def detach(self) -> None:
        if self.pid:
            self._write(f"detach -P{self.pid}")

    def stop(self) -> None:
        super().stop()
        try:
            self.detach()
        except Exception:
            pass
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
            except Exception:
                pass
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None

    def _write(self, command: str) -> None:
        if not self._proc or not self._proc.stdin:
            return
        self._proc.stdin.write(encode_cli_command(command))
        self._proc.stdin.flush()

    def _read_loop(self) -> None:
        assert self._proc and self._proc.stdout
        buf = b""
        while self._running and self._proc and self._proc.stdout:
            chunk = self._proc.stdout.read(4096)
            if not chunk:
                break
            buf += chunk
            # Keep a trailing odd byte for UTF-16LE alignment.
            even = len(buf) - (len(buf) % 2)
            text = buf[:even].decode("utf-16le", errors="replace")
            buf = buf[even:]
            while "\n" in text:
                line, text = text.split("\n", 1)
                self._handle_line(line)
            # Put unused decoded remainder back only if we consumed complete lines.
            leftover = text.encode("utf-16le")
            buf = leftover + buf
        self.emit_status("TextractorCLI exited")

    def _handle_line(self, line: str) -> None:
        parsed = parse_textractor_line(line)
        if not parsed or parsed.get("console"):
            return
        body = (parsed.get("text") or "").strip()
        if not body or body == self._last_text:
            return
        score = hook_score(parsed.get("hook") or "")
        if score < self._best_score and score < 50:
            return
        if score >= self._best_score:
            self._best_score = score
        self._last_text = body
        self.emit_origin(body)
