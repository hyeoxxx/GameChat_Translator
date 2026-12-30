"""전역 핫키와 창 포커스에 필요한 Windows API.

핫키는 키보드 후킹 대신 RegisterHotKey를 쓰고, 게임에 키 입력을 보내지 않는다.
"""

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
MODIFIERS = {"alt": 0x0001, "ctrl": 0x0002, "shift": 0x0004, "win": 0x0008}
NAMED_KEYS = {"space": 0x20, "insert": 0x2D, "home": 0x24, "end": 0x23, "`": 0xC0}
NAMED_KEYS |= {f"f{n}": 0x6F + n for n in range(1, 13)}


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+alt+t' -> (modifier 플래그, 가상 키 코드)"""
    *modifiers, key = [part.strip().lower() for part in text.split("+")]
    flags = 0
    for name in modifiers:
        if name not in MODIFIERS:
            raise ValueError(f"알 수 없는 조합키: {name}")
        flags |= MODIFIERS[name]
    if key in NAMED_KEYS:
        return flags, NAMED_KEYS[key]
    if len(key) == 1 and key.isascii() and key.isalnum():
        return flags, ord(key.upper())
    raise ValueError(f"알 수 없는 키: {key or '(없음)'}")


def key_name(virtual_key: int) -> str:
    """parse_hotkey가 읽을 수 있는 키 이름. 핫키로 못 쓰는 키는 빈 문자열."""
    for name, code in NAMED_KEYS.items():
        if code == virtual_key:
            return name
    char = chr(virtual_key)
    return char.lower() if char in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ" else ""


def is_function_key(name: str) -> bool:
    return len(name) > 1 and name[0] == "f" and name[1:].isdigit()


def foreground_window() -> int | None:
    return user32.GetForegroundWindow()


def focus_window(hwnd: int | None) -> None:
    if hwnd:
        user32.SetForegroundWindow(hwnd)


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, hotkey_id: int, callback) -> None:
        super().__init__()
        self._hotkey_id = hotkey_id
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        # 창 없이 등록한 핫키는 스레드 메시지라서 Qt가 generic 쪽으로 전달한다.
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == self._hotkey_id:
                self._callback()
                return True, 0
        return False, 0


class GlobalHotkey(QObject):
    pressed = Signal()

    def __init__(self, app, hotkey_id: int, hotkey: str) -> None:
        super().__init__()
        self._app = app
        self._id = hotkey_id
        self.register(hotkey)
        self._filter = _HotkeyFilter(hotkey_id, self.pressed.emit)
        app.installNativeEventFilter(self._filter)

    def register(self, hotkey: str) -> None:
        flags, key = parse_hotkey(hotkey)
        self.unregister()
        if not user32.RegisterHotKey(None, self._id, flags | MOD_NOREPEAT, key):
            raise OSError(f"핫키 등록 실패: {hotkey} (다른 프로그램에서 사용 중)")
        self.text = hotkey

    def unregister(self) -> None:
        user32.UnregisterHotKey(None, self._id)

    def close(self) -> None:
        self._app.removeNativeEventFilter(self._filter)
        self.unregister()
