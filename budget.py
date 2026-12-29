"""하루 사용 금액 한도.

API를 부르기 전에 reserve()로 최대 요금을 먼저 기록하고, 응답을 받은 뒤 settle()로
실제 요금으로 바꾼다. 응답을 못 받거나 프로그램이 꺼지면 최대 요금이 그대로 남는다.
"""

import json
import os
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path


class BudgetError(Exception):
    """호출을 막아야 할 때. 메시지는 사용자에게 그대로 보여준다."""


@dataclass(frozen=True)
class Reservation:
    day: str
    cost: float


class DailyBudget:
    def __init__(self, path: Path, limit_usd: float) -> None:
        self._path = path
        self._lock = threading.Lock()
        self.limit_usd = limit_usd

    def spent_today(self) -> float:
        with self._lock:
            return self._load()

    def reserve(self, max_cost: float) -> Reservation:
        with self._lock:
            spent = self._load()
            # '>'로 비교하면 한도가 NaN일 때 통과하므로, 한도 안이라고 확인될 때만 허용한다.
            if not spent + max_cost <= self.limit_usd:
                raise BudgetError(
                    f"하루 한도에 도달해서 요청을 막았어요 "
                    f"(오늘 ${spent:.4f} / 한도 ${self.limit_usd:.2f})"
                )
            self._save(spent + max_cost)
            return Reservation(self._today(), max_cost)

    def settle(self, reservation: Reservation, actual_cost: float) -> None:
        with self._lock:
            # 그사이 자정이 지났다면 어제 요금이므로 오늘 기록은 건드리지 않는다.
            if reservation.day == self._today():
                self._save(max(0.0, self._load() - reservation.cost + actual_cost))

    @staticmethod
    def _today() -> str:
        return date.today().isoformat()

    def _load(self) -> float:
        if not self._path.exists():
            return 0.0
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            day, spent = data["date"], float(data["spent_usd"])
            if not spent >= 0:  # NaN도 여기서 걸린다
                raise ValueError(spent)
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise BudgetError(
                f"사용 기록({self._path.name})을 읽을 수 없어서 요청을 막았어요. "
                "파일을 지우면 0부터 다시 시작해요"
            ) from e
        return spent if day == self._today() else 0.0

    def _save(self, spent: float) -> None:
        temp = self._path.with_suffix(".tmp")
        try:
            temp.write_text(
                json.dumps({"date": self._today(), "spent_usd": round(spent, 8)}),
                encoding="utf-8",
            )
            os.replace(temp, self._path)
        except OSError as e:
            raise BudgetError("사용 기록을 저장할 수 없어서 요청을 막았어요") from e
