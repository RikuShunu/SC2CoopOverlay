"""真实 Tk / Windows 窗口样式和热键线程，模拟托盘可用性与连接状态，不注册全局键。"""

from collections import deque
from queue import SimpleQueue
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
import bridge, desktop, engine, main, runtime


def check_taskbar(a):
    class Tray:
        available = True
        actions = deque()

        def update(self, locked):
            self.locked = locked

        def close(self):
            pass

    def verify(hidden, locked=False):
        a.root.update()
        hwnd = desktop.user.GetParent(a.root.winfo_id())
        assert desktop.user.IsWindowVisible(hwnd)
        flags = desktop.user.GetWindowLongW(hwnd, -20)
        shell = desktop.TOOLWINDOW if hidden else desktop.APPWINDOW
        assert flags & (desktop.APPWINDOW | desktop.TOOLWINDOW) == shell, (
            hex(flags),
            shell,
        )
        assert bool(flags & desktop.TRANSPARENT) == locked == a.locked
        assert bool(a.root.attributes("-topmost"))
        assert a._compact_style == hidden

    a.tray = Tray()
    verify(False)
    a._toggle_collapsed()
    verify(True)
    a._set_locked(True)
    verify(True, True)
    a.apply_prefs()
    verify(True, True)
    a.tray.actions.append("unlock")
    a._keys()
    verify(True)
    a._set_locked(True)
    a.tray.available = False
    a._keys()
    verify(False)
    assert a.collapsed
    a.tray.available = True
    a._keys()
    verify(True)
    a._set_locked(True)
    a.tray.actions.append("expand")
    a._keys()
    verify(False)
    assert not a.collapsed
    # 热键冲突时退到 F6。托盘状态变化必须覆盖旧的按钮提示。
    a.tray.available = False
    with patch.object(a.root, "after") as later:
        a._set_locked(True)
        assert not a.locked and a.lock_btn.cget("text") == "无法锁定"
        delayed = later.call_args.args[1]
    keys = SimpleNamespace(
        worker=SimpleNamespace(is_alive=lambda: True), queue=SimpleQueue()
    )
    with patch.object(a, "_shortcuts", keys), patch.dict(a.hotkey_map, {"lock": "F6"}):
        a._set_locked(True)
        delayed()
        assert a.lock_btn.cget("text") == "解锁 F6"
        for present in (True, False, True):
            a.tray.available = present
            a._keys()
            verify(False, True)
            assert a.lock_btn.cget("text") == ("托盘解锁" if present else "解锁 F6")
        real = desktop.style
        with patch.object(
            desktop,
            "style",
            side_effect=lambda root, locked, **kw: (
                False if locked else real(root, locked, **kw)
            ),
        ):
            a.apply_prefs()
        verify(False)
        assert (
            a.title_label.cget("text") == "合作助手"
            and a.lock_btn.cget("text") == "锁定"
        )
        assert not a.tray.locked
    a.tray = None
    a._toggle_collapsed()
    verify(False)
    assert a.collapsed
    a._toggle_collapsed()
    verify(False)
    print("taskbar and tray recovery OK")


def check_hotkeys():
    with (
        patch.object(desktop.user, "RegisterHotKey", return_value=1),
        patch.object(desktop.user, "UnregisterHotKey", return_value=1),
    ):
        worker = desktop.Hotkeys()
        try:
            assert worker.ready.wait(2)
            for ident, key in worker.ids.items():
                assert desktop.user.PostThreadMessageW(
                    worker.worker.native_id, desktop.WM_HOTKEY, ident, 0
                )
                assert worker.queue.get(timeout=2) == key
        finally:
            worker.close()
        assert not worker.worker.is_alive()
    print("thread hotkeys and exit OK")


def check_wait():
    # 连续断开后退避，菜单恢复原间隔，局内即使暂断也不降频。
    intervals = []

    def pause(s):
        intervals.append(s)
        a.in_game = len(intervals) >= 8

    a = SimpleNamespace(
        in_game=False,
        demo=False,
        session_id=1,
        stop=SimpleNamespace(wait=pause, is_set=lambda: len(intervals) >= 10),
        inbox=SimpleNamespace(put=lambda row: None),
    )
    with patch.object(
        engine,
        "read_game",
        side_effect=[OSError()] * 6
        + [
            engine.GameSnapshot(0, in_game=False),
            OSError(),
            OSError(),
            engine.GameSnapshot(3),
        ],
    ):
        runtime.Runtime._poll(a)
    assert intervals == [0.85] * 4 + [2.0, 2.0, 0.85, 0.85, 0.32, 0.32], intervals
    print("disconnected, menu, game polling OK")


def check_refresh(a):
    a._start_game(engine.GameSnapshot(501, "湮灭快车"))
    a._toggle_collapsed()
    with patch.object(a, "forecast", wraps=a.forecast) as forecast:
        for t in range(502, 509):
            a._handle_snapshot(engine.GameSnapshot(t, "湮灭快车"), "已连接")
        assert forecast.call_count < 3, forecast.call_count
        old = forecast.call_count
        a._toggle_collapsed()
        assert forecast.call_count > old
        assert "08:28" in a.status_label.cget("text")
        assert a.timer.cget("text") == a._dial_text, (
            a.timer.cget("text"),
            a._dial_text,
        )
    a._end_game()
    # 颜色、透明边界、缩放及像素有任意一处变化就不能复用上一张图。
    im = Image.new("RGBA", (6, 6), (14, 17, 35, 121))
    c = a.pet
    first = bridge.texture(c, im, 6, layer="a")
    assert bridge.texture(c, im.copy(), 6, layer="a") is first
    im.putpixel((3, 1), (14, 17, 35, 94))
    second = bridge.texture(c, im, 6, layer="a")
    assert first is not second
    assert bridge.texture(c, im, 6, layer="a", cutoff=91) is not second
    assert bridge.texture(c, im, 8, layer="a").width() == 8
    for layer in "bcdef":
        bridge.texture(c, im, 6, layer=layer)
    assert len(c._layers) <= 3
    print("hidden panel refresh and image reuse OK")


if __name__ == "__main__":
    check_hotkeys()
    check_wait()
    app = main.create(["--test"])
    try:
        app.root.attributes("-alpha", 0)
        check_taskbar(app)
        check_refresh(app)
    finally:
        app.shutdown()
