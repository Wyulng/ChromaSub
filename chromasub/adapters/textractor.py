from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from typing import Optional

from chromasub.adapters.base import TextAdapter
from chromasub.text.cleaner import is_speaker_only_text, is_win32_menu_bar_text
from chromasub.text.splitter import has_cjk, has_kana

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
_SYSTEM_LINE_RE = re.compile(
    r"^(usage\b|textractor\b|attach\b|detach\b|inject(?:ing|ed)?\b|"
    r"hooks?\b|pid\b|waiting\b|enter\b|exit\b|help\b|error\b)",
    re.I,
)
_REPLACEMENT_RE = re.compile(r"[\ufffd\u0000-\u0008\u000b\u000c\u000e-\u001f]")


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
        return {
            "hook": "",
            "pid": 0,
            "text": text,
            "console": False,
            "info": "",
            "thread_id": "",
            "handle": "",
        }
    info = match.group(1)
    body = match.group(2)
    parts = info.split(":")
    hook = parts[5] if len(parts) >= 6 else (parts[-1] if parts else "")
    pid = 0
    if len(parts) >= 2:
        try:
            pid = int(parts[1], 16)
        except ValueError:
            try:
                pid = int(parts[1], 10)
            except ValueError:
                pid = 0
    handle = parts[0] if parts else ""
    console = hook.lower() == "console"
    thread_id = info.strip()
    return {
        "hook": hook,
        "pid": pid,
        "text": body,
        "console": console,
        "info": info,
        "thread_id": thread_id,
        "handle": handle,
        "addr": parts[2] if len(parts) >= 3 else "",
        "ctx": parts[3] if len(parts) >= 4 else "",
        "ctx2": parts[4] if len(parts) >= 5 else "",
    }


def hook_score(hook: str) -> int:
    name = hook or ""
    for index, preferred in enumerate(_PREFERRED_HOOKS):
        if preferred.lower() in name.lower():
            return 100 - index
    if name.lower() in {"console", "clipboard"}:
        return 0
    return 10


def is_system_or_usage_line(line: str, parsed: Optional[dict] = None) -> bool:
    """Drop TextractorCLI Usage/help, attach notices, console, and empty lines."""
    text = (line or "").strip("\x00").strip()
    if not text:
        return True
    parsed = parsed if parsed is not None else parse_textractor_line(text)
    if parsed is None:
        return True
    if parsed.get("console"):
        return True
    body = (parsed.get("text") or "").strip()
    if not body:
        return True
    # Hooked output always carries a [handle:pid:...] identifier.
    if not parsed.get("info"):
        low = text.lower()
        if _SYSTEM_LINE_RE.search(text) or low.startswith("usage"):
            return True
        return True
    low_body = body.lower()
    if low_body.startswith("usage") or _SYSTEM_LINE_RE.search(body):
        return True
    if low_body.startswith("textractor"):
        return True
    return False


def consecutive_repeat_ratio(text: str) -> float:
    chars = [ch for ch in (text or "") if not ch.isspace()]
    if len(chars) < 2:
        return 0.0
    repeats = sum(1 for i in range(1, len(chars)) if chars[i] == chars[i - 1])
    return repeats / (len(chars) - 1)


def is_high_repetition(text: str) -> bool:
    compact = re.sub(r"\s+", "", text or "")
    if len(compact) < 4:
        return False
    if len(set(compact)) == 1:
        return True
    if consecutive_repeat_ratio(compact) >= 0.45:
        return True
    unique_ratio = len(set(compact)) / len(compact)
    return unique_ratio <= 0.28 and len(compact) >= 8


def is_garbled_text(text: str) -> bool:
    raw = text or ""
    if not raw.strip():
        return True
    if _REPLACEMENT_RE.search(raw):
        return True
    if is_high_repetition(raw):
        return True
    if is_win32_menu_bar_text(raw):
        return True
    printable = [ch for ch in raw if not ch.isspace()]
    if not printable:
        return True
    weird = sum(1 for ch in printable if ord(ch) < 32)
    return (weird / len(printable)) >= 0.2


def text_quality_score(text: str) -> float:
    body = (text or "").strip()
    if not body or is_garbled_text(body):
        return -100.0
    score = 0.0
    if has_kana(body):
        score += 40.0
    if has_cjk(body):
        score += 18.0
    if any(mark in body for mark in "「」『』"):
        score += 16.0
    length = len(body)
    if 8 <= length <= 240:
        score += 20.0
    elif length > 240:
        score += 6.0
    elif length >= 2:
        score += 4.0
    if is_speaker_only_text(body):
        score -= 12.0
    score -= consecutive_repeat_ratio(body) * 40.0
    return score


def thread_quality_score(hook: str, text: str) -> float:
    return float(hook_score(hook)) + text_quality_score(text)


@dataclass
class ThreadState:
    thread_id: str
    hook: str
    last_text: str = ""
    score: float = 0.0
    hits: int = 0
    speaker_only_hits: int = 0
    dialogue_hits: int = 0


@dataclass
class ThreadSelector:
    """Score Textractor threads and lock onto a primary dialogue thread."""

    threads: dict[str, ThreadState] = field(default_factory=dict)
    locked_id: Optional[str] = None
    manual_lock: bool = False
    last_emitted: str = ""

    def list_threads(self) -> list[dict]:
        items = []
        for state in sorted(self.threads.values(), key=lambda item: item.score, reverse=True):
            items.append(
                {
                    "thread_id": state.thread_id,
                    "hook": state.hook,
                    "last_text": state.last_text,
                    "score": state.score,
                    "locked": state.thread_id == self.locked_id,
                    "hits": state.hits,
                }
            )
        return items

    def lock(self, thread_id: str) -> None:
        if thread_id:
            self.locked_id = thread_id
            self.manual_lock = True

    def unlock(self) -> None:
        self.locked_id = None
        self.manual_lock = False

    def consider(self, parsed: dict) -> Optional[str]:
        body = (parsed.get("text") or "").strip()
        thread_id = parsed.get("thread_id") or parsed.get("info") or ""
        hook = parsed.get("hook") or ""
        if not body or not thread_id:
            return None
        if is_garbled_text(body) or is_high_repetition(body) or is_win32_menu_bar_text(body):
            self._touch(thread_id, hook, body, score=-100.0)
            return None

        speaker_only = is_speaker_only_text(body)
        score = thread_quality_score(hook, body)
        state = self._touch(thread_id, hook, body, score=score)
        if speaker_only:
            state.speaker_only_hits += 1
            # Speaker threads update state only; they never replace dialogue.
            return body

        state.dialogue_hits += 1
        if self.locked_id and thread_id != self.locked_id:
            return None

        if not self.locked_id:
            best = self._best_dialogue_thread()
            if best and best.thread_id != thread_id and best.score > score + 8:
                return None
            if self._should_autolock(state, body, score):
                self.locked_id = thread_id
                self.manual_lock = False

        if body == self.last_emitted:
            return None
        self.last_emitted = body
        return body

    def _touch(self, thread_id: str, hook: str, text: str, score: float) -> ThreadState:
        state = self.threads.get(thread_id)
        if state is None:
            state = ThreadState(thread_id=thread_id, hook=hook)
            self.threads[thread_id] = state
        state.hook = hook or state.hook
        state.last_text = text
        state.hits += 1
        # Keep a slowly decaying peak so a once-good thread is not forgotten.
        state.score = max(score, state.score * 0.85)
        return state

    def _best_dialogue_thread(self) -> Optional[ThreadState]:
        candidates = [item for item in self.threads.values() if item.dialogue_hits > 0]
        if not candidates:
            return None
        return max(candidates, key=lambda item: (item.score, item.dialogue_hits))

    def _should_autolock(self, state: ThreadState, text: str, score: float) -> bool:
        if state.dialogue_hits < 1:
            return False
        if hook_score(state.hook) >= 90 and score >= 80:
            return True
        if has_kana(text) and score >= 70:
            return True
        return state.dialogue_hits >= 2 and score >= 60


class TextractorAdapter(TextAdapter):
    name = "textractor"

    def __init__(
        self,
        cli_path: str,
        pid: int = 0,
        on_origin=None,
        on_trans=None,
        on_status=None,
        on_threads_changed=None,
    ):
        super().__init__(on_origin, on_trans, on_status)
        self.cli_path = cli_path
        self.pid = int(pid or 0)
        self.on_threads_changed = on_threads_changed
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self.selector = ThreadSelector()

    def list_threads(self) -> list[dict]:
        return self.selector.list_threads()

    def lock_thread(self, thread_id: str) -> None:
        self.selector.lock(thread_id)
        self._notify_threads()

    def unlock_thread(self) -> None:
        self.selector.unlock()
        self._notify_threads()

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

    def handle_cli_line(self, line: str) -> Optional[str]:
        parsed = parse_textractor_line(line)
        if is_system_or_usage_line(line, parsed):
            return None
        if not parsed:
            return None
        chosen = self.selector.consider(parsed)
        self._notify_threads()
        if chosen:
            self.emit_origin(chosen)
        return chosen

    def _handle_line(self, line: str) -> None:
        self.handle_cli_line(line)

    def _notify_threads(self) -> None:
        if self.on_threads_changed:
            try:
                self.on_threads_changed()
            except Exception:
                pass
