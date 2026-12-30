"""트레이 아이콘에서 여는 설정 창. 저장하면 다시 켜지 않아도 바로 적용된다."""

from contextlib import suppress
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

import win32
from budget import BudgetError, DailyBudget
from translator import Translator, load_glossary

KEY_PAGE = "https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key"

STYLE = """
QDialog { background: #FFF8EC; }
QLabel, QCheckBox { color: #4A3426; font: 13px "Malgun Gothic"; }
QLabel[role="hint"] { color: #8A6A52; font-size: 12px; }
QLabel[role="error"] { color: #C2453A; font-weight: bold; }
QLineEdit, QDoubleSpinBox {
    background: white; color: #4A3426; border: 2px solid #F8D3A8; border-radius: 8px;
    padding: 5px 8px; font: 13px "Malgun Gothic"; selection-background-color: #F5A65B;
}
QLineEdit:focus, QDoubleSpinBox:focus { border-color: #F5A65B; }
QPushButton {
    background: white; color: #4A3426; border: 2px solid #F8D3A8; border-radius: 8px;
    padding: 6px 16px; font: 13px "Malgun Gothic";
}
QPushButton:hover, QPushButton:focus { border-color: #F5A65B; }
QPushButton:default { background: #F5A65B; border-color: #F5A65B; font-weight: bold; }
QPushButton:default:hover, QPushButton:default:focus { border-color: #C97B31; }
"""


def describe_usage(budget: DailyBudget) -> str:
    try:
        spent = budget.spent_today()
    except BudgetError:
        return "사용 기록 읽기 실패 (요청 차단됨)"
    return f"오늘 사용: ${spent:.4f} / ${budget.limit_usd:.2f}"


class HotkeyEdit(QLineEdit):
    """글자를 치는 대신, 누른 키 조합이 그대로 들어가는 칸."""

    recording = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)  # 한글 입력기도 꺼져서 한글 상태에서도 키를 제대로 읽는다
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

    def keyPressEvent(self, event) -> None:
        held = event.modifiers()
        modifiers = [
            name
            for name, flag in (
                ("ctrl", Qt.KeyboardModifier.ControlModifier),
                ("alt", Qt.KeyboardModifier.AltModifier),
                ("shift", Qt.KeyboardModifier.ShiftModifier),
                ("win", Qt.KeyboardModifier.MetaModifier),
            )
            if held & flag
        ]
        key = win32.key_name(event.nativeVirtualKey())
        # 조합키 없이 글자 하나만 등록하면 다른 창에서 그 글자를 칠 수 없게 된다.
        if key and (modifiers or win32.is_function_key(key)):
            self.setText("+".join([*modifiers, key]))
        elif not modifiers and event.key() in (
            Qt.Key.Key_Escape,
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            event.ignore()  # 창의 닫기/저장으로 넘긴다

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self.recording.emit(True)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.recording.emit(False)


class SettingsWindow(QDialog):
    def __init__(
        self,
        config: dict,
        save_config: Callable[[dict], None],
        budget: DailyBudget,
        translator: Translator,
        glossary_path: Path,
        chat_hotkey: win32.GlobalHotkey,
        capture_hotkey: win32.GlobalHotkey,
    ) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle("GameChat Translator 설정")
        self.setStyleSheet(STYLE)
        self._config = config
        self._save_config = save_config
        self._budget = budget
        self._translator = translator
        self._glossary_path = glossary_path
        self._hotkeys = (chat_hotkey, capture_hotkey)
        self._shown_limit = 0.0

        self.usage = QLabel()
        self.limit = QDoubleSpinBox(prefix="$ ", decimals=2, singleStep=0.05, maximum=10.0)
        self.limit.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.chat_edit, self.capture_edit = HotkeyEdit(), HotkeyEdit()
        self.key = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        glossary_button = QPushButton("glossary.txt 열기", autoDefault=False)
        glossary_button.clicked.connect(self._open_glossary)
        self.ocr_filter = QCheckBox("OCR 사전 필터링")
        for edit in (self.chat_edit, self.capture_edit):
            edit.recording.connect(self._pause_hotkeys)

        form = QFormLayout(horizontalSpacing=16, verticalSpacing=8)
        form.addRow("하루 한도", self.limit)
        form.addRow("", self._hint("초과 시 요청 차단"))
        form.addRow("내 채팅 번역 핫키", self.chat_edit)
        form.addRow("화면 번역 핫키", self.capture_edit)
        form.addRow("", self._hint("칸 클릭 후 키 입력"))
        form.addRow("API 키", self.key)
        link = self._hint(f'<a href="{KEY_PAGE}">알리바바 Model Studio (싱가포르)</a>')
        link.setOpenExternalLinks(True)
        form.addRow("", link)
        form.addRow("용어집", glossary_button)
        form.addRow("", self._hint("수정 후 아래 저장 버튼을 눌러야 적용됨"))
        form.addRow("", self.ocr_filter)
        form.addRow("", self._hint("끄면 용어집 전체 전송 (요금 증가)"))

        self.error = QLabel(wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        self.error.setProperty("role", "error")
        self.error.hide()

        cancel = QPushButton("취소", autoDefault=False)
        cancel.clicked.connect(self.reject)
        save = QPushButton("저장", default=True)
        save.clicked.connect(self._save)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(save)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addWidget(self.usage)
        layout.addLayout(form)
        layout.addWidget(self.error)
        layout.addLayout(buttons)
        layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)

    def open_window(self) -> None:
        if not self.isVisible():  # 이미 열려 있으면 입력하던 내용을 지우지 않는다
            self._load()
        self.show()
        self.raise_()
        self.activateWindow()
        win32.focus_window(int(self.winId()))

    def _load(self) -> None:
        self.usage.setText(describe_usage(self._budget))
        self.limit.setValue(self._budget.limit_usd)
        self._shown_limit = self.limit.value()
        self.chat_edit.setText(self._config["hotkey"])
        self.capture_edit.setText(self._config["capture_hotkey"])
        self.ocr_filter.setChecked(self._translator.ocr_filter)
        self.key.clear()
        has_key = self._translator.has_key()
        self.key.setPlaceholderText("저장됨" if has_key else "미입력")
        self.error.hide()
        (self.limit if has_key else self.key).setFocus()

    def _save(self) -> None:
        try:
            self._apply()
        except UnicodeDecodeError:
            self._show_error("glossary.txt 읽기 실패 (UTF-8로 저장 필요)")
        except (ValueError, OSError) as e:
            self._show_error(str(e))
        else:
            self.accept()

    def _apply(self) -> None:
        glossary = load_glossary(self._glossary_path)
        chat, capture = self.chat_edit.text(), self.capture_edit.text()
        if win32.parse_hotkey(chat) == win32.parse_hotkey(capture):
            raise ValueError("핫키 중복")
        changed = {
            "hotkey": chat,
            "capture_hotkey": capture,
            "ocr_filter": self.ocr_filter.isChecked(),
        }
        # 칸에는 소수 둘째 자리까지만 보이므로, 건드리지 않은 한도를 반올림해 저장하지 않는다.
        if self.limit.value() != self._shown_limit:
            changed["daily_limit_usd"] = self.limit.value()

        previous = [hotkey.text for hotkey in self._hotkeys]
        try:
            self._register([chat, capture])
            self._save_config(self._config | changed)
            if self.key.text().strip():
                self._translator.save_key(self.key.text())
        except OSError:
            with suppress(OSError):
                self._register(previous)
            with suppress(OSError):
                self._save_config(self._config)
            raise
        self._config.update(changed)
        self._budget.limit_usd = changed.get("daily_limit_usd", self._budget.limit_usd)
        self._translator.set_glossary(glossary)
        self._translator.ocr_filter = changed["ocr_filter"]

    def _register(self, texts: list[str]) -> None:
        # 두 핫키를 맞바꿀 수도 있으므로 모두 푼 다음에 등록한다.
        for hotkey in self._hotkeys:
            hotkey.unregister()
        for hotkey, text in zip(self._hotkeys, texts):
            hotkey.register(text)

    def _pause_hotkeys(self, recording: bool) -> None:
        """키를 고르는 동안에는 핫키를 풀어서, 지금 쓰는 조합을 눌러도 번역 창이 안 뜨게 한다."""
        for hotkey in self._hotkeys:
            if recording:
                hotkey.unregister()
                continue
            try:
                hotkey.register(hotkey.text)
            except OSError as e:
                self._show_error(str(e))

    def _open_glossary(self) -> None:
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._glossary_path))):
            self._show_error("glossary.txt 열기 실패")

    def _show_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.show()
        # 핫키 칸에서 Enter로 저장하다 실패하면 포커스가 그대로라 다시 풀어 줘야 한다.
        if self.chat_edit.hasFocus() or self.capture_edit.hasFocus():
            self._pause_hotkeys(True)

    @staticmethod
    def _hint(text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("role", "hint")
        return label
