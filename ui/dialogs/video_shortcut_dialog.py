"""视频快捷键设置对话框"""

from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QMessageBox, QDialogButtonBox
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeyEvent


class VideoShortcutDialog(QDialog):
    """为视频文件设置快捷键的对话框"""

    def __init__(self, file_name: str, reserved_shortcuts: set[str], parent=None):
        super().__init__(parent)
        self._file_name = file_name
        self._reserved_shortcuts = reserved_shortcuts
        self._shortcut_name = ""
        self._setup_ui()

    def _setup_ui(self):
        self.setWindowTitle("设置视频快捷键")
        self.setFixedSize(380, 130)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        file_label = QLabel(f'为视频 "{self._file_name}" 设置快捷键')
        file_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        file_label.setWordWrap(True)
        layout.addWidget(file_label)

        self._key_label = QLabel("请按下快捷键...")
        self._key_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._key_label.setStyleSheet(
            "font-size: 18px; font-weight: bold; color: #4ea6ff; "
            "border: 2px dashed #555; border-radius: 6px; padding: 8px;"
        )
        layout.addWidget(self._key_label)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def keyPressEvent(self, event: QKeyEvent):
        # ESC 取消，不解析为快捷键
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        # Return/Enter 忽略，由 OK 按钮处理，避免被解析为快捷键 "Return"
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return
        if event.key() in (
            Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt,
            Qt.Key.Key_Meta, Qt.Key.Key_AltGr
        ):
            return

        name = self._key_event_to_name(event)
        if not name:
            return

        if name in self._reserved_shortcuts:
            reply = QMessageBox.warning(
                self, "快捷键冲突",
                f"快捷键 '{name}' 已被使用，\n是否覆盖？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self._shortcut_name = name
        self._key_label.setText(name)
        self._key_label.setStyleSheet(
            "font-size: 18px; font-weight: bold; color: #00ff88; "
            "border: 2px solid #00ff88; border-radius: 6px; padding: 8px;"
        )

    @staticmethod
    def _key_event_to_name(event: QKeyEvent) -> str:
        from PyQt6.QtCore import Qt

        key = event.key()
        mods = event.modifiers()
        parts = []

        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")

        key_map = {
            Qt.Key.Key_Space: "Space", Qt.Key.Key_Return: "Return",
            Qt.Key.Key_Escape: "Escape", Qt.Key.Key_Tab: "Tab",
            Qt.Key.Key_Backspace: "Backspace", Qt.Key.Key_Delete: "Delete",
            Qt.Key.Key_Insert: "Insert", Qt.Key.Key_Home: "Home",
            Qt.Key.Key_End: "End", Qt.Key.Key_PageUp: "PageUp",
            Qt.Key.Key_PageDown: "PageDown",
            Qt.Key.Key_Left: "Left", Qt.Key.Key_Right: "Right",
            Qt.Key.Key_Up: "Up", Qt.Key.Key_Down: "Down",
        }
        key_name = key_map.get(key, "")
        if not key_name and Qt.Key.Key_F1 <= key <= Qt.Key.Key_F35:
            key_name = f"F{key - Qt.Key.Key_F1.value + 1}"
        if not key_name and key < 0x1000000:
            try:
                char = chr(int(key))
                if char.isprintable() and not char.isspace():
                    key_name = char.upper()
            except (ValueError, OverflowError):
                pass

        if key_name:
            parts.append(key_name)
        return "+".join(parts) if parts else ""

    def _on_accept(self):
        if not self._shortcut_name:
            QMessageBox.warning(self, "未设置", "请先按下快捷键。")
            return
        self.accept()

    def shortcut_name(self) -> str:
        return self._shortcut_name
