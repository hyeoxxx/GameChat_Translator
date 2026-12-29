"""화면이 멈추지 않도록 번역을 다른 스레드에서 실행한다."""

import threading
from typing import Callable

from PySide6.QtCore import QObject, Signal

from translator import TranslationError


class BackgroundCall(QObject):
    finished = Signal(str, str)  # 결과, 오류 메시지 (둘 중 하나는 빈 문자열)
    _raw = Signal(int, str, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._id = 0  # 취소됐거나 오래된 요청의 결과를 버리는 데 쓴다
        self.running = False
        self._raw.connect(self._on_raw)

    def start(self, function: Callable[..., str], *args) -> None:
        self._id += 1
        self.running = True
        threading.Thread(target=self._work, args=(self._id, function, args), daemon=True).start()

    def cancel(self) -> None:
        self._id += 1
        self.running = False

    def _work(self, call_id: int, function: Callable[..., str], args: tuple) -> None:
        try:
            result, error = function(*args), ""
        except TranslationError as e:
            result, error = "", str(e)
        except Exception as e:  # 스레드가 조용히 죽어 '번역 중'에 멈추는 것을 막는다
            result, error = "", f"예상하지 못한 오류: {e}"
        self._raw.emit(call_id, result, error)

    def _on_raw(self, call_id: int, result: str, error: str) -> None:
        if call_id == self._id:
            self.running = False
            self.finished.emit(result, error)
