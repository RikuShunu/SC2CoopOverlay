"""v0.7.3。合成场景，不需要星际客户端或私有录像。"""

import ctypes as ct
from ctypes import wintypes as wt
from types import SimpleNamespace as NS
from unittest.mock import patch

import main, engine, desktop, danger, army, live, probe, ui, battle, clearance, petview
from tests071 import header


def run():
    ct.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    root = a.root
    root.attributes("-alpha", 0)
    a.cfg.update(sound=False)
    tab = a.data
    try:
        c = tab.comp_by_id["Raiding Party"]
        h = header(c).replace("人类军团".encode(), "人类合成部队".encode())
        assert probe.enemy(h, tab.comps) == "突击团"
        assert not probe.enemy(h.replace("人类".encode(), "异虫".encode()), tab.comps)
        assert not probe.enemy(h + header(tab.comps[0]), tab.comps)
        assert (
            probe.enemy(
                header(tab.comps[15]).replace("军团".encode(), "合成虫巢".encode()),
                tab.comps,
            )
            == "滋生腐化"
        )
        assert ui.mutator("rift", 139) == ("×2", 1)
        assert ui.mutator("rift", 410) == ("×4", 90)
        assert ui.mutator("revive", 111, 121) == ("约", 10)
        assert ui.mutator("revive", 121, 121) == ("约", 55)
        assert ui.mutator("revive", 110)[1] is None
        assert desktop.clamp(wt.RECT(-1920, -80, 0, 1000), -325, -70, 320, 150) == (
            -325,
            -70,
        )
        assert desktop.clamp(wt.RECT(1920, 0, 3840, 1080), 1800, 100, 320, 150) == (
            1920,
            100,
        )
        assert desktop.clamp(wt.RECT(0, -1080, 1920, 0), 270, -90, 320, 150) == (
            270,
            -150,
        )
        # 模拟主屏左侧副屏，验证 Tk 负坐标与两种模式的独立恢复。
        with patch.object(desktop, "fit", lambda x, y, w, h, cursor=None: (x, y)):
            a._toggle_collapsed()
            a._dx = a._dy = 0
            a._drag_move(NS(x_root=-730, y_root=-80))
            root.update()
            a._toggle_collapsed()
            root.update()
            a._toggle_collapsed()
            root.update()
            assert (root.winfo_x(), root.winfo_y()) == (-730, -80), root.geometry()
            a._toggle_collapsed()
            a._positions.pop(True)
        a._start_game(engine.GameSnapshot(200, "湮灭快车"))
        a._toggle_collapsed()
        root.update()
        assert not a._bars
        a.apply_live(
            a._sync_token,
            live.Frame(
                200,
                "突击团",
                cid="Tychus",
                prestige=3,
                ally="Alarak",
                lines={"attack": live.Line(0, 1, 5), "defense": live.Line(0)},
                troops=army.Army((0, 0), "", "", 0),
            ),
        )
        assert a._current_comp()["id"] == c["id"]
        assert [b[0] for b in a._bars] == ["attack"]
        assert "快升好了" in a._speech[1]
        a.game_time = 211
        a.apply_live(
            a._sync_token,
            live.Frame(
                211,
                "突击团",
                cid="Tychus",
                lines={"attack": live.Line(1), "defense": live.Line(0)},
            ),
        )
        a.game_time = 265
        a.changed()
        assert a._idle and len(a._bars) == 1
        assert a.estimate(dict(t=11001, wave=True, meta="T4"), c)[0].startswith("参考")
        for tier in range(1, 8):
            assert a.estimate(dict(t=11001, wave=True, meta=f"T{tier}"), c)
        e = dict(t=950, wave=True, meta="T6|hybridbehemoth*2")
        r = a.risk(e, c)
        assert "坦克" in r.short() and "科学船" in r.short() and "防核" in r.warning
        assert not any("幽灵" in n for n in r.targets)
        assert "巨兽" not in ui.prediction(a, e, c)[0]
        for name in (
            "SiegeTank",
            "Thor",
            "Raven",
            "ScienceVessel",
            "Viper",
            "Infestor",
            "HighTemplar",
            "Reaver",
        ):
            r = danger.evaluate(
                a.stats,
                "Tychus",
                [80, 0],
                "按人口判断",
                3,
                [name, "Immortal", "hybriddestroyer"],
                e,
                [],
                False,
            )
            assert r.targets[0] == a.stats[name][0] and "毁灭者" not in r.short()
        r = a.risk(
            dict(t=360, meta="T2|hybriddestroyer"),
            tab.comp_by_id["Broodling Corruption"],
        )
        assert "跳虫" in r.short() and "异龙" in r.short()
        wave = dict(t=240, wave=True, label="红点-左")
        tracker = clearance.Tracker()
        tracker.observe("x", 240, {"a": (20, 20)})
        assert tracker.active("x", wave, 251)
        tracker.observe("x", 270, {"a": (20, 26)})
        assert not tracker.active("x", wave, 270)
        for delta in (19, 20, 50):
            loss = battle.Loss()
            for t, n in [(230, 91), (270, 91 - delta), (300, 91 - delta)]:
                loss.observe(
                    "x",
                    NS(t=t, cid="Raynor", troops=NS(supply=(n, 0)), hostile={1: 1}),
                    [wave],
                )
            assert loss.until == (282 if delta >= 20 else 0)
        a.game_time = 285
        a._loss.until = 294
        a.changed()
        assert a._speech[1] == "战损 · 减员≥20人口" and a._speech[2]
        a._end_game()
        a._start_game(engine.GameSnapshot(130, "净网行动"))
        a.preferences["rift"].set(True)
        a.changed()
        assert "裂隙" in a._speech[1]
        assert [w["t"] for w in a.active_schedule()["events"] if w["wave"]] == [
            228,
            606,
            1038,
        ]
        a.game_time = 330
        a.changed()
        assert "预计" in a._speech[1] and "～" in a._speech[2]
        a._end_game()
        a._start_game(engine.GameSnapshot(600, "往日神庙"))
        assert not a._loss.until
        a.toggle_section()
        adjusted = {e["base"]: e["t"] for e in a.active_schedule()["events"]}
        assert (adjusted[602], adjusted[662], adjusted[722]) == (644, 699, 744)
        a.adjust(0)
        assert not a._sections
        assert not {1217, 1248, 1279, 1295, 1325}.intersection(
            {e["base"] for e in a.active_schedule()["events"]}
        )
        # 这五批仅 A 线存在。确认分支后，出兵时刻保存在 base，显示时刻另含集结。
        a.map_var.set("往日神庙-A")
        a._on_map_selected()
        assert {1217, 1248, 1279, 1295, 1325}.issubset(
            {e["base"] for e in a.active_schedule()["events"]}
        )
        units = {}
        for i, (base, boss) in enumerate(battle.RESERVES.values()):
            units[base] = [(i, 0, 0), (9, 0, 0)]
            units[boss] = [(1, 0, 0), (0, 0, 0)]
        vals = battle.reserves(units, 0)
        assert list(vals.values()) == list(range(6)) and not battle.reserves(units, 1)
        a.apply_live(
            a._sync_token,
            live.Frame(600, None, cid="Fenix", prestige=2, lines={}, backups=vals),
        )
        assert [v.get() for v in a.cells.values()] == list("012345")
        a._toggle_collapsed()
        for page in range(6):
            a.page(page)
            root.update()
            print("page", page, root.winfo_height())
        print("v073 tests passed")
    finally:
        a.shutdown()


if __name__ == "__main__":
    run()
