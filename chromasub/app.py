from __future__ import annotations

from typing import Optional

from PIL.ImageQt import ImageQt
from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QWidget

from chromasub.adapters.clipboard import ClipboardAdapter
from chromasub.adapters.luna import LunaAdapter
from chromasub.adapters.textractor import TextractorAdapter
from chromasub.color.palette import PaletteStore, fallback_palette, palette_from_sample
from chromasub.color.sampler import sample_hair_color
from chromasub.config import load_config, palettes_dir, save_config
from chromasub.demo import DEMO_CUES, make_demo_frame
from chromasub.models import AppConfig, CharacterPalette, SubtitleCue
from chromasub.adapters.textractor import is_high_repetition, scoring_text
from chromasub.text.cleaner import (
    is_non_dialogue_ui_text,
    is_win32_menu_bar_text,
    prepare_hook_text,
)
from chromasub.text.pipeline import apply_incoming_cue, build_cue
from chromasub.ui.overlay import OverlayWindow
from chromasub.ui.tray import StyleDialog, TrayController
from chromasub.win32.capture import capture_client
from chromasub.win32.windows import enable_dpi_awareness, get_window_pid


class _Bridge(QObject):
    origin = Signal(str)
    trans = Signal(str)
    status = Signal(str)
    threads_changed = Signal()


class DemoBackdrop(QWidget):
    def __init__(self):
        super().__init__(None)
        self.setWindowTitle("ChromaSub Demo")
        # Demo is a normal window. The overlay stays topmost so this backdrop
        # cannot cover Style A subtitles.
        self.setWindowFlags(Qt.Window)
        frame = make_demo_frame(1280, 720)
        qimage = ImageQt(frame.convert("RGBA"))
        self._pix = QPixmap.fromImage(qimage)
        self.label = QLabel(self)
        self.label.setPixmap(self._pix)
        self.resize(1280, 720)
        self.label.resize(1280, 720)

    def client_rect(self) -> tuple[int, int, int, int]:
        geo = self.geometry()
        # Use the inner client area so the overlay matches the painted frame.
        frame = self.frameGeometry()
        x = geo.x()
        y = geo.y()
        return x, y, geo.width(), geo.height()


class ChromaSubApp:
    def __init__(self, argv: list[str], force_demo: bool = False, self_test: bool = False):
        enable_dpi_awareness()
        self.qt = QApplication.instance() or QApplication(argv)
        self.qt.setQuitOnLastWindowClosed(False)
        self.cfg = load_config()
        if force_demo:
            self.cfg.demo_mode = True
        self.self_test = self_test
        self.store = PaletteStore(palettes_dir())
        self.overlay = OverlayWindow(self.cfg.style)
        self.demo_window: Optional[DemoBackdrop] = None
        self.adapter = None
        self.bridge = _Bridge()
        self.bridge.origin.connect(self._on_origin)
        self.bridge.trans.connect(self._on_trans)
        self.bridge.status.connect(self._on_status)
        self.bridge.threads_changed.connect(self._on_threads_changed)
        self._thread_menu_sig = ""
        self.pending_origin = ""
        self.pending_trans = ""
        self.pending_speaker: Optional[str] = None
        self.pending_speaker_key: Optional[str] = None
        self.current_cue = SubtitleCue(None, None, "", "", True)
        self.current_palette = fallback_palette("default")
        self._pair_timer = QTimer()
        self._pair_timer.setSingleShot(True)
        self._pair_timer.setInterval(600)
        self._pair_timer.timeout.connect(self._flush_pair)
        self._demo_timer = QTimer()
        self._demo_timer.setInterval(4200)
        self._demo_timer.timeout.connect(self._advance_demo)
        self._demo_index = 0
        self.tray: Optional[TrayController] = None

        clipboard = self.qt.clipboard()
        clipboard.dataChanged.connect(self._on_clipboard)

    def run(self) -> int:
        self.overlay.show()
        if not self.self_test:
            self.tray = TrayController(
                cfg=self.cfg,
                on_attach=self.attach_window,
                on_source=self.set_source,
                on_toggle_mask=self.toggle_mask,
                on_style=self.edit_style,
                on_toggle_order=self.toggle_order,
                on_toggle_avatar=self.toggle_avatar_inset,
                on_override_color=self.override_color,
                on_resample=self.resample_current,
                on_demo=self.set_demo,
                on_quit=self.quit,
                on_pick_textractor=self.pick_textractor,
                on_luna_port=self.edit_luna_port,
                on_textractor_lock=self.lock_textractor_thread,
                on_textractor_unlock=self.unlock_textractor_thread,
                get_textractor_threads=self.textractor_threads,
            )
        if self.cfg.demo_mode or self.self_test:
            self.set_demo(True)
        else:
            self._start_adapter()
            self.overlay.show()
        if self.self_test:
            QTimer.singleShot(400, self.qt.quit)
        return self.qt.exec()

    def quit(self) -> None:
        self._stop_adapter()
        save_config(self.cfg)
        self.qt.quit()

    def attach_window(self, info: dict) -> None:
        self.cfg.demo_mode = False
        self._demo_timer.stop()
        if self.demo_window:
            self.demo_window.hide()
        self.cfg.target_hwnd = int(info["hwnd"])
        self.cfg.target_title = str(info["title"])
        self.cfg.game_slug = slug_from_title(self.cfg.target_title)
        self.overlay.attach_hwnd(self.cfg.target_hwnd)
        self.overlay.show()
        save_config(self.cfg)
        if self.cfg.input_source == "textractor":
            self._start_adapter()
        if self.tray:
            self.tray.notify("ChromaSub", f"已附加：{self.cfg.target_title}")
            self.tray.rebuild()

    def set_source(self, source: str) -> None:
        self.cfg.input_source = source
        save_config(self.cfg)
        self._start_adapter()
        if self.tray:
            self.tray.rebuild()

    def toggle_mask(self) -> None:
        self.cfg.style.mask_mode = "transparent" if self.cfg.style.mask_mode == "gradient" else "gradient"
        self.overlay.set_style(self.cfg.style)
        save_config(self.cfg)
        if self.tray:
            self.tray.rebuild()

    def toggle_order(self) -> None:
        self.cfg.style.jp_first = not self.cfg.style.jp_first
        self.overlay.set_style(self.cfg.style)
        save_config(self.cfg)
        if self.tray:
            self.tray.rebuild()

    def toggle_avatar_inset(self) -> None:
        self.cfg.style.avoid_left_avatar = not self.cfg.style.avoid_left_avatar
        self.overlay.set_style(self.cfg.style)
        save_config(self.cfg)
        if self.tray:
            self.tray.rebuild()

    def edit_style(self) -> None:
        dialog = StyleDialog(self.cfg)
        if dialog.exec():
            dialog.apply_to(self.cfg)
            self.overlay.set_style(self.cfg.style)
            save_config(self.cfg)

    def override_color(self, hair: str) -> None:
        key = self.current_cue.speaker_key
        if not key:
            if self.tray:
                self.tray.notify("ChromaSub", "当前没有角色名，无法覆盖发色")
            return
        palette = self.store.override(self.cfg.game_slug, key, hair, name=self.current_cue.speaker or key)
        self.current_palette = palette
        self.overlay.set_cue(self.current_cue, palette)
        if self.tray:
            self.tray.notify("ChromaSub", f"{palette.name} 发色已保存为 {palette.hair}")

    def resample_current(self) -> None:
        key = self.current_cue.speaker_key
        if not key:
            return
        # Drop cache entry then resolve again.
        data = self.store.load_game(self.cfg.game_slug)
        data.get("characters", {}).pop(key, None)
        self.store.save_game(self.cfg.game_slug, data)
        palette = self._resolve_palette(self.current_cue, force_sample=True)
        self.current_palette = palette
        self.overlay.set_cue(self.current_cue, palette)

    def set_demo(self, enabled: bool) -> None:
        self.cfg.demo_mode = bool(enabled)
        save_config(self.cfg)
        if enabled:
            self._stop_adapter()
            if self.demo_window is None:
                self.demo_window = DemoBackdrop()
            self.demo_window.show()
            rect = self.demo_window.client_rect()
            self.overlay.set_demo_rect(rect)
            self.overlay.show()
            self.overlay.keep_on_top()
            self.cfg.game_slug = "demo"
            self._demo_index = 0
            self._show_demo_cue()
            self._demo_timer.start()
            # Keep overlay aligned if the demo window moves.
            self._demo_align = QTimer()
            self._demo_align.setInterval(80)
            self._demo_align.timeout.connect(self._align_demo)
            self._demo_align.start()
        else:
            self._demo_timer.stop()
            if hasattr(self, "_demo_align"):
                self._demo_align.stop()
            if self.demo_window:
                self.demo_window.hide()
            self.overlay.demo_rect = None
            if self.cfg.target_hwnd:
                self.overlay.attach_hwnd(self.cfg.target_hwnd)
            self._start_adapter()
        if self.tray:
            self.tray.rebuild()

    def pick_textractor(self) -> None:
        path, _ = QFileDialog.getOpenFileName(None, "选择 TextractorCLI.exe", "", "Executable (*.exe);;All files (*)")
        if path:
            self.cfg.textractor_cli = path
            save_config(self.cfg)
            if self.cfg.input_source == "textractor":
                self._start_adapter()

    def edit_luna_port(self) -> None:
        if not self.tray:
            return
        port = self.tray.ask_luna_port()
        if port:
            self.cfg.luna_port = port
            save_config(self.cfg)
            if self.cfg.input_source == "luna":
                self._start_adapter()
            self.tray.rebuild()

    def _align_demo(self) -> None:
        if self.demo_window and self.cfg.demo_mode:
            self.overlay.set_demo_rect(self.demo_window.client_rect())
            self.overlay.keep_on_top()

    def _advance_demo(self) -> None:
        self._demo_index = (self._demo_index + 1) % len(DEMO_CUES)
        self._show_demo_cue()

    def _show_demo_cue(self) -> None:
        cue = DEMO_CUES[self._demo_index]
        palette = self._resolve_palette(cue, demo_image=make_demo_frame())
        self.current_cue = cue
        self.current_palette = palette
        self.overlay.set_cue(cue, palette)

    def _start_adapter(self) -> None:
        self._stop_adapter()
        source = self.cfg.input_source
        if source == "luna":
            self.adapter = LunaAdapter(
                host=self.cfg.luna_host,
                port=self.cfg.luna_port,
                on_origin=self.bridge.origin.emit,
                on_trans=self.bridge.trans.emit,
                on_status=self.bridge.status.emit,
            )
        elif source == "textractor":
            pid = get_window_pid(self.cfg.target_hwnd) if self.cfg.target_hwnd else 0
            self.adapter = TextractorAdapter(
                cli_path=self.cfg.textractor_cli,
                pid=pid,
                on_origin=self.bridge.origin.emit,
                on_status=self.bridge.status.emit,
                on_threads_changed=self.bridge.threads_changed.emit,
            )
        else:
            self.adapter = ClipboardAdapter(
                on_origin=self.bridge.origin.emit,
                on_status=self.bridge.status.emit,
            )
        self.adapter.start()

    def _stop_adapter(self) -> None:
        if self.adapter is not None:
            try:
                self.adapter.stop()
            except Exception:
                pass
            self.adapter = None

    def _on_clipboard(self) -> None:
        if self.cfg.demo_mode or self.cfg.input_source != "clipboard":
            return
        if isinstance(self.adapter, ClipboardAdapter):
            text = self.qt.clipboard().text()
            self.adapter.handle_clipboard_text(text)

    def _on_origin(self, text: str) -> None:
        try:
            self.pending_origin = text
            if self.cfg.input_source == "luna":
                self._pair_timer.start()
            else:
                self._display_texts(text, "")
        except Exception:
            return

    def _on_trans(self, text: str) -> None:
        try:
            self.pending_trans = text
            self._pair_timer.start()
        except Exception:
            return

    def _flush_pair(self) -> None:
        try:
            self._display_texts(self.pending_origin, self.pending_trans)
        except Exception:
            return

    def _display_texts(self, origin: str, trans: str) -> None:
        try:
            probe = origin or trans
            cleaned_probe = scoring_text(probe) if probe else ""
            if probe and (
                is_non_dialogue_ui_text(probe)
                or is_non_dialogue_ui_text(cleaned_probe)
                or is_win32_menu_bar_text(probe)
                or is_win32_menu_bar_text(cleaned_probe)
            ):
                return
            if cleaned_probe and is_high_repetition(cleaned_probe):
                return
            cleaned_origin = prepare_hook_text(origin) if origin else ""
            incoming = build_cue(cleaned_origin or origin, trans)
            update = apply_incoming_cue(
                self.current_cue,
                incoming,
                origin=cleaned_origin or origin,
                pending_speaker=self.pending_speaker,
                pending_speaker_key=self.pending_speaker_key,
            )
            self.pending_speaker = update.pending_speaker
            self.pending_speaker_key = update.pending_speaker_key
            if not update.changed:
                return
            cue = update.cue
            if not cue.has_text:
                return
            palette = self._resolve_palette(cue)
            self.current_cue = cue
            self.current_palette = palette
            self.overlay.set_cue(cue, palette)
        except Exception:
            return

    def textractor_threads(self) -> list[dict]:
        if isinstance(self.adapter, TextractorAdapter):
            return self.adapter.list_threads()
        return []

    def lock_textractor_thread(self, thread_id: str) -> None:
        if isinstance(self.adapter, TextractorAdapter):
            self.adapter.lock_thread(thread_id)
            if self.tray:
                self.tray.rebuild()

    def unlock_textractor_thread(self) -> None:
        if isinstance(self.adapter, TextractorAdapter):
            self.adapter.unlock_thread()
            if self.tray:
                self.tray.rebuild()

    def _on_threads_changed(self) -> None:
        threads = self.textractor_threads()
        signature = "|".join(
            f"{item.get('thread_id')}:{int(bool(item.get('locked')))}:{item.get('hook')}"
            for item in threads
        )
        if signature == self._thread_menu_sig:
            return
        self._thread_menu_sig = signature
        if self.tray:
            self.tray.rebuild()

    def _resolve_palette(
        self,
        cue: SubtitleCue,
        force_sample: bool = False,
        demo_image=None,
    ) -> CharacterPalette:
        if cue.narration or not cue.speaker_key:
            return fallback_palette("narration")
        if not force_sample:
            cached = self.store.get(self.cfg.game_slug, cue.speaker_key)
            if cached:
                return cached
        try:
            image = demo_image
            if image is None and self.cfg.demo_mode:
                image = make_demo_frame()
            if image is None and self.cfg.target_hwnd:
                image = capture_client(self.cfg.target_hwnd)
            if image is None:
                palette = fallback_palette("default")
                palette.name = cue.speaker or ""
                palette.key = cue.speaker_key
                return palette
            sample = sample_hair_color(image)
            palette = palette_from_sample(sample, name=cue.speaker or "", key=cue.speaker_key)
            self.store.put(self.cfg.game_slug, palette)
            return palette
        except Exception:
            palette = fallback_palette("default")
            palette.name = cue.speaker or ""
            palette.key = cue.speaker_key or ""
            return palette

    def _on_status(self, message: str) -> None:
        if self.tray:
            self.tray.tray.setToolTip(f"ChromaSub — {message}")


def slug_from_title(title: str) -> str:
    from chromasub.color.palette import slugify_game

    return slugify_game(title or "default")
