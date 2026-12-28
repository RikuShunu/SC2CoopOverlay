"""v0.7.2 挂件、蒙斯克两条独立升级线和续帧恢复。只使用本地合成数据。"""

import json, tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import main, engine, overlay, live, army, petview
from tests071 import row

YES = (1, 0, 0, 0)
NO = (0, 0, 0, 0)


def snapshot(a, t, issue=""):
    header = b"5-S2-1-11\0Mengsk\0" + bytes(190) + b"5-S2-1-12\0Artanis\0" + bytes(180)
    data = [
        row("PlayerCommander", (1, 1, 0, 0)),
        row("MengskCommander", YES),
        row("ArtanisCommander", (0, 1, 0, 0)),
        row("CommanderPrestigeMengskTroopers", YES),
        row("X"),
        row("Y"),
    ]
    for stat in ("Weapons", "Armors"):
        for n in range(1, 4):
            done = 1 if t == 600 else 2
            if stat == "Armors":
                if issue == "duplicate" and n == 2:
                    data.append(row("MengskTrooperArmorsLevel2", NO))
                if issue in ("just_two", "duplicate") and n == 3:
                    continue
                if issue == "partial" and n == 1:
                    continue
            if stat == "Armors" and n == 2:
                if issue == "gap":
                    continue
                if issue == "split":
                    data.append(row("Map-Upgrade"))
            complete = YES if n <= done else NO
            if stat == "Armors" and n == 2 and issue == "bad":
                complete = (2, 0, 0, 0)
            pending = n == done + 1
            if stat == "Armors" and issue == "empty" and n >= 2:
                continue
            data.append(
                row(
                    "MengskTrooper" + stat + "Level" + str(n),
                    complete,
                    YES if pending else NO,
                    (58, 0, 0, 0) if pending else NO,
                )
            )
    return live.read_frame(header + b"".join(data), {"5-S2-1-11"}, a.data, t)


def run():
    a = main.create(["--test"])
    a.root.attributes("-alpha", 0)
    a.cfg.update(sound=False, auto_army=False, suggest_first=True)
    d = "Mengsk:defense"
    for issue in ("split", "gap", "bad", "empty", ""):
        a._start_game(engine.GameSnapshot(600, "湮灭快车"))
        for t in (600, 630, 660):
            a.game_time = t
            a.apply_live(a._sync_token, snapshot(a, t, issue if t == 630 else ""))
            if t == 600:
                assert a.in_progress(d) == 2
                continue
            assert a.in_progress("Mengsk:attack") == 3
            if t == 630 and issue in ("gap", "bad", "empty"):
                assert d in a._uncertain and a.track_levels[d] == 1
                if issue != "empty":
                    assert a.in_progress(d) == 3
                else:
                    assert a.track_widgets[1]["elapsed"].cget("text") == "待核对"
            else:
                assert (
                    a.track_levels[d] == 2
                    and a.in_progress(d) == 3
                    and d not in a._uncertain
                )
        a._end_game()
    assert not a._uncertain
    # 三防正在研究，但二防这一行缺失。下帧二防已完成，三防这一行又缺失。
    # 二防必须能落账，在研进度不能被上一阶段的存疑标志覆盖。
    for issue in ("gap", "duplicate", "partial"):
        a._start_game(engine.GameSnapshot(600, "湮灭快车"))
        for t, data in ((600, issue if issue == "partial" else ""), (630, issue), (660, "just_two")):
            a.game_time = t
            a.apply_live(a._sync_token, snapshot(a, t, data))
            if issue == "partial" and t == 600:
                assert a.in_progress(d) == 2 and d in a._uncertain
            if issue == "duplicate" and t == 630:
                assert d in a._uncertain and not a.in_progress(d)
                assert not any(b[0]=="defense" and b[-1] for b in a._bars)
        assert a.track_levels[d] == 2 and not a.in_progress(d)
        a._end_game()
    a._start_game(engine.GameSnapshot(1111, "克哈裂痕"))
    a.commander_var.set(a.data.commander_by_id["Artanis"]["zh"])
    a._on_combo_changed()
    a.comp_var.set(engine.pretty_comp_name(a.data.comps[0]))
    a._on_combo_changed()
    a.cfg["auto_army"] = True
    a.apply_army(army.measure({"Dragoon": [(30, 0, 0)]}, "Artanis", 0))
    a.changed()
    a._toggle_collapsed()
    a.root.update()
    assert a._speech[0] == "gold"
    a.game_time = 1121
    a.changed()
    assert "下波" in a._speech[1], a._speech
    report = a.risk(a._pet_event, a._current_comp())
    assert "龙骑" in report.advice and "不朽" in report.short()
    for combo in [
        (50, 50, 50, 50),
        (200, 200, 200, 200),
        (150, 50, 175, 125),
        (125, 170, 60, 150),
        (100, 100, 100, 100),
    ]:
        for key, v in zip(petview.SIZES, combo):
            a.zoom_vars[key].set(v)
        a.resize_pet()
        a.root.update()
        L = a.pet_layout()
        assert (a.pet.winfo_width(), a.pet.winfo_height()) == (L.w, L.h)
        for item in a.pet.find_withtag("speech_text"):
            x, y, r, b = a.pet.bbox(item)
            assert x >= 0 and y >= 0 and r <= L.w and b <= L.h
        a.on_pointer(
            SimpleNamespace(x=L.gx + round(42 * L.g), y=L.gy + round(42 * L.g))
        )
        assert "血盾" in a._speech[1], a._speech
        a.hover_pet(False)
    a.pet.event_generate("<Control-MouseWheel>", delta=120, x=145, y=77)
    a.root.update()
    assert a.cfg["pet_zoom"] == 110, a.cfg["pet_zoom"]
    a.reset_zoom()
    assert a.cfg["pet_zoom"] == 100
    a.cfg["persistent_bubble"] = False
    a.update_pet()
    assert a._speech is None
    a.game_time = 1215
    a.changed()
    assert a._speech is None
    a.game_time = 1217
    a.changed()
    assert a._speech[0] == "red" and "15" in a._speech[1]
    a._toggle_collapsed()
    a._end_game()
    with tempfile.TemporaryDirectory() as td, patch.object(engine, "STATE", Path(td)):
        a.zoom_vars["pet_bubble"].set(135)
        a.args.no_save = False
        a.shutdown()
        assert overlay.checked_config()["pet_bubble"] == 135
    print(
        "Mengsk armor, independent attack, recovery, five zoom layouts, wheel, saved settings, hover and alarm OK"
    )


if __name__ == "__main__":
    run()
