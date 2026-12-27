"""复现短暂断线的错序、校准期间确认本人、无效时间及技能读数。"""

from dataclasses import replace
from itertools import permutations
import ctypes
import main, engine, live
from test_mengsk import frame
from test_tychus_ui import begin
from test_hierarch import labels, tick


def reconnect(a):
    for slot in (0, 1):
        begin(a, 300, "克哈裂痕")
        try:
            current = frame(a.data, slot, 2, 300, energy=48, charged=3)
            a.apply_live(a._sync_token, current)
            assert a._live_owner == ("Mengsk", slot)
            a._handle_snapshot(None, "未连接")
            a.apply_live(
                a._sync_token, frame(a.data, slot, 2, 360, energy=12, charged=1)
            )
            a.apply_live(
                a._sync_token, frame(a.data, slot, 2, 330, energy=100, charged=4)
            )
            assert a.game_time == 300 and a._live_time == 300
            a._handle_snapshot(engine.GameSnapshot(360), "已连接")
            tick(a, 360)
            assert a._live_time == 360, a._live_time
            assert labels(a, "imperial_energy_text") == ("12",)
            assert a._empire_view.reading.draft.amount == 1
            for t in (
                None,
                "",
                "375",
                True,
                -100.0,
                float("nan"),
                float("inf"),
                10**500,
            ):
                a.apply_live(a._sync_token, replace(current, t=t))
                assert a._live_time == 360 and a._calibration.interrupted is None
            count = 0
            for order in permutations((365, 382, 399, 420)):
                for t in order:
                    assert a._calibration.defer(replace(current, t=t), 360, True)
                assert a._calibration.pop(420).t == 420
                assert a._calibration.pop(420) is None
                count += 1
            assert count == 24
        finally:
            a._end_game()


def pin(a):
    for slot in (0, 1):
        for cid in ("Mengsk", "Stetmann"):
            begin(a, 295, "克哈裂痕")
            try:
                good = frame(a.data, slot, 1, 300, energy=50)
                a._handle_snapshot(None, "无响应")
                wrong = live.Frame(
                    330,
                    None,
                    cid=cid,
                    slot=1 - slot if cid == "Mengsk" else slot,
                    prestige=1,
                    lines={},
                )
                a.apply_live(a._sync_token, wrong)
                a.apply_live(a._sync_token, good)
                assert a._calibration.pending and a._calibration.interrupted
                a.apply_live(a._sync_token, replace(good, t=270))
                assert a._live_owner == ("Mengsk", slot)
                a._handle_snapshot(engine.GameSnapshot(330), "已连接")
                assert a._live_time == 300, a._live_time
                assert a._emperor.sample == good.empire
            finally:
                a._end_game()


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test", "--no-hotkeys", "--no-save"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False, auto_commander=True, auto_upgrades=True)
    try:
        reconnect(a)
        pin(a)
        print(
            "UI reconnection: stale data never displaces fresh, 48 permutations, invalid times and slot lock OK"
        )
    finally:
        a.shutdown()
