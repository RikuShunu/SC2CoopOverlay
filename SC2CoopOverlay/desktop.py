"""Windows work areas, taskbar and global shortcuts. No game hooks."""

import ctypes as ct
from ctypes import wintypes as w
import threading, queue

user = ct.WinDLL("user32", use_last_error=True)
user.MonitorFromRect.argtypes = [ct.POINTER(w.RECT), w.DWORD]
user.MonitorFromRect.restype = w.HANDLE
user.GetMonitorInfoW.argtypes = [w.HANDLE, ct.c_void_p]
user.GetParent.argtypes = [w.HWND]
user.GetParent.restype = w.HWND
user.GetWindowLongW.argtypes = [w.HWND, ct.c_int]
user.SetWindowLongW.argtypes = [w.HWND, ct.c_int, w.LONG]
user.SetWindowPos.argtypes = [
    w.HWND,
    w.HWND,
    ct.c_int,
    ct.c_int,
    ct.c_int,
    ct.c_int,
    w.UINT,
]
user.ShowWindow.argtypes = [w.HWND, ct.c_int]
user.IsWindowVisible.argtypes = [w.HWND]
user.GetMessageW.argtypes = [ct.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
user.PostThreadMessageW.argtypes = [w.DWORD, w.UINT, w.WPARAM, w.LPARAM]
APPWINDOW, TOOLWINDOW = 0x40000, 0x80
LAYERED, TRANSPARENT = 0x80000, 0x20
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012


class Monitor(ct.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("screen", w.RECT),
        ("work", w.RECT),
        ("flags", w.DWORD),
    ]


def clamp(rect, x, y, width, height):
    return (
        max(rect.left, min(x, rect.right - width)),
        max(rect.top, min(y, rect.bottom - height)),
    )


def fit(x, y, width, height, cursor=None):
    r = w.RECT(x, y, x + width, y + height)
    if cursor:
        a, b = cursor
        r = w.RECT(a, b, a + 1, b + 1)
    info = Monitor()
    info.size = ct.sizeof(info)
    if user.GetMonitorInfoW(user.MonitorFromRect(ct.byref(r), 2), ct.byref(info)):
        return clamp(info.work, x, y, width, height)
    return x, y


def style(root, locked, show=False, *, compact=False):
    """只在任务栏归属改变时重映射窗口，保留置顶、透明色和穿透。"""
    hwnd = user.GetParent(root.winfo_id())
    if not hwnd:
        return False
    flags = user.GetWindowLongW(hwnd, -20)
    shell_flags = APPWINDOW | TOOLWINDOW
    wanted = (flags & ~shell_flags) | (TOOLWINDOW if compact else APPWINDOW)
    wanted = (wanted | LAYERED | TRANSPARENT) if locked else (wanted & ~TRANSPARENT)
    remap = (show or (flags ^ wanted) & shell_flags) and user.IsWindowVisible(hwnd)
    if remap:
        user.ShowWindow(hwnd, 0)
    try:
        if flags != wanted:
            user.SetWindowLongW(hwnd, -20, wanted)
            user.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x37)
    finally:
        if remap:
            user.ShowWindow(hwnd, 8)  # SW_SHOWNA，不抢游戏焦点
    actual = user.GetWindowLongW(hwnd, -20)
    return not ((actual ^ wanted) & (shell_flags | TRANSPARENT))


class Hotkeys:
    """给 RegisterHotKey 单独的消息队列，避免 Tk 提前取走 WM_HOTKEY。"""

    def __init__(self):
        self.queue = queue.SimpleQueue()
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.ids = {}
        self.keys = {}
        self.worker = threading.Thread(target=self.listen, daemon=True)
        self.worker.start()
        self.ready.wait(1)

    def listen(self):
        try:
            for i, (key, options) in enumerate(
                [
                    ("attack", [1]),
                    ("armor", [2]),
                    ("lock", [3, 6, 7, 8, 10]),
                    ("exit", [4]),
                    ("advice", [5]),
                    ("ocr", [11]),
                    ("skill", [9]),
                ],
                900,
            ):
                for n in options:
                    if user.RegisterHotKey(None, i, 0x4006, 0x6F + n):
                        self.ids[i] = key
                        self.keys[key] = f"F{n}"
                        break
            msg = w.MSG()
            # 即使所有快捷键都冲突，也先建好线程消息队列再通知主线程。
            user.PeekMessageW(ct.byref(msg), None, 0, 0, 0)
            self.ready.set()
            while not self.stop.is_set():
                # 此线程没有窗口。关闭时也要接收主线程投递的退出消息。
                if user.GetMessageW(ct.byref(msg), None, 0, 0) <= 0:
                    break
                if msg.message == WM_HOTKEY and msg.wParam in self.ids:
                    self.queue.put(self.ids[msg.wParam])
        finally:
            for i in self.ids:
                user.UnregisterHotKey(None, i)

    def close(self):
        self.stop.set()
        if self.worker.is_alive() and self.ready.is_set():
            user.PostThreadMessageW(self.worker.native_id, WM_QUIT, 0, 0)
        self.worker.join(1)
