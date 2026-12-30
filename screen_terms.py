"""캡처를 PC에서 먼저 대충 읽어서, 화면에 나온 용어만 골라낸다.

윈도우 내장 글자 인식(OCR)을 쓰므로 요금이 들지 않고 인터넷으로 나가지도 않는다.
글자를 조금씩 틀리게 읽기 때문에 번역에는 쓰지 않고 용어를 찾는 데만 쓴다.
"""

import asyncio
import re
from difflib import SequenceMatcher

from PySide6.QtGui import QImage

SIMILAR = 0.75  # 글자가 이만큼 비슷하면 같은 용어로 본다
SHORT = 4  # 이보다 짧거나 같은 말(cc, NL 등)은 정확히 같아야 한다
# OCR이 자주 헷갈리는 글자를 하나로 합친다.
LOOKALIKE = str.maketrans({"0": "o", "1": "l", "i": "l", "|": "l", "/": "", "'": "", "’": ""})


def read_screen(image_data: bytes) -> str:
    # 이 기능이 없는 PC에서도 앱은 켜져야 하므로 쓸 때 불러온다.
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        return ""
    image = QImage.fromData(image_data).convertToFormat(QImage.Format.Format_RGB32)
    writer = DataWriter()
    writer.write_bytes(bytes(image.constBits()))
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.BGRA8, image.width(), image.height()
    )

    async def recognize() -> str:
        return (await engine.recognize_async(bitmap)).text

    return asyncio.run(recognize())


def terms_on_screen(glossary: str, screen_text: str) -> str:
    """'한국어 = 영어' 줄 중에서 영어 쪽이 화면에 나온 것만 고른다.

    afk, WAP처럼 짧은 말은 OCR이 자주 놓치고 몇 개 안 되므로 항상 넣는다.
    """
    words = _words(screen_text)
    pairs = _letter_pairs("".join(words))

    def appears(term: str) -> bool:
        parts = _words(term)
        target = "".join(parts)
        if len(target) <= SHORT:
            return any(target == "".join(words[i : i + len(parts)]) for i in range(len(words)))
        wanted = _letter_pairs(target)
        if len(wanted & pairs) < len(wanted) / 2:  # 오래 걸리는 비교를 하기 전에 거른다
            return False
        matcher = SequenceMatcher(b=target, autojunk=False)
        for size in range(max(1, len(parts) - 1), len(parts) + 2):  # 띄어쓰기를 틀릴 수 있다
            for i in range(len(words)):
                matcher.set_seq1("".join(words[i : i + size]))
                if matcher.real_quick_ratio() >= SIMILAR and matcher.ratio() >= SIMILAR:
                    return True
        return False

    def needed(line: str) -> bool:
        terms = [term for term in line.partition("=")[2].split(",") if term.strip()]
        return bool(terms) and (
            len("".join(_words(terms[0]))) <= SHORT or any(appears(term) for term in terms)
        )

    return "\n".join(line for line in glossary.splitlines() if needed(line))


def _words(text: str) -> list[str]:
    found = re.findall(r"[\w>|/'’]+", text.lower())
    return [w for w in (f.translate(LOOKALIKE).replace("rn", "m") for f in found) if w]


def _letter_pairs(text: str) -> set[str]:
    return {text[i : i + 2] for i in range(len(text) - 1)}
