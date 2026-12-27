"""独立的预报圆盘。只拥有自己的只读分层窗口，绝不移动或改写主窗口。"""
import ctypes as ct
from ctypes import wintypes as w
import struct
import time

import desktop
import radar_face
import wave_radar

u = desktop.user
gdi = ct.WinDLL("gdi32", use_last_error=True)
TOPMOST = 0x00000008
NO_ACTIVATE = 0x08000000
STYLE = NO_ACTIVATE | TOPMOST | desktop.TOOLWINDOW | desktop.TRANSPARENT | desktop.LAYERED
WS_POPUP = 0x80000000
ULW_ALPHA = 2
SW_SHOWNOACTIVATE = 4


class Blend(ct.Structure):
    _fields_ = [("op", w.BYTE), ("flags", w.BYTE), ("opacity", ct.c_ubyte), ("alpha", w.BYTE)]


u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ct.c_int, ct.c_int,
                             ct.c_int, ct.c_int, w.HWND, w.HMENU, w.HINSTANCE, ct.c_void_p]
u.CreateWindowExW.restype = w.HWND
u.DestroyWindow.argtypes = [w.HWND]
u.IsWindow.argtypes = [w.HWND]
u.GetWindowRect.argtypes = [w.HWND, ct.POINTER(w.RECT)]
u.UpdateLayeredWindow.argtypes = [
    w.HWND, w.HDC, ct.POINTER(w.POINT), ct.POINTER(w.SIZE), w.HDC,
    ct.POINTER(w.POINT), w.COLORREF, ct.POINTER(Blend), w.DWORD,
]
gdi.CreateCompatibleDC.argtypes = [w.HDC]
gdi.CreateCompatibleDC.restype = w.HDC
gdi.CreateDIBSection.argtypes = [w.HDC, ct.c_void_p, w.UINT, ct.POINTER(ct.c_void_p),
                                 w.HANDLE, w.DWORD]
gdi.CreateDIBSection.restype = w.HBITMAP
gdi.SelectObject.argtypes = [w.HDC, w.HANDLE]
gdi.SelectObject.restype = w.HANDLE
gdi.DeleteObject.argtypes = [w.HANDLE]
gdi.DeleteDC.argtypes = [w.HDC]


def _paint(hwnd, x, y, image, opacity):
    """一次提交预乘 BGRA。临时位图与 DC 在任何失败路径上都要释放。"""
    width, height = image.size
    source = image.tobytes("raw", "BGRa")
    header = struct.pack("<IiiHH6I", 40, width, -height, 1, 32, 0, len(source), 0, 0, 0, 0)
    ptr = ct.c_void_p()
    dc = gdi.CreateCompatibleDC(None)
    if not dc:
        raise ct.WinError(ct.get_last_error())
    bitmap = old = None
    try:
        bitmap = gdi.CreateDIBSection(dc, header, 0, ct.byref(ptr), None, 0)
        if not bitmap or not ptr.value:
            raise ct.WinError(ct.get_last_error())
        old = gdi.SelectObject(dc, bitmap)
        if not old:
            raise ct.WinError(ct.get_last_error())
        ct.memmove(ptr, source, len(source))
        blend = Blend(0, 0, round(opacity * 255), 1)
        if not u.UpdateLayeredWindow(hwnd, None, w.POINT(x, y), w.SIZE(width, height), dc,
                                     w.POINT(), 0, blend, ULW_ALPHA):
            raise ct.WinError(ct.get_last_error())
    finally:
        if old:
            gdi.SelectObject(dc, old)
        if bitmap:
            gdi.DeleteObject(bitmap)
        gdi.DeleteDC(dc)


def bounds_for(root):
    area = w.RECT()
    owner = u.GetParent(root.winfo_id())
    if not owner or not u.IsWindowVisible(owner) or not u.GetWindowRect(owner, ct.byref(area)):
        return None
    info = desktop.Monitor()
    info.size = ct.sizeof(info)
    if not u.GetMonitorInfoW(u.MonitorFromRect(ct.byref(area), 2), ct.byref(info)):
        return None
    rect = area.left, area.top, area.right-area.left, area.bottom-area.top
    bounds = info.work.left, info.work.top, info.work.right, info.work.bottom
    return owner, rect, bounds


def location(root, side):
    area = bounds_for(root)
    if not area:
        return None
    owner, rect, bounds = area
    spot = wave_radar.placement(rect, bounds, side, max(3, round(side * .022)))
    return (owner, *spot) if spot else None


class Satellite:
    """复用助手的 UI 时钟。不启线程，无预报时没有动画或独立计时器。"""
    def __init__(self):
        self.hwnd = self.owner = self.last = None
        self.failed = False

    def hide(self):
        if self.hwnd and self.last is not None:
            u.ShowWindow(self.hwnd, 0)
        self.last = None

    def close(self):
        if self.hwnd and u.IsWindow(self.hwnd):
            u.DestroyWindow(self.hwnd)
        self.hwnd = self.owner = self.last = None

    def show(self, owner, x, y, pic, opacity, key):
        if self.owner != owner or not self.hwnd or not u.IsWindow(self.hwnd):
            self.close()
            self.hwnd = u.CreateWindowExW(STYLE, "STATIC", "", WS_POPUP,
                                          x, y, *pic.size, owner, None, None, None)
            if not self.hwnd:
                raise ct.WinError(ct.get_last_error())
            self.owner = owner
        _paint(self.hwnd, x, y, pic, opacity)
        if self.last is None or not u.IsWindowVisible(self.hwnd):
            u.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        self.last = key

    def update(self, app):
        if (self.failed or not app.collapsed or not app.in_game or app._closing
                or not app.cfg.get("wave_radar", True) or not app.current_map
                or (not app.demo and app.api_status != "已连接")):
            self.hide()
            return
        try:
            events = app.active_schedule().get("events", ())
            marks = wave_radar.forecast(events, app.game_time, app.cfg["lead_seconds"],
                                        app.current_map, app._clearance)
            if not marks:
                self.hide()
                return
            size = min(444, max(142, round(180 * app.scale * app.cfg["pet_zoom"]/100)))
            target = location(app.root, size)
            if not target:
                self.hide()
                return
            owner, x, y, side = target
            phase = int(time.monotonic() * 10) % radar_face.PHASES
            key = (target, app.current_map, marks, phase, app.cfg["alpha"])
            if self.last == key:
                return
            pic = radar_face.render(side, app.current_map, marks, phase)
            self.show(owner, x, y, pic, app.cfg["alpha"], key)
        except Exception:
            # 极少数远程桌面或兼容层不支持分层窗口，退回原有气泡与语音。
            self.failed = True
            self.close()
            app.logger.exception("来向雷达不可用，保留挂件倒计时")
