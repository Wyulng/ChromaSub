from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QMenu,
    QSpinBox,
    QSystemTrayIcon,
    QWidget,
)

from chromasub.models import AppConfig
from chromasub.win32.windows import list_windows


def make_tray_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setBrush(QColor("#E3AEB0"))
    painter.setPen(QColor("#6B292D"))
    painter.drawEllipse(6, 6, 52, 52)
    painter.setBrush(QColor("#101C3E"))
    painter.drawRoundedRect(16, 28, 32, 18, 3, 3)
    painter.end()
    return QIcon(pix)


class StyleDialog(QDialog):
    def __init__(self, cfg: AppConfig, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("ChromaSub 字幕样式")
        self.cfg = cfg
        layout = QFormLayout(self)
        self.speaker = QSpinBox()
        self.jp = QSpinBox()
        self.cn = QSpinBox()
        self.yoff = QSpinBox()
        for box, value, lo, hi in (
            (self.speaker, cfg.style.speaker_px, 14, 48),
            (self.jp, cfg.style.jp_px, 12, 42),
            (self.cn, cfg.style.cn_px, 16, 56),
            (self.yoff, cfg.style.y_offset, -200, 240),
        ):
            box.setRange(lo, hi)
            box.setValue(value)
        layout.addRow("角色名字号", self.speaker)
        layout.addRow("日文字号", self.jp)
        layout.addRow("中文字号", self.cn)
        layout.addRow("垂直偏移 Y（正值上移）", self.yoff)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def apply_to(self, cfg: AppConfig) -> None:
        cfg.style.speaker_px = self.speaker.value()
        cfg.style.jp_px = self.jp.value()
        cfg.style.cn_px = self.cn.value()
        cfg.style.y_offset = self.yoff.value()


class TrayController:
    def __init__(
        self,
        cfg: AppConfig,
        on_attach: Callable[[dict], None],
        on_source: Callable[[str], None],
        on_toggle_mask: Callable[[], None],
        on_style: Callable[[], None],
        on_toggle_order: Callable[[], None],
        on_override_color: Callable[[str], None],
        on_resample: Callable[[], None],
        on_demo: Callable[[bool], None],
        on_quit: Callable[[], None],
        on_pick_textractor: Callable[[], None],
        on_luna_port: Callable[[], None],
        on_toggle_avatar: Optional[Callable[[], None]] = None,
        on_textractor_lock: Optional[Callable[[str], None]] = None,
        on_textractor_unlock: Optional[Callable[[], None]] = None,
        get_textractor_threads: Optional[Callable[[], list]] = None,
    ):
        self.cfg = cfg
        self.on_attach = on_attach
        self.on_source = on_source
        self.on_toggle_mask = on_toggle_mask
        self.on_style = on_style
        self.on_toggle_order = on_toggle_order
        self.on_toggle_avatar = on_toggle_avatar
        self.on_override_color = on_override_color
        self.on_resample = on_resample
        self.on_demo = on_demo
        self.on_quit = on_quit
        self.on_pick_textractor = on_pick_textractor
        self.on_luna_port = on_luna_port
        self.on_textractor_lock = on_textractor_lock
        self.on_textractor_unlock = on_textractor_unlock
        self.get_textractor_threads = get_textractor_threads

        self.tray = QSystemTrayIcon(make_tray_icon())
        self.tray.setToolTip("ChromaSub")
        self.menu = QMenu()
        self.tray.setContextMenu(self.menu)
        self.rebuild()
        self.tray.show()

    def rebuild(self) -> None:
        self.menu.clear()

        attach_menu = self.menu.addMenu("附加游戏窗口")
        refresh = QAction("刷新窗口列表", self.menu)
        refresh.triggered.connect(self.rebuild)
        attach_menu.addAction(refresh)
        attach_menu.addSeparator()
        windows = list_windows()
        if not windows:
            empty = QAction("（未找到可见窗口 / 非 Windows 环境）", self.menu)
            empty.setEnabled(False)
            attach_menu.addAction(empty)
        for item in windows[:40]:
            action = QAction(f"{item['title']}  [PID {item['pid']}]", self.menu)
            action.triggered.connect(lambda _=False, info=item: self.on_attach(info))
            attach_menu.addAction(action)

        source_menu = self.menu.addMenu("文本来源")
        for key, label in (
            ("luna", "LunaTranslator WebSocket"),
            ("textractor", "TextractorCLI"),
            ("clipboard", "剪贴板监视"),
        ):
            action = QAction(label, self.menu)
            action.setCheckable(True)
            action.setChecked(self.cfg.input_source == key)
            action.triggered.connect(lambda _=False, k=key: self.on_source(k))
            source_menu.addAction(action)
        source_menu.addSeparator()
        luna_port = QAction(f"Luna 端口（当前 {self.cfg.luna_port}）", self.menu)
        luna_port.triggered.connect(self.on_luna_port)
        source_menu.addAction(luna_port)
        tex_path = QAction("选择 TextractorCLI.exe…", self.menu)
        tex_path.triggered.connect(self.on_pick_textractor)
        source_menu.addAction(tex_path)

        thread_menu = self.menu.addMenu("Textractor 线程")
        threads = self.get_textractor_threads() if self.get_textractor_threads else []
        locked = next((item for item in threads if item.get("locked")), None)
        if locked:
            current = QAction(
                f"当前锁定：{locked.get('hook') or 'thread'}",
                self.menu,
            )
        else:
            current = QAction("当前：自动选择主线程", self.menu)
        current.setEnabled(False)
        thread_menu.addAction(current)
        unlock = QAction("解锁 / 恢复自动选择", self.menu)
        unlock.setEnabled(bool(self.on_textractor_unlock) and bool(locked or threads))
        if self.on_textractor_unlock:
            unlock.triggered.connect(self.on_textractor_unlock)
        thread_menu.addAction(unlock)
        thread_menu.addSeparator()
        if not threads:
            empty_threads = QAction("（尚未收到 Textractor 线程）", self.menu)
            empty_threads.setEnabled(False)
            thread_menu.addAction(empty_threads)
        for item in threads[:24]:
            hook = item.get("hook") or "unknown"
            snippet = (item.get("last_text") or "").replace("\n", " ")
            if len(snippet) > 28:
                snippet = snippet[:28] + "…"
            mark = "锁定 · " if item.get("locked") else ""
            label = f"{mark}{hook}  {snippet}".strip()
            action = QAction(label, self.menu)
            action.setCheckable(True)
            action.setChecked(bool(item.get("locked")))
            thread_id = str(item.get("thread_id") or "")
            if self.on_textractor_lock and thread_id:
                action.triggered.connect(
                    lambda _=False, tid=thread_id: self.on_textractor_lock(tid)
                )
            thread_menu.addAction(action)

        mask_label = (
            "切换到：纯透明叠加"
            if self.cfg.style.mask_mode == "gradient"
            else "切换到：深蓝半透明渐变遮罩"
        )
        mask_action = QAction(mask_label, self.menu)
        mask_action.triggered.connect(self.on_toggle_mask)
        self.menu.addAction(mask_action)

        order_label = "当前：日文在上 / 中文在下" if self.cfg.style.jp_first else "当前：中文在上 / 日文在下"
        order_action = QAction(order_label + "（点击切换）", self.menu)
        order_action.triggered.connect(self.on_toggle_order)
        self.menu.addAction(order_action)

        avatar_label = "贴左" if self.cfg.style.avoid_left_avatar else "避让左下头像"
        avatar_action = QAction(avatar_label, self.menu)
        avatar_action.setEnabled(self.on_toggle_avatar is not None)
        if self.on_toggle_avatar:
            avatar_action.triggered.connect(self.on_toggle_avatar)
        self.menu.addAction(avatar_action)

        style_action = QAction("字号与垂直位置…", self.menu)
        style_action.triggered.connect(self.on_style)
        self.menu.addAction(style_action)

        color_action = QAction("覆盖当前角色发色…", self.menu)
        color_action.triggered.connect(self._pick_color)
        self.menu.addAction(color_action)

        resample_action = QAction("重新采样当前角色发色", self.menu)
        resample_action.triggered.connect(self.on_resample)
        self.menu.addAction(resample_action)

        demo_action = QAction("演示 / 预览模式", self.menu)
        demo_action.setCheckable(True)
        demo_action.setChecked(self.cfg.demo_mode)
        demo_action.triggered.connect(lambda checked: self.on_demo(bool(checked)))
        self.menu.addAction(demo_action)

        self.menu.addSeparator()
        quit_action = QAction("退出 ChromaSub", self.menu)
        quit_action.triggered.connect(self.on_quit)
        self.menu.addAction(quit_action)

    def _pick_color(self) -> None:
        color = QColorDialog.getColor(QColor("#E3AEB0"), None, "选择角色发色")
        if color.isValid():
            self.on_override_color(color.name().upper())

    def notify(self, title: str, message: str) -> None:
        self.tray.showMessage(title, message, QSystemTrayIcon.Information, 2500)

    def ask_luna_port(self) -> Optional[int]:
        value, ok = QInputDialog.getInt(None, "LunaTranslator", "WebSocket 端口", self.cfg.luna_port, 1, 65535)
        return int(value) if ok else None
