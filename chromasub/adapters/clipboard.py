from __future__ import annotations

from chromasub.adapters.base import TextAdapter


class ClipboardAdapter(TextAdapter):
    """Watch the system clipboard for hooker output.

    The Qt application owns the actual QClipboard connection; this adapter
    simply forwards changed text after a light sanity check.
    """

    name = "clipboard"

    def __init__(self, on_origin=None, on_trans=None, on_status=None):
        super().__init__(on_origin, on_trans, on_status)
        self._last = ""

    def start(self) -> None:
        super().start()
        self.emit_status("Clipboard watcher enabled")

    def handle_clipboard_text(self, text: str) -> None:
        if not self._running:
            return
        cleaned = (text or "").strip()
        if not cleaned or cleaned == self._last:
            return
        if len(cleaned) > 4000:
            return
        self._last = cleaned
        self.emit_origin(cleaned)
