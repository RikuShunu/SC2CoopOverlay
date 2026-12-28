"""运行 py -3.11 tests074.py。只用合成机体数据，无需星际 2 或真实录像。"""

import ctypes
from types import SimpleNamespace
import main, engine, live, battle, ui, fenixstrip, petview, waveclock, clearance, danger
from unittest.mock import patch


def check():
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    try:
        d = a.data

        def view(t, k="往日神庙-B"):
            return waveclock.select(
                d.schedules[k]["events"], t, 15, clearance.Tracker(), k
            )

        assert view(645, "天界封锁").header == "15秒 · 左＋右"
        assert view(527).header == "15秒 · 左上或右下"
        assert view(587).header == "15秒 · 左上＋右下"
        assert view(647).header == "15秒 · 左上或右下"
        assert view(1407).header == "左上5秒 · 右下15秒"
        assert view(1412).header == "左上已出 · 右下10秒"
        assert view(1417).header == "5秒 · 右下"
        assert view(1470).header == "12秒 · 左上＋左下＋右下"
        a.cfg.update(sound=False)
        a._start_game(engine.GameSnapshot(0, "往日神庙-B"))
        a.game_time = 600
        nums = [0, 3, 12, 5, 100, None]
        vals = {k: v for k, v in zip(battle.RESERVES, nums) if v != None}
        a.apply_live(
            a._sync_token,
            live.Frame(600, None, cid="Fenix", prestige=2, lines={}, backups=vals),
        )
        a._toggle_collapsed()
        assert not petview.layout({}, 1, 1920, 1080).strip
        a.cfg["persistent_bubble"] = False
        for zoom, part in [
            (50, 100),
            (50, 50),
            (100, 100),
            (100, 50),
            (200, 200),
            (130, 115),
        ]:
            a.cfg.update(pet_zoom=zoom, pet_actor=part, pet_gauge=part, pet_bubble=part)
            a.changed()
            lay = a.pet_layout()
            icons = a.pet.find_withtag("reserve_icon")
            texts = a.pet.find_withtag("reserve_text")
            assert len(icons) == len(texts) == 6
            assert len({a.pet.itemcget(tag, "image") for tag in icons}) == 6
            assert [a.pet.itemcget(tag, "text") for tag in texts] == [
                "0",
                "3",
                "12",
                "5",
                "100",
                "—",
            ]
            for i, tag in enumerate(icons):
                for item in [tag, texts[i]]:
                    x, y, r, b = a.pet.bbox(item)
                    assert (
                        0 <= x < r <= lay.w and lay.h - lay.strip <= y < b <= lay.h
                    ), (lay, i, x, y, r, b)
                    assert fenixstrip.index(lay, (x + r) / 2, (y + b) / 2) == i
                assert a.pet.bbox(tag)[2] <= a.pet.bbox(texts[i])[0] + 1, (lay, i)
        a.task_inputs["Fenix", "航母"] = "4"
        a.changed()
        assert fenixstrip.counts(a)[-1] == 4
        # 第 1412、1422 秒下令的两路都要先集结 15 + 2 秒。
        a.game_time = 1424
        a.changed()
        assert a._dial_text == "00:05" and a._speech[1] == view(1407).header
        a.game_time = 1429
        a.changed()
        assert a._dial_text == "+00:00" and a._speech[1] == "左上预计 · 右下10秒"
        assert a._pet_event == a.current_wave_event
        for comp in d.comps:
            for tier in range(1, 8):
                e = dict(meta=f"T{tier}", wave=True, t=950)
                names = ui.pool(a, e, comp)[0]
                assert ("埋地" in a.risk(e, comp).warning) == bool(
                    set(names) & {"SwarmHostMP", "LurkerMP"}
                )
        assert {k for k, v in ui.RISK.items() if "潜地" in v} == {
            "SwarmHostMP",
            "LurkerMP",
        }
        report = danger.evaluate(
            a.stats,
            "Fenix",
            [],
            "地面主力",
            2,
            ["Infestor", "WidowMine"],
            e,
            ["Infestor", "WidowMine"],
            False,
        )
        assert not report.detection and "感染者" in report.short()
        assert not a.can_unlock()
        a._set_locked(True)
        assert not a.locked
        print(
            "v074 overlap, 6 mini icons, tracking, scale, 133 detection cases and lock fallback OK"
        )
    finally:
        a.shutdown()


if __name__ == "__main__":
    check()
