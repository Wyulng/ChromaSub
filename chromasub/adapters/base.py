from __future__ import annotations

from typing import Callable, Optional

OriginCallback = Callable[[str], None]
TransCallback = Callable[[str], None]
StatusCallback = Callable[[str], None]


class TextAdapter:
    name = "base"

    def __init__(
        self,
        on_origin: Optional[OriginCallback] = None,
        on_trans: Optional[TransCallback] = None,
        on_status: Optional[StatusCallback] = None,
    ):
        self.on_origin = on_origin
        self.on_trans = on_trans
        self.on_status = on_status
        self._running = False

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def emit_origin(self, text: str) -> None:
        if self.on_origin and text is not None:
            try:
                self.on_origin(text)
            except Exception:
                return

    def emit_trans(self, text: str) -> None:
        if self.on_trans and text is not None:
            try:
                self.on_trans(text)
            except Exception:
                return

    def emit_status(self, message: str) -> None:
        if self.on_status:
            try:
                self.on_status(message)
            except Exception:
                return
