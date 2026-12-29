"""핫키로 뜨는 번역 입력창.

한국어 입력 -> Enter -> 영어 번역을 클립보드에 복사 -> 게임으로 포커스 복귀
"""

from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QLineEdit, QVBoxLayout, QWidget

import win32
from background import BackgroundCall

HINT = "Enter 번역 · Esc 닫기"
RESULT_VISIBLE_MS = 5000

STYLE = """
#bubble { background: #FFF8EC; border: 3px solid #F5A65B; border-radius: 20px; }
QLineEdit {
    background: white; color: #4A3426; border: 2px solid #F8D3A8; border-radius: 12px;
    padding: 8px 12px; font: 16px "Malgun Gothic"; selection-background-color: #F5A65B;
}
QLineEdit:focus { border-color: #F5A65B; }
QLineEdit:read-only { color: #A08C7D; }
QLabel { color: #8A6A52; font: 13px "Malgun Gothic"; }
QLabel[state="done"] { color: #3E7B4F; font-weight: bold; }
QLabel[state="error"] { color: #C2453A; font-weight: bold; }
"""


class InputWindow(QWidget):
    def __init__(self, translate: Callable[[str], str]) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("GameChat Translator")
        self.setStyleSheet(STYLE)
        self.setFixedWidth(560)

        self._translate = translate
        self._call = BackgroundCall(self)
        self._call.finished.connect(self._on_finished)
        self._previous_window: int | None = None

        self.input = QLineEdit(placeholderText="하고 싶은 말을 한국어로 입력하세요")
        self.input.returnPressed.connect(self._submit)
        self.status = QLabel(HINT)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)

        bubble = QFrame(objectName="bubble")
        layout = QVBoxLayout(bubble)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.addWidget(self.input)
        layout.addWidget(self.status)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(bubble)

        self._hide_timer = QTimer(self, singleShot=True, interval=RESULT_VISIBLE_MS)
        self._hide_timer.timeout.connect(self.hide)

    def toggle(self) -> None:
        if self.isVisible() and self.isActiveWindow():
            self.dismiss()
        else:
            self.open()

    def open(self) -> None:
        self._call.cancel()
        self._hide_timer.stop()
        if not self.isActiveWindow():
            self._previous_window = win32.foreground_window()
        self.input.clear()
        self.input.setReadOnly(False)
        self._set_status(HINT)
        self._move_to_bottom_center()
        self.show()
        self.raise_()
        self.activateWindow()
        win32.focus_window(int(self.winId()))
        self.input.setFocus()

    def dismiss(self) -> None:
        """진행 중인 번역을 취소하고 게임으로 돌아간다."""
        self._call.cancel()
        self._hide_timer.stop()
        self._return_focus()
        self.hide()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
        else:
            super().keyPressEvent(event)

    def _submit(self) -> None:
        text = self.input.text().strip()
        if not text or self.input.isReadOnly():
            return
        self.input.setReadOnly(True)
        self._set_status("번역 중...")
        self._call.start(self._translate, text)

    def _on_finished(self, result: str, error: str) -> None:
        if error:
            self.input.setReadOnly(False)
            self._set_status(error, "error")
            return
        QGuiApplication.clipboard().setText(result)
        self._set_status(f"{result}\n복사했어요! 채팅창에 Ctrl+V 하세요", "done")
        self._return_focus()
        self._hide_timer.start()

    def _return_focus(self) -> None:
        # 번역하는 동안 사용자가 다른 창으로 옮겨 갔다면 포커스를 건드리지 않는다.
        if self.isActiveWindow():
            win32.focus_window(self._previous_window)

    def _set_status(self, text: str, state: str = "") -> None:
        self.status.setText(text)
        self.status.setProperty("state", state)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.adjustSize()

    def _move_to_bottom_center(self) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(
            area.center().x() - self.width() // 2,
            area.top() + int(area.height() * 0.68),
        )
