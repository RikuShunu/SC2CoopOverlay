"""非演示挂件边界回归。只采用合成记录，锁定不调用系统穿透功能。"""

import ctypes
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import desktop
import engine
import live
import main
import petview
import test_fenix
import test_kerrigan
import test_nova
import test_vorazun
from test_hierarch import labels, tick
from test_horner_data import frame_blob
from test_switching import frame, send


@contextmanager
def match(a, initial):
    a._start_game(engine.GameSnapshot(initial.t, "往日神庙-A"))
    try:
        if not a.collapsed:
            a._toggle_collapsed()
        send(a, initial)
        yield
    finally:
        a._end_game()


def hover(a):
    with match(a, replace(test_fenix.sample(a.data, 0, 1), t=142)):
        bounds = a.pet.bbox(a.pet.find_withtag("reserve_icon")[1])
        x, y, right, bottom = bounds
        a.on_pointer(SimpleNamespace(x=(x + right) // 2, y=(y + bottom) // 2))
        assert a._hover_cell == 1 and "塔里斯" in a._speech[1]
        a.wheel_zoom(SimpleNamespace(delta=120))
        assert not a._hover and a._hover_cell == a._hover_row == -1
        assert "塔里斯" not in a._speech[1]
        a.reset_zoom()
        layout = a.pet_layout()
        pointer = SimpleNamespace(x=layout.gx + 10, y=layout.gy + 10)
        a.on_pointer(pointer)
        assert a._hover
        with (
            patch.object(a, "can_unlock", return_value=True),
            patch.object(desktop, "style", return_value=True),
        ):
            a._set_locked(True)
            try:
                # 透明窗口可能收不到 Leave，之前排队的 Motion 也不能恢复悬停。
                a.on_pointer(pointer)
                assert a.locked and not a._hover
                assert a._hover_row == a._hover_cell == -1
            finally:
                a._set_locked(False)
        a.on_pointer(pointer)
        assert a._hover


def interrupted(a):
    pending = {"attack": live.Line(1, 2, 27)}
    initial = replace(frame("Horner", 2, 1, True), t=105, lines=pending)
    key = "Horner:attack"
    for gap in (replace(initial, lines=None, slot=None), replace(initial, lines={})):
        with match(a, initial), patch.object(a, "_play_alert") as play:
            send(a, replace(gap, t=128))
            row = a.track_widgets[0]
            assert a.in_progress(key) == 2 and a.track_levels[key] == 1
            assert row["mode"].cget("text") == "待核"
            assert row["elapsed"].cget("text") == "待核对"
            assert not a._reminders and not a._nag
            play.assert_not_called()
            send(a, replace(initial, t=129))
            assert row["mode"].cget("text") == "自动"
            tick(a, 152)
            tick(a, 153)
            play.assert_called_once_with("attack_soon")
            assert "快升好了" in a._speech[1]
    # 连标两条后，较早那条虽不能再撤销，仍应按手动计时。
    empty = replace(initial, lines={"attack": live.Line(0), "defense": live.Line(0)})
    with match(a, empty):
        a._mark_upgrade("attack")
        a._mark_upgrade("defense")
        due = a._research[key] - 4
        send(a, live.Frame(due, None))
        assert not a.waiting_upgrade(key)
        assert a.track_widgets[0]["mode"].cget("text") == "手动"
        assert a._reminders


def compact(a):
    for name in petview.SIZES:
        a.zoom_vars[name].set(50)
    a.resize_pet()
    raw = frame_blob(1, 2, mastery=20, ring=(48, 24))
    f = live.read_frame(raw, {"5-S2-1-7"}, a.data, 142)
    with match(a, f):
        assert labels(a, "bond_text") == ("+14.4%", "+28.8%")
        assert labels(a, "squadron_text")[0] == "场12"
        assert a.pet_layout().g < 0.5
    with match(a, replace(test_kerrigan.fake(a.data, 3, 0), t=142)):
        assert "458" in labels(a, "readout_text")
    with match(a, replace(test_nova.sample(a.data, 1, 1), t=142)):
        assert "?" in labels(a, "nova_text") and "…" not in labels(a, "nova_text")
    with match(a, replace(test_vorazun.frame(a.data, 0, 1), t=142)):
        assert labels(a, "rate_text") == ("+0.28",)
        a.reset_zoom()
        assert labels(a, "rate_text") == ("+0.28/s",)


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test", "--no-save", "--no-hotkeys"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False, auto_commander=True, auto_upgrades=True)
    try:
        hover(app)
        interrupted(app)
        with patch.object(app, "scale", 1.0):
            compact(app)
        print("Hover reset, lock, slot recovery, manual timing and compact readings OK")
    finally:
        app.shutdown()
