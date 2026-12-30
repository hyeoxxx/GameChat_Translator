"""exe 배포판을 만든다: dist/GameChatTranslator.zip

    pip install -r requirements.txt pyinstaller
    python build_exe.py
"""

import json
import re
import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path

import PyInstaller.__main__
from packaging.requirements import Requirement
from PySide6.QtWidgets import QApplication

import main

NAME = "GameChatTranslator"
REPO = "https://github.com/hyeoxxx/GameChat_Translator"
ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
APP_DIR = ROOT / "dist" / NAME

GUIDE = f"""\
GameChat Translator

1. 압축을 푼 뒤 {NAME}.exe를 실행하세요. (압축 파일 안에서 바로 실행하면 안 돼요)
2. "Windows의 PC 보호" 창이 뜨면 추가 정보 -> 실행을 누르세요. 서명이 없는 프로그램이라 뜨는 창이에요.
3. API 키를 넣으세요. 발급 방법과 사용법은 아래 주소에 있어요.
   {REPO}

- API 키는 이 폴더의 qwen_api_key.txt에 암호화 없이 저장돼요. 폴더를 남에게 줄 때는 꼭 빼세요.
- 설정은 config.json, 게임 용어는 glossary.txt에서 바꾸고 다시 켜면 돼요.

라이선스: GPL-3.0 (LICENSE 파일), Copyright (C) 2026 hyeoxxx
소스 코드: {REPO}
"""

QT_NOTICE = """\
This program includes PySide6, Shiboken6 and Qt (Copyright (C) The Qt Company Ltd. and
other contributors), used under the GNU General Public License version 3 (see ../LICENSE).

Source code:
  PySide6 / Shiboken6 {version}: https://download.qt.io/official_releases/QtForPython/
  Qt: https://download.qt.io/official_releases/qt/
Third-party code in Qt: https://doc.qt.io/qt-6/licenses-used-in-qt.html
"""


def bundled_packages() -> list[str]:
    """requirements.txt의 패키지와, 그 패키지들이 필요로 하는 패키지 전부"""
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    queue = [Requirement(line).name for line in lines if line.strip()]
    found: list[str] = []
    while queue:
        name = re.sub(r"[-_.]+", "-", queue.pop()).lower()
        if name in found:
            continue
        found.append(name)
        for text in distribution(name).requires or []:
            requirement = Requirement(text)
            if not requirement.marker or requirement.marker.evaluate({"extra": ""}):
                queue.append(requirement.name)
    return sorted(found)


def write_licenses(folder: Path) -> None:
    folder.mkdir()
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", folder / "Python.txt")
    version = distribution("PySide6-Essentials").version
    (folder / "Qt-PySide6.txt").write_text(QT_NOTICE.format(version=version), encoding="utf-8")
    for name in bundled_packages():
        if name in ("pyside6-essentials", "shiboken6"):
            continue
        package = distribution(name)
        files = [f for f in package.files or [] if "LICENSE" in f.name.upper()]
        if not files:
            raise SystemExit(f"라이선스 파일이 없는 패키지: {name}")
        text = "\n\n".join(Path(f.locate()).read_text(encoding="utf-8") for f in files)
        (folder / f"{name}.txt").write_text(text, encoding="utf-8")


def build() -> None:
    BUILD.mkdir(exist_ok=True)
    app = QApplication([])
    main.make_icon().pixmap(64, 64).save(str(BUILD / "icon.ico"))
    app.quit()

    PyInstaller.__main__.run(
        [
            str(ROOT / "main.py"),
            f"--name={NAME}",
            "--windowed",
            "--noconfirm",
            "--clean",
            "--log-level=WARN",
            "--collect-submodules=winrt",  # 화면 글자 인식(screen_terms.py)
            f"--icon={BUILD / 'icon.ico'}",
            f"--specpath={BUILD}",
            f"--workpath={BUILD}",
            f"--distpath={APP_DIR.parent}",
        ]
    )

    shutil.copy(ROOT / "LICENSE", APP_DIR)
    shutil.copy(ROOT / "glossary.txt", APP_DIR)
    config = json.dumps(main.DEFAULT_CONFIG, ensure_ascii=False, indent=2)
    (APP_DIR / "config.json").write_text(config + "\n", encoding="utf-8")
    (APP_DIR / "설명.txt").write_text(GUIDE, encoding="utf-8-sig")
    write_licenses(APP_DIR / "licenses")
    print(shutil.make_archive(str(APP_DIR), "zip", APP_DIR.parent, NAME))


if __name__ == "__main__":
    build()
