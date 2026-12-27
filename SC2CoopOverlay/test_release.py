"""发布回归。验证旧版设置只读继承，以及核警告收成角标后图标能继续悬停。"""

import ctypes
import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import desktop
import engine
import main
import nuclear
import overlay
import test_mengsk
import test_stetmann
from test_hierarch import labels, tick
from test_switching import send


def check_profile(root):
    current = root / engine.PROFILE
    current.mkdir()
    lab, v075 = (root / key / "settings.json" for key in ("commander-lab", "v075"))
    with patch.object(engine, "STATE", current):
        assert engine.config_path().parent == current
        assert overlay.checked_config()["commander"] == engine.DEFAULTS["commander"]
        v075.parent.mkdir()
        v075.write_text('{"commander":"Fenix"}', encoding="utf-8")
        assert overlay.checked_config()["commander"] == "Fenix"
        lab.parent.mkdir()
        prefs = dict(commander="Mengsk", sound=False, locked=True, collapsed=True, pet_zoom=125)
        lab.write_text(json.dumps(prefs), encoding="utf-8-sig")
        before = lab.read_bytes(), v075.read_bytes()
        cfg = overlay.checked_config()
        assert cfg["commander"] == "Mengsk" and cfg["pet_zoom"] == 125
        assert not (cfg["sound"] or cfg["locked"] or cfg["collapsed"])
        assert not engine.config_path().exists()
        previous = root / "test18" / "settings.json"
        previous.parent.mkdir()
        previous.write_text(json.dumps(dict(prefs, pet_zoom=135)), encoding="utf8")
        keep = previous.read_bytes()
        cfg = overlay.checked_config()
        assert cfg["pet_zoom"] == 135 and not (cfg["locked"] or cfg["collapsed"])
        args = SimpleNamespace(test=True, no_hotkeys=True, no_save=False, demo=False, prestige=None)
        app = overlay.Overlay(args, engine.Tables(), cfg)
        try:
            assert app.root.title() == engine.APP_TITLE
            app.cfg["pet_zoom"] = 95
        finally:
            app.shutdown()
        assert engine.config_path().is_file()
        assert previous.read_bytes() == keep
        assert overlay.checked_config()["pet_zoom"] == 95
        assert before == (lab.read_bytes(), v075.read_bytes())
        # 损坏的新文件也不能把已经弃用的设置悄悄带回来。
        engine.config_path().write_text("{", encoding="utf-8")
        assert overlay.checked_config()["pet_zoom"] == engine.DEFAULTS["pet_zoom"]
        assert before == (lab.read_bytes(), v075.read_bytes())


def check_demo_positions(a):
    # 不曾拖过挂件的玩家，退出演示时不能意外获得一个已保存的挂件坐标。
    for original in (None, (180, 150), (-1440, 120)):
        a._positions.pop(True, None)
        if original is not None:
            a._positions[True] = original
        panel = a.root.winfo_x(), a.root.winfo_y()
        zoom = a.cfg["pet_zoom"]
        a.toggle_demo()
        assert a.collapsed
        a.wheel_zoom(SimpleNamespace(delta=120))
        a.root.update_idletasks()
        assert a.cfg["pet_zoom"] != zoom
        a._toggle_collapsed()
        a._drag_start(SimpleNamespace(x_root=100, y_root=100))
        a._drag_move(SimpleNamespace(x_root=170, y_root=150))
        a.root.update_idletasks()
        a.toggle_demo()
        a.root.update_idletasks()
        assert not a.collapsed and a.cfg["pet_zoom"] == zoom
        assert a._positions.get(True) == original, (original, a._positions)
        assert a._positions[False] == panel
        assert (a.root.winfo_x(), a.root.winfo_y()) == panel
    a._positions.pop(True)


def check_badge(a):
    for cid, builder, mx, my, row in (
        ("Mengsk", test_mengsk.frame, 128, 60, -2),
        ("Stetmann", test_stetmann.frame, 77, 101, -3),
    ):
        for p in range(4):
            a._start_game(engine.GameSnapshot(900, "天界封锁"))
            if not a.collapsed:
                a._toggle_collapsed()
            try:
                f = replace(builder(a.data, p % 2, p, 30), t=900, comp="突击团")
                send(a, f)
                assert a._current_commander()["id"] == cid and a._current_prestige_index() == p
                layout = a.pet_layout()
                pos = SimpleNamespace(
                    x=round(layout.gx + mx * layout.g),
                    y=round(layout.gy + my * layout.g),
                )
                a.on_pointer(pos)
                assert a._hover_row == row and a._speech[0] == "cyan"
                send(a, replace(f, t=901, contacts=(nuclear.Contact(3, 1, 1, 1, 1),)))
                assert "核弹" in "".join(labels(a, "speech_text"))
                tick(a, 908.99)
                assert "核弹" in "".join(labels(a, "speech_text"))
                tick(a, 909)
                assert a._nuclear.level(909) == 1 and a.pet.find_withtag("nuclear")
                # 分别覆盖停留在原图标、重新移入图标。
                panel = a._empire_view if cid == "Mengsk" else a._lab_view
                expected = panel.hover(row)
                assert expected and a._speech == expected, (cid, p, a._speech, expected)
                a.hover_pet(False)
                a.on_pointer(pos)
                assert a._hover_row == row and labels(a, "speech_text") == expected[1:]
                send(a, replace(f, t=910, contacts=()))
                assert a._nuclear.level(910) == 0 and a._speech[1] == expected[1]
            finally:
                a._end_game()


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    with (
        TemporaryDirectory() as tmp,
        patch("tkinter.Tk.deiconify", return_value=None),
        patch("tkinter.Tk.lift", return_value=None),
        patch.object(desktop, "style", return_value=True),
    ):
        check_profile(Path(tmp))
        app = main.create(["--test"])
        try:
            check_demo_positions(app)
            check_badge(app)
        finally:
            app.shutdown()
    print("Release: isolated settings, nuclear priority and badge hovers for 2 x 4 OK")
