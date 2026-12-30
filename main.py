import json
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from budget import DailyBudget
from capture import CaptureTranslator
from input_window import InputWindow
from settings import SettingsWindow, describe_usage
from translator import Translator, load_glossary
from win32 import GlobalHotkey

APP_NAME = "GameChat Translator"
# exe로 묶었을 때는 설정과 키를 exe 옆에 둔다.
BASE_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
DEFAULT_CONFIG = {
    "hotkey": "ctrl+alt+t",
    "capture_hotkey": "ctrl+alt+c",
    "daily_limit_usd": 0.10,
    "model": "qwen3.8-flash",
    "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "ocr_filter": True,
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
        QMessageBox.critical(None, APP_NAME, f"실행 실패\n\n{e}")
        return 1

    glossary_path = BASE_DIR / "glossary.txt"
    translator = Translator(
        config["model"],
        config["base_url"],
        load_glossary(glossary_path),
        BASE_DIR / "qwen_api_key.txt",
        budget,
        bool(config["ocr_filter"]),
    )
    window = InputWindow(translator.translate_chat)
    chat_hotkey.pressed.connect(window.toggle)
    capture = CaptureTranslator(translator.translate_image, config["last_region"])
    capture_hotkey.pressed.connect(capture.toggle)

    def remember_region(region: list) -> None:
        config["last_region"] = region
        save_config(config)

    capture.region_changed.connect(remember_region)
    app.aboutToQuit.connect(chat_hotkey.close)
    app.aboutToQuit.connect(capture_hotkey.close)

    settings = SettingsWindow(
        config, save_config, budget, translator, glossary_path, chat_hotkey, capture_hotkey
    )

    menu = QMenu()
    usage = menu.addAction(describe_usage(budget))
    usage.setEnabled(False)
    menu.addAction("설정", settings.open_window)
    menu.addSeparator()
    chat_action = menu.addAction("", window.open)
    capture_action = menu.addAction("", capture.toggle)
    menu.addSeparator()
    menu.addAction("종료", app.quit)

    def refresh_menu() -> None:
        usage.setText(describe_usage(budget))
        chat_action.setText(f"내 채팅 번역 ({config['hotkey']})")
        capture_action.setText(f"화면 번역 ({config['capture_hotkey']})")

    refresh_menu()
    menu.aboutToShow.connect(refresh_menu)
    tray = QSystemTrayIcon(app.windowIcon(), app)
    tray.setToolTip(APP_NAME)
    tray.setContextMenu(menu)
    tray.show()
    tray.showMessage(
        APP_NAME, f"내 채팅 번역: {config['hotkey']}\n화면 번역: {config['capture_hotkey']}"
    )

    if not translator.has_key():
        settings.open_window()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
