from __future__ import annotations

import threading
import time

from chromasub.adapters.base import TextAdapter

try:
    import websocket
except ImportError:  # pragma: no cover
    websocket = None


class LunaAdapter(TextAdapter):
    """LunaTranslator local WebSocket client.

    Connects to:
      ws://host:port/api/ws/text/origin
      ws://host:port/api/ws/text/trans
    Messages are plain text frames.
    """

    name = "luna"

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 2333,
        on_origin=None,
        on_trans=None,
        on_status=None,
    ):
        super().__init__(on_origin, on_trans, on_status)
        self.host = host
        self.port = int(port)
        self._threads: list[threading.Thread] = []
        self._sockets: list = []

    def start(self) -> None:
        if websocket is None:
            self.emit_status("websocket-client is not installed")
            return
        super().start()
        self._threads = [
            threading.Thread(target=self._loop, args=("origin",), daemon=True),
            threading.Thread(target=self._loop, args=("trans",), daemon=True),
        ]
        for thread in self._threads:
            thread.start()
        self.emit_status(f"LunaTranslator WS connecting to {self.host}:{self.port}")

    def stop(self) -> None:
        super().stop()
        for sock in list(self._sockets):
            try:
                sock.close()
            except Exception:
                pass
        self._sockets.clear()

    def _url(self, kind: str) -> str:
        path = "/api/ws/text/origin" if kind == "origin" else "/api/ws/text/trans"
        return f"ws://{self.host}:{self.port}{path}"

    def _loop(self, kind: str) -> None:
        delay = 1.0
        while self._running:
            ws = None
            try:
                ws = websocket.create_connection(self._url(kind), timeout=8)
                self._sockets.append(ws)
                self.emit_status(f"LunaTranslator {kind} connected")
                delay = 1.0
                ws.settimeout(1.0)
                while self._running:
                    try:
                        message = ws.recv()
                    except websocket.WebSocketTimeoutException:
                        continue
                    if message is None:
                        break
                    if isinstance(message, bytes):
                        message = message.decode("utf-8", errors="replace")
                    text = str(message)
                    try:
                        if kind == "origin":
                            self.emit_origin(text)
                        else:
                            self.emit_trans(text)
                    except Exception:
                        continue
            except Exception as exc:
                if self._running:
                    self.emit_status(f"LunaTranslator {kind} retry: {exc}")
                    time.sleep(delay)
                    delay = min(8.0, delay * 1.6)
            finally:
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass
                    if ws in self._sockets:
                        self._sockets.remove(ws)
