"""Windows 通知区域。隐藏的原生窗口与 Tk 共用消息循环，菜单操作留到下一次 tick 执行。"""

from collections import deque
import ctypes as ct
from ctypes import wintypes as w
import logging
from engine import APP_TITLE, DATA, PROFILE

user = ct.WinDLL("user32", use_last_error=True)
shell = ct.WinDLL("shell32", use_last_error=True)
ptr = ct.c_ssize_t
callback = ct.WINFUNCTYPE(ptr, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class IconData(ct.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("hwnd", w.HWND),
        ("uid", w.UINT),
        ("flags", w.UINT),
        ("msg", w.UINT),
        ("icon", w.HICON),
        ("tip", w.WCHAR * 128),
        ("state", w.DWORD),
        ("mask", w.DWORD),
        ("info", w.WCHAR * 256),
        ("version", w.UINT),
        ("title", w.WCHAR * 64),
        ("infoFlags", w.DWORD),
        ("guid", ct.c_byte * 16),
        ("balloon", w.HICON),
    ]


def bind(dll, name, out, *args):
    f = getattr(dll, name)
    f.restype = out
    f.argtypes = args
    return f


H, U, S = w.HANDLE, w.UINT, w.LPCWSTR
window = bind(
    user,
    "CreateWindowExW",
    H,
    w.DWORD,
    S,
    S,
    w.DWORD,
    ct.c_int,
    ct.c_int,
    ct.c_int,
    ct.c_int,
    H,
    H,
    H,
    H,
)
setproc = bind(user, "SetWindowLongPtrW", ptr, H, ct.c_int, ptr)
forward = bind(user, "CallWindowProcW", ptr, ptr, H, U, w.WPARAM, w.LPARAM)
destroy = bind(user, "DestroyWindow", w.BOOL, H)
load = bind(user, "LoadImageW", H, H, S, U, ct.c_int, ct.c_int, U)
release = bind(user, "DestroyIcon", w.BOOL, H)
register = bind(user, "RegisterWindowMessageW", U, S)
notify = bind(shell, "Shell_NotifyIconW", w.BOOL, w.DWORD, ct.POINTER(IconData))
menu = bind(user, "CreatePopupMenu", H)
append = bind(user, "AppendMenuW", w.BOOL, H, U, ct.c_size_t, S)
popup = bind(user, "TrackPopupMenu", U, H, U, ct.c_int, ct.c_int, ct.c_int, H, H)
free = bind(user, "DestroyMenu", w.BOOL, H)
foreground = bind(user, "SetForegroundWindow", w.BOOL, H)
post = bind(user, "PostMessageW", w.BOOL, H, U, w.WPARAM, w.LPARAM)
MESSAGE = 0x8000 + 73


class Tray:
    def __init__(self):
        self.actions = deque()
        self.icons = []
        self.available = self.locked = False
        self.restarted = register("TaskbarCreated")
        self.proc = callback(self.dispatch)
        self.old = 0
        self.hwnd = window(
            0x80,
            "STATIC",
            "SC2CoopAssistant.Tray." + PROFILE,
            0x80000000,
            0,
            0,
            0,
            0,
            None,
            None,
            None,
            None,
        )
        if not self.hwnd:
            raise ct.WinError(ct.get_last_error())
        try:
            self.old = setproc(self.hwnd, -4, ct.cast(self.proc, ct.c_void_p).value)
            if not self.old:
                raise ct.WinError(ct.get_last_error())
            for name in ("assistant", "passthrough"):
                icon = load(
                    None,
                    str(DATA / (name + ".ico")),
                    1,
                    user.GetSystemMetrics(49),
                    user.GetSystemMetrics(50),
                    16,
                )
                if not icon:
                    raise ct.WinError(ct.get_last_error())
                self.icons.append(icon)
            self.info = IconData(ct.sizeof(IconData), self.hwnd, 1, 7, MESSAGE)
            self.update(False)
        except Exception:
            self.close()
            raise

    def update(self, locked):
        self.locked = locked
        self.info.icon = self.icons[int(locked)]
        self.info.tip = APP_TITLE + " · " + (
            "鼠标穿透中，单击解锁" if locked else "可操作，右键打开菜单"
        )
        self.available = bool(
            notify(1, ct.byref(self.info)) or notify(0, ct.byref(self.info))
        )

    def dispatch(self, hwnd, msg, wp, lp):
        try:
            if msg == MESSAGE and wp == 1:
                if lp == 0x202:  # WM_LBUTTONUP
                    self.actions.append("unlock")
                elif lp == 0x205:  # WM_RBUTTONUP
                    self.show_menu()
                return 0
            if (
                msg == self.restarted
                and msg
                and len(self.icons) == 2
                and hasattr(self, "info")
            ):
                self.update(self.locked)
        except Exception:
            logging.exception("托盘消息")
            self.actions.append("unlock")
        return forward(self.old, hwnd, msg, wp, lp)

    def show_menu(self):
        m = menu()
        if not m:
            self.actions.append("unlock")
            return
        try:
            target = "unlock" if self.locked else "lock"
            toggle = append(
                m,
                8 if self.locked else 0,
                1,
                "关闭鼠标穿透（解锁）" if self.locked else "开启鼠标穿透（锁定）",
            )
            expand = append(m, 0, 2, "解锁并展开面板")
            if not (toggle or expand):
                self.actions.append("unlock")
                return
            append(m, 0x800, 0, None)
            append(m, 0, 3, "退出助手")
            pos = w.POINT()
            if not user.GetCursorPos(ct.byref(pos)):
                self.actions.append("unlock")
                return
            foreground(self.hwnd)
            chosen = popup(m, 0x182, pos.x, pos.y, 0, self.hwnd, None)
            post(self.hwnd, 0, 0, 0)
            if chosen in (1, 2, 3):
                self.actions.append({1: target, 2: "expand", 3: "exit"}[chosen])
        finally:
            free(m)

    def close(self):
        if not self.hwnd:
            return
        if hasattr(self, "info"):
            notify(2, ct.byref(self.info))
        self.available = False
        if self.old:
            setproc(self.hwnd, -4, self.old)
        destroy(self.hwnd)
        self.hwnd = None
        for icon in self.icons:
            release(icon)
        self.icons.clear()
