import json
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)

from budget import BudgetError, DailyBudget
from capture import CaptureTranslator
from input_window import InputWindow
from translator import Translator, load_glossary
from win32 import GlobalHotkey

APP_NAME = "GameChat Translator"
# exe로 묶었을 때는 설정과 키를 exe 옆에 둔다.
BASE_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
KEY_PAGE = "https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key"
DEFAULT_CONFIG = {
    "hotkey": "ctrl+alt+t",
    "capture_hotkey": "ctrl+alt+c",
    "daily_limit_usd": 0.10,
    "model": "qwen3.8-flash",
    "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "last_region": None,
}


def load_config() -> dict:
    path = BASE_DIR / "config.json"
    if not path.exists():
        return dict(DEFAULT_CONFIG)
    return DEFAULT_CONFIG | json.loads(path.read_text(encoding="utf-8-sig"))


def save_config(config: dict) -> None:
    text = json.dumps(config, ensure_ascii=False, indent=2)
    (BASE_DIR / "config.json").write_text(text + "\n", encoding="utf-8")


def make_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#F5A65B"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 18, 18)
    painter.setPen(QColor("white"))
    painter.setFont(QFont("Malgun Gothic", 26, QFont.Weight.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "역")
    painter.end()
    return QIcon(pixmap)


def ask_api_key(translator: Translator) -> None:
    key, accepted = QInputDialog.getText(
        None,
        APP_NAME,
        f"알리바바 Model Studio(싱가포르) API 키를 붙여넣으세요.\n(발급: {KEY_PAGE})",
        QLineEdit.EchoMode.Password,
    )
    if accepted and key.strip():
        translator.save_key(key)


def ask_daily_limit(budget: DailyBudget, config: dict) -> None:
    limit, accepted = QInputDialog.getDouble(
        None,
        APP_NAME,
        "하루에 최대 몇 달러까지 쓸까요?\n이 금액을 넘길 수 있는 요청은 보내지 않아요. (0 = 모두 막기)",
        budget.limit_usd,
        0.0,
        10.0,
        2,
    )
    if accepted:
        budget.limit_usd = config["daily_limit_usd"] = limit
        save_config(config)


def describe_usage(budget: DailyBudget) -> str:
    try:
        spent = budget.spent_today()
    except BudgetError:
        return "오늘 사용: 기록을 읽을 수 없음 (요청 차단 중)"
    remaining = max(0.0, budget.limit_usd - spent)
    return f"오늘 ${spent:.4f} 사용 · ${remaining:.4f} 남음 (한도 ${budget.limit_usd:.2f})"


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_icon())

    try:
        config = load_config()
        budget = DailyBudget(BASE_DIR / "usage.json", float(config["daily_limit_usd"]))
        chat_hotkey = GlobalHotkey(app, 1, config["hotkey"])
        capture_hotkey = GlobalHotkey(app, 2, config["capture_hotkey"])
    except (ValueError, TypeError, OSError) as e:
        QMessageBox.critical(None, APP_NAME, f"시작할 수 없어요.\n\n{e}")
        return 1

    translator = Translator(
        config["model"],
        config["base_url"],
        load_glossary(BASE_DIR / "glossary.txt"),
        BASE_DIR / "qwen_api_key.txt",
        budget,
    )
    window = InputWindow(translator.translate_chat)
    chat_hotkey.pressed.connect(window.toggle)
    capture = CaptureTranslator(translator.translate_image, config["last_region"])
    capture_hotkey.pressed.connect(capture.toggle)

    def remember_region(region: list) -> None:
        config["last_region"] = region
        save_config(config)

    capture.region_changed.connect(remember_region)
    app.aboutToQuit.connect(chat_hotkey.unregister)
    app.aboutToQuit.connect(capture_hotkey.unregister)

    menu = QMenu()
    usage = menu.addAction(describe_usage(budget))
    usage.setEnabled(False)
    menu.aboutToShow.connect(lambda: usage.setText(describe_usage(budget)))
    menu.addAction("하루 한도 설정", lambda: ask_daily_limit(budget, config))
    menu.addAction("API 키 입력", lambda: ask_api_key(translator))
    menu.addSeparator()
    menu.addAction(f"내 채팅 번역 ({config['hotkey']})", window.open)
    menu.addAction(f"화면 번역 ({config['capture_hotkey']})", capture.toggle)
    menu.addSeparator()
    menu.addAction("종료", app.quit)
    tray = QSystemTrayIcon(app.windowIcon(), app)
    tray.setToolTip(APP_NAME)
    tray.setContextMenu(menu)
    tray.show()
    tray.showMessage(
        APP_NAME, f"내 채팅 번역: {config['hotkey']}\n화면 번역: {config['capture_hotkey']}"
    )

    if not translator.has_key():
        ask_api_key(translator)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
