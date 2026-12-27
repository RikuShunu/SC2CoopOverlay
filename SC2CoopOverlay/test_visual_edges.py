"""真实 Tk 离屏回归。临时配置、合成双槽、模拟托盘，不注册全局热键。"""

from collections import deque
import ctypes
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import Mock, patch

import desktop
import eclipse
import engine
import hierarch
import live
import nuclear
import overlay
import petview
import spear
import tray
import vorazun
import test_fenix
import test_horner_ui as hh
import test_nova
import test_spear
import test_vorazun
from test_hierarch import labels
from test_switching import send
from test_tychus_ui import begin, snapshot
from test_zhcn import choose


def run_checks(path):
    assert path == engine.config_path()
    for key, value in (
        ("coach_off", [{}]),
        ("coach_off", None),
        ("muted_tracks", [[]]),
        ("muted_tracks", 42),
    ):
        path.write_text(json.dumps({key: value}), encoding="utf-8")
        assert overlay.checked_config()[key] == []
    saved = {
        "coach_off": ["Tychus", {}, "Fake", "Raynor", "Tychus", " Fenix", None],
        "muted_tracks": [
            "Tychus:attack",
            [],
            "Horner:defense",
            True,
            "Fake:attack",
            "Raynor:fake",
            "Fenix:attack ",
            "Horner:defense",
        ],
    }
    original = json.dumps(saved).encode("utf-8")
    path.write_bytes(original)
    args = SimpleNamespace(
        test=True, no_hotkeys=True, no_save=True, demo=False, prestige=None
    )
    a = overlay.Overlay(args, engine.Tables(), overlay.checked_config())
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        assert a._coach_off == {"Tychus", "Raynor"}
        assert a._muted == {"Tychus:attack", "Horner:defense"}
        a.enter_demo()
        a.toggle_demo()
        assert a._coach_off == {"Tychus", "Raynor"}
        assert a._muted == {"Tychus:attack", "Horner:defense"}
        a._coach_off.clear()
        a._muted.clear()
        nuclear_scale(a)
        odin_scale(a)
        hover_scale(a)
        partial_energy(a)
        pet_gestures(a)
        tray_actions(a)
    finally:
        a.shutdown()
    assert path.read_bytes() == original


def scale(a, zoom):
    a.cfg.update(dict.fromkeys(petview.SIZES, zoom))
    a.changed()


def nuclear_scale(a):
    for slot, cid in enumerate(("Fenix", "Artanis")):
        begin(a, 142)
        try:
            contact = nuclear.Contact(2, 1, 1, 4, 3)
            send(
                a,
                live.Frame(
                    142, None, cid=cid, slot=slot, prestige=1, contacts=(contact,)
                ),
            )
            for zoom in (50, 55, 60, 100):
                scale(a, zoom)
                assert a._current_commander()["id"] == cid
                assert a.pet.find_withtag("nuclear")
                head, detail = labels(a, "speech_text")
                assert head == "幽灵可能潜入" and detail.endswith("基地留反隐")
                if zoom >= 60:
                    assert detail == "敌方有核弹 · 基地留反隐"
        finally:
            a._end_game()


def odin_scale(a):
    for p, (value, symbol) in enumerate(((True, "✓"), (False, "○"), (None, "?"))):
        begin(a, 142)
        try:
            f = snapshot(142, p, p % 2)
            send(a, replace(f, outlaws=replace(f.outlaws, button=value, odin=600)))
            for zoom in (50, 55, 60, 75, 100, 150):
                scale(a, zoom)
                assert labels(a, "button_text") == (symbol,)
                assert labels(a, "odin_text") == ("10:00",)
                # Tk 给椭圆额外留一像素边框，用实际着色范围核对。
                assert a.pet.coords("match")[1] >= a.pet.bbox("odin")[3]
        finally:
            a._end_game()


def hover_scale(a):
    # 同一个源快照切大小。极小气泡保留判断，标准尺寸仍显示完整术语。
    for frame, tips in (
        (
            test_fenix.sample(a.data),
            ((0, "卡尔达利斯", "军团士兵"), (8, "仲裁者战甲", "塞布罗斯")),
        ),
        (test_spear.snapshot(a.data, 1, 2), ((-3, "投射能量场·25能", "25 能量"),)),
        (
            test_spear.snapshot(a.data, 0, 3),
            ((-2, "+0.281/秒", "亚顿之矛"), (-4, "轨道轰炸·50能", "50 能量")),
        ),
        (test_nova.sample(a.data, 1, 1), ((-2, "1200/分·未扣支出", "不计后续支出"),)),
        (
            hh.read(a, hh.fleet_blob(0, 2), 142),
            ((-5, "下波前+1组", "下波前可多一组"), (-7, "赶不上下波", "下波前来不及")),
        ),
    ):
        begin(a, 142)
        try:
            send(a, replace(frame, t=142))
            a.game_time = 146
            for zoom in (50, 100):
                scale(a, zoom)
                for index, short, full in tips:
                    a._hover = frame.cid == "Artanis"
                    a._hover_row = index if index < 0 else -1
                    a._hover_cell = index if index >= 0 else -1
                    a.update_pet()
                    text = labels(a, "speech_text")
                    assert text == a._speech[1:]
                    assert (short if zoom == 50 else full) in "".join(text)
        finally:
            a._end_game()


def partial_energy(a):
    source = test_vorazun.frame(a.data, 0, 1, 142).eclipse
    adun = test_spear.snapshot(a.data, 1, 2).spear
    for energy, cap in (
        (None, 290),
        (127, None),
        (float("nan"), 290),
        (-1, 290),
        (291, 290),
        (True, 290),
        (0, 0),
        (0, 290),
    ):
        tracker = vorazun.Tracker()
        tracker.observe(142, replace(source, energy=energy, maximum=cap))
        shadow = tracker.read(1, 142)
        hierarch_power = spear.read(2, replace(adun, energy=energy, maximum=cap), 0)
        for state in (shadow, hierarch_power):
            if energy == 0 and cap == 290:
                assert state.energy == 0 and state.maximum == 290
            else:
                assert state.energy is None and state.maximum is None
                assert all(skill.seconds is None for skill in state.skills)
        assert shadow.stop is not None and shadow.ships == source.ships
        eclipse.rails(shadow)


def pet_gestures(a):
    frame = test_vorazun.frame(a.data, 0, 1, 142)
    begin(a, 142)
    try:
        send(a, frame)
        with patch.object(a, "scale", 1.0):
            for z in (50, 55, 60, 100, 50, 100):
                scale(a, z)
                assert labels(a, "rate_text") == (("+0.28" if z <= 55 else "+0.28/s"),)
                assert a.pet.coords("rate")[1] - a.pet.coords("power")[1] >= 4
        l = a.pet_layout()
        left, top = hierarch.rail_origin(l)

        def point(x=258):
            return SimpleNamespace(
                x=round(left + x * l.g),
                y=round(top + 12 * l.g),
                x_root=440 + x,
                y_root=290,
            )

        icon = SimpleNamespace(available=True, update=Mock())
        with (
            patch.object(a, "cast") as cast,
            patch.object(a, "_drag_move") as move,
            patch.object(a, "tray", icon),
            patch.object(a, "dismiss_guidance") as dismiss,
        ):
            # 触控板微动不挪动窗口。重复释放不能重复修改技能时间。
            a._pet_down(point())
            a._pet_move(point(259))
            a._pet_up(point(259))
            a._pet_up(point(259))
            cast.assert_called_once_with("guard")
            assert not move.called
            cast.reset_mock()
            a._pet_down(point())
            a._pet_move(point(328))
            a._pet_move(point())
            a._pet_up(point())
            assert move.call_count == 2
            # 轻微跨越「黑洞 / 暗影卫队」边界，也不应记录技能。
            a._pet_down(point(230))
            a._pet_up(point(232))
            for skip in (False, True):
                a._pet_down(point())
                a._set_locked(True)
                assert a.locked
                if not skip:
                    a._pet_up(point())
                    for button in (2, 3):
                        a._pet_aux(SimpleNamespace(num=button))
                    a._pet_down(point())
                    a._pet_move(point(328))
                a._set_locked(False)
                a._pet_up(point())
            assert not dismiss.called and move.call_count == 2
            a._pet_down(point())
            a._toggle_collapsed()
            a._toggle_collapsed()
            a._pet_up(point())
            choose(a, "Artanis", 1)
            a._pet_down(point())
            choose(a, "Vorazun", 1)
            a._pet_up(point())
            a._pet_down(point())
            a._end_game()
            begin(a, 142)
            send(a, frame)
            a._pet_up(point())
            assert a.collapsed and not cast.called
    finally:
        a._end_game()


def tray_actions(a):
    icon = object.__new__(tray.Tray)
    icon.hwnd, icon.old, icon.restarted = 42, 0, 12345
    icon.actions, icon.icons, icon.info = deque(), [1, 2], tray.IconData()
    icon.available = icon.locked = True
    with patch.multiple(
        tray,
        menu=Mock(return_value=1),
        append=Mock(),
        free=Mock(),
        user=SimpleNamespace(GetCursorPos=Mock()),
        popup=Mock(),
        foreground=Mock(),
        post=Mock(),
        forward=Mock(return_value=0),
        notify=Mock(),
    ):
        for added, cursor in ((False, True), (True, False)):
            tray.append.return_value = added
            tray.user.GetCursorPos.return_value = cursor
            icon.dispatch(42, tray.MESSAGE, 1, 0x205)
            assert icon.actions.popleft() == "unlock"
        assert tray.free.call_count == 2 and not tray.popup.called
        tray.user.GetCursorPos.return_value = True
        tray.popup.return_value = 0
        icon.show_menu()
        assert not icon.actions  # 主动收起菜单不应解锁
        for locked, chosen, action in (
            (True, 1, "unlock"),
            (False, 1, "lock"),
            (True, 2, "expand"),
            (False, 3, "exit"),
        ):
            icon.locked = locked
            tray.popup.return_value = chosen
            icon.show_menu()
            assert icon.actions.popleft() == action
        icon.locked = True
        tray.notify.side_effect = [False, True]
        icon.dispatch(42, icon.restarted, 0, 0)
        assert icon.available and icon.info.icon == 2
        tray.notify.side_effect = None
        tray.notify.return_value = False
        icon.dispatch(42, icon.restarted, 0, 0)
        assert not icon.available
        with patch.object(a, "tray", icon):
            a.locked = True
            a._keys()
            assert not a.locked


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    with (
        TemporaryDirectory() as tmp,
        patch.object(engine, "STATE", Path(tmp)),
        patch.object(tk.Tk, "deiconify", return_value=None),
        patch.object(tk.Tk, "lift", return_value=None),
        patch.object(desktop, "style", return_value=True),
    ):
        run_checks(Path(tmp) / "settings.json")
    print("Visual edges: saved settings, compact warnings, Odin, tray recovery OK")
