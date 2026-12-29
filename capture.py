"""화면을 드래그해서 고른 부분을 번역하고, 그 옆에 말풍선으로 보여준다."""

from typing import Callable

from PySide6.QtCore import QBuffer, QIODevice, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QScreen,
)
from PySide6.QtWidgets import QLabel, QWidget

import win32
from background import BackgroundCall
from translator import Capture

ORANGE = QColor("#F5A65B")
MIN_SIDE = 20  # API는 너무 작거나 가로세로 비율이 200:1을 넘는 이미지를 거절한다
SMALL_PIXELS = 500_000  # 이보다 작으면 글자가 잘 읽히도록 2배로 키운다
MAX_PIXELS = 2_500_000  # 이보다 크면 줄여서 이미지 요금을 제한한다
MAX_PNG_BYTES = 5_000_000


def encode_capture(image: QImage) -> Capture:
    pixels = image.width() * image.height()
    scale = 2.0 if pixels <= SMALL_PIXELS else min(1.0, (MAX_PIXELS / pixels) ** 0.5)
    if scale != 1.0:
        image = image.scaled(
            round(image.width() * scale),
            round(image.height() * scale),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    data, mime = _to_bytes(image, "PNG"), "image/png"
    if len(data) > MAX_PNG_BYTES:
        data, mime = _to_bytes(image, "JPEG", 90), "image/jpeg"
    return Capture(data, mime, image.width(), image.height())


def _to_bytes(image: QImage, file_format: str, quality: int = -1) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, file_format, quality)
    return bytes(buffer.data())


class RegionSelector(QWidget):
    """멈춘 화면 위에서 번역할 영역을 고르는 창."""

    selected = Signal(QRect)  # 화면 왼쪽 위를 (0, 0)으로 하는 좌표
    cancelled = Signal()

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setWindowTitle("GameChat Translator")
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._shot = QPixmap()
        self._last: QRect | None = None
        self._start: QPoint | None = None
        self._rect = QRect()

    def open(self, screen: QScreen, shot: QPixmap, last: QRect | None) -> None:
        self._shot, self._last = shot, last
        self._start, self._rect = None, QRect()
        self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        self.activateWindow()
        win32.focus_window(int(self.winId()))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = event.position().toPoint()
            self._rect = QRect()
        elif event.button() == Qt.MouseButton.RightButton:
            self.cancelled.emit()

    def mouseMoveEvent(self, event) -> None:
        if self._start is not None:
            self._rect = QRect(self._start, event.position().toPoint()).normalized() & self.rect()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._start is None:
            return
        self._start = None
        if min(self._rect.width(), self._rect.height()) >= MIN_SIDE:
            self.selected.emit(self._rect)
        else:  # 실수로 클릭한 경우: 다시 고르게 둔다
            self._rect = QRect()
            self.update()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._last:
            self.selected.emit(self._last)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.drawPixmap(self.rect(), self._shot)
        shade = QPainterPath()
        shade.addRect(self.rect())
        if not self._rect.isEmpty():
            hole = QPainterPath()
            hole.addRect(self._rect)
            shade -= hole
        painter.fillPath(shade, QColor(0, 0, 0, 90))

        if self._last and self._rect.isEmpty():
            painter.setPen(QPen(ORANGE, 2, Qt.PenStyle.DashLine))
            painter.drawRect(self._last)
        if not self._rect.isEmpty():
            painter.setPen(QPen(ORANGE, 2))
            painter.drawRect(self._rect)

        hint = "번역할 부분을 드래그하세요 · Esc 취소"
        if self._last:
            hint = "번역할 부분을 드래그하세요 · Enter 지난 영역 · Esc 취소"
        font = QFont("Malgun Gothic")
        font.setPixelSize(16)
        painter.setFont(font)
        box = QFontMetrics(font).boundingRect(hint).adjusted(-16, -9, 16, 9)
        box.moveCenter(QPoint(self.width() // 2, 50))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(ORANGE, 2))
        painter.setBrush(QColor("#FFF8EC"))
        painter.drawRoundedRect(box, 14, 14)
        painter.setPen(QColor("#4A3426"))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, hint)


class ResultBubble(QWidget):
    """고른 영역을 가리키는 말풍선. 포커스와 마우스를 받지 않아 클릭이 뒤의 게임으로 간다."""

    TAIL = 14
    PADDING = 16
    GAP = 4

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._label = QLabel(self)
        self._label.setTextFormat(Qt.TextFormat.PlainText)
        self._label.setWordWrap(True)
        font = QFont("Malgun Gothic")
        font.setPixelSize(16)
        self._label.setFont(font)
        self._tail_side = ""  # "top", "bottom" 또는 꼬리 없음
        self._tail_x = 0
        self._hide_timer = QTimer(self, singleShot=True)
        self._hide_timer.timeout.connect(self.hide)

    def show_near(self, region: QRect, area: QRect, text: str, error: bool = False) -> None:
        """region(고른 영역)을 가리지 않는 곳에 띄운다. 둘 다 전체 화면 좌표."""
        self._label.setStyleSheet(f"color: {'#C2453A' if error else '#4A3426'};")
        self._label.setText(text)
        self._fit_text(area)
        self._place(region, area)
        self.update()
        self.show()
        self.raise_()

    def hide_later(self, text: str) -> None:
        self._hide_timer.start(8000 + 80 * len(text))

    def hideEvent(self, event) -> None:
        self._hide_timer.stop()

    def _fit_text(self, area: QRect) -> None:
        metrics = QFontMetrics(self._label.font())
        for width in (420, 640, 900):  # 글이 길면 더 넓은 말풍선을 쓴다
            size = metrics.boundingRect(
                QRect(0, 0, width, 100_000), int(Qt.TextFlag.TextWordWrap), self._label.text()
            )
            if size.height() <= area.height() * 0.5:
                break
        margin = self.PADDING + self.TAIL
        self._label.setGeometry(margin, margin, size.width() + 6, size.height() + 6)
        self.setFixedSize(self._label.width() + 2 * margin, self._label.height() + 2 * margin)

    def _place(self, region: QRect, area: QRect) -> None:
        width, height = self.width(), self.height()
        x = region.center().x() - width // 2
        x = max(area.left(), min(x, area.right() + 1 - width))
        self._tail_side = ""
        if region.bottom() + self.GAP + height <= area.bottom():
            y, self._tail_side = region.bottom() + self.GAP, "top"
        elif region.top() - self.GAP - height >= area.top():
            y, self._tail_side = region.top() - self.GAP - height, "bottom"
        else:  # 위아래에 자리가 없으면 더 넓은 쪽 옆에 둔다
            y = region.center().y() - height // 2
            y = max(area.top(), min(y, area.bottom() + 1 - height))
            if area.right() - region.right() >= region.left() - area.left():
                x = min(region.right() + self.GAP, area.right() + 1 - width)
            else:
                x = max(region.left() - self.GAP - width, area.left())
        self.move(x, y)
        margin = self.TAIL + 30
        self._tail_x = max(margin, min(region.center().x() - x, width - margin))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = self.rect().adjusted(self.TAIL, self.TAIL, -self.TAIL, -self.TAIL)
        shape = QPainterPath()
        shape.addRoundedRect(body, 18, 18)
        if self._tail_side:
            top = self._tail_side == "top"
            base = body.top() + 2 if top else body.bottom() - 1
            tip = 2 if top else self.height() - 2
            tail = QPainterPath()
            tail.addPolygon(
                QPolygonF(
                    [
                        QPoint(self._tail_x - 11, base),
                        QPoint(self._tail_x, tip),
                        QPoint(self._tail_x + 11, base),
                    ]
                )
            )
            tail.closeSubpath()
            shape = shape.united(tail)
        painter.setPen(QPen(ORANGE, 3))
        painter.setBrush(QColor("#FFF8EC"))
        painter.drawPath(shape)


class CaptureTranslator(QObject):
    """핫키 -> 화면 멈춤 -> 드래그 -> 번역 -> 말풍선"""

    region_changed = Signal(list)

    def __init__(
        self, translate: Callable[[Capture], str], last_region: list | None = None
    ) -> None:
        super().__init__()
        self._translate = translate
        self._last_region = last_region  # [화면 이름, x, y, 너비, 높이]
        self._screen: QScreen | None = None
        self._shot = QPixmap()
        self._region = QRect()
        self._previous_window: int | None = None

        self.selector = RegionSelector()
        self.selector.selected.connect(self._on_selected)
        self.selector.cancelled.connect(self._close_selector)
        self.bubble = ResultBubble()
        self._call = BackgroundCall(self)
        self._call.finished.connect(self._on_translated)

    def toggle(self) -> None:
        if self.selector.isVisible():
            self._close_selector()
        elif not self._call.running:
            # 이전 말풍선이 캡처에 찍히지 않도록 화면에서 사라질 시간을 준다.
            delay = 80 if self.bubble.isVisible() else 0
            self.bubble.hide()
            QTimer.singleShot(delay, self._open_selector)

    def _open_selector(self) -> None:
        self._previous_window = win32.foreground_window()
        self._screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self._shot = self._screen.grabWindow(0)
        self.selector.open(self._screen, self._shot, self._last_rect())

    def _last_rect(self) -> QRect | None:
        """지난 영역. 다른 모니터에서 골랐거나 해상도가 바뀌어 벗어나면 쓰지 않는다."""
        if not self._last_region or self._last_region[0] != self._screen.name():
            return None
        rect = QRect(*self._last_region[1:])
        return rect if QRect(QPoint(0, 0), self._screen.size()).contains(rect) else None

    def _close_selector(self) -> None:
        if self.selector.isActiveWindow():
            win32.focus_window(self._previous_window)
        self.selector.hide()

    def _on_selected(self, rect: QRect) -> None:
        self._close_selector()
        self._last_region = [self._screen.name(), *rect.getRect()]
        self.region_changed.emit(self._last_region)
        self._region = rect.translated(self._screen.geometry().topLeft())

        ratio = self._shot.devicePixelRatio()  # 윈도우 배율(125% 등)
        x, y, width, height = (round(value * ratio) for value in rect.getRect())
        image = self._shot.toImage().copy(x, y, width, height)
        image.setDevicePixelRatio(1.0)
        self._show("번역 중...")
        self._call.start(self._translate, encode_capture(image))

    def _on_translated(self, result: str, error: str) -> None:
        self._show(result or error, error=bool(error))
        self.bubble.hide_later(result or error)

    def _show(self, text: str, error: bool = False) -> None:
        self.bubble.show_near(self._region, self._screen.geometry(), text, error)
