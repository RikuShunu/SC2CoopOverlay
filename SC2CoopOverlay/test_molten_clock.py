"""只读本地时间表，使用无玩家信息的合成同步帧。"""

from copy import deepcopy
from struct import pack, pack_into

import clearance
import engine
import molten_clock as mc
import night_clock as nc
import wave_radar
import waveclock
from ai_clock import Sample


def synthetic(day=210, number=1, is_day=True, elapsed=None, bad=False):
    stage = nc.Sample(day, number, number - int(is_day), is_day)
    block = bytearray(512)
    symbols = bytearray()
    for pos, (name, value) in enumerate(
        (
            (b"gv_day_Duration_First", 210 * 4096),
            (b"gv_day_Duration", day * 4096),
            (b"gv_night_Duration", 240 * 4096),
            (b"gv_dayNumber", number),
            (b"gv_nightNumber", stage.night_number),
            (b"gv_dayORNight", int(not is_day)),
        )
    ):
        index = 16 + 4 * pos
        symbols.extend(pack("<BH", 1, len(name)) + name + pack("<II", index, 2))
        pack_into("<I", block, index, value)
    pos = 128
    for key in (
        b"gt_Init01LoadData_Func",
        b"gt_Init02Players_Func",
        b"gt_Init03LoadingComplete_Func",
        b"gt_AIAttackWavesNightTriggersClassic_Func",
        b"gt_AINormalInfestedAttacksNight2NEBarricade_Func",
    ):
        block[pos : pos + len(key)] = key
        pack_into("<II", block, pos + len(key) + 1, pos, 1)
        pos += len(key) + 9
    timers = bytearray()
    if elapsed:
        first = is_day and number == 1
        for index in (0, 1):
            duration = stage.duration - index * 40
            ticks = min(elapsed - (1 / 16 if first and index else 0), duration)
            wall = ticks + (1.5 if first and index else stage.end - stage.duration)
            flag = int(not (first and index)) * 2 + 65536 * int(ticks == duration)
            timers.extend(
                pack(
                    "<6I",
                    0x140003,
                    flag,
                    int(ticks * 4096),
                    duration * 4096,
                    int(wall * 4096),
                    0 if index and bad else 1,
                )
            )
    return bytes(symbols + pack("<I", len(block)) + block + timers)


def night():
    assert not nc.night_sample(b"")
    assert not nc.night_sample(synthetic(day=239))
    assert not nc.night_sample(synthetic(number=0, is_day=False))
    assert nc.night_sample(synthetic(elapsed=25, bad=True)).elapsed is None
    assert nc.night_sample(synthetic(elapsed=25)).elapsed == 25
    assert nc.night_sample(synthetic(elapsed=175)).elapsed == 175
    assert (
        nc.night_sample(synthetic(number=2, is_day=False, elapsed=220)).elapsed == 220
    )
    t = nc.Tracker()
    assert nc.night_phase(210) == (1, False, 450)
    assert nc.night_phase(450) == (2, True, 660)
    assert nc.night_phase(660, 240) == (2, True, 690)
    assert nc.night_phase(690, 240) == (2, False, 930)
    assert [v["t"] for v in nc.night_events(0, 240) if v["wave"]] == [870, 1350]
    assert [v["t"] for v in nc.night_events(0) if v["wave"]] == [840, 1290]
    assert nc.night_events(2510)[1]["t"] == 2655
    for stamp, day, num, elapsed in (
        (30, True, 1, 28.5625),
        (210, True, 1, 208.5625),
        (240, False, 1, 28.5625),
        (450, False, 1, 238.5625),
        (480, True, 2, 28.5625),
        (660, True, 2, 208.5625),
        (690, False, 2, 28.5625),
    ):
        sample = nc.night_sample(synthetic(210, num, day, elapsed))
        t.observe(stamp, sample)
        assert t.stamp == stamp and t.delay == 1.4375
        assert nc.night_phase(stamp, t)[:2] == (num, day)
    assert nc.night_phase(661.4374, t) == (2, True, 661.4375)
    assert nc.night_phase(661.4375, t) == (2, False, 901.4375)
    assert nc.night_events(690, t)[1]["t"] == 842
    assert not t.observe(690, None)
    assert not t.observe(700, nc.Sample(210, 1, 1, False))
    assert not t.observe(700, nc.Sample(240, 2, 2, False))
    assert not t.observe(710, nc.Sample(210, 2, 1, False))
    assert t.observe(720, nc.Sample(210, 2, 2, False, 38.5625))
    assert t.delay == 21.4375
    assert nc.night_events(720, t)[1]["t"] == 862
    assert nc.night_events(720, t)[1]["base"] == 840
    assert nc.night_phase(211, nc.Tracker()) == (1, False, 450)
    print("亡者之夜 首昼、后续两种白昼、双计时器、换夜、缺帧和暂停校验通过")


def schedules(tables):
    original = deepcopy(tables.schedules)
    c = clearance.Tracker()
    for name in mc.MAPS:
        source = tables.schedules[name]
        aligned = mc.align(name, source, 450)
        events = aligned["events"]
        active = [e for e in events if e["wave"]]
        assert all(
            e["estimate_only"] and e["estimated"] and e["ping_slack"] > 0
            for e in active
        )
        if name == mc.MOLTEN:
            assert [e["t"] for e in active] == [210, 360]
            assert not any(wave_radar.bearings(waveclock.lane(e)) for e in active)
            assert [e["window"] for e in events if e.get("window")] == [
                (450 + 180 * i, 630 + 180 * i) for i in range(6)
            ]
            assert "07:30" in aligned["advisory"][1]
            assert mc.align(name, source, 1850)["advisory"][0] == "持续进攻"
            assert not waveclock.select(events, 530, 15, c, name).wave
            assert not wave_radar.forecast(events, 895, 15, name, c)
            assert waveclock.select(events, 195, 15, c, name).urgent
            assert waveclock.select(events, 210, 15, c, name).gathering
        elif name == mc.ESCORT:
            assert [e["t"] for e in active] == [
                180,
                300,
                495,
                600,
                745,
                930,
                1118,
                1275,
                1508,
                1686,
            ]
            assert not waveclock.select(events, 830, 15, c, name).urgent
            assert not wave_radar.forecast(events, 830, 15, name, c)
            assert len([e for e in active if "采集点" in e["label"]]) == 5
        else:
            assert [e["t"] for e in active] == [390, 780, 1050, 1380, 1590, 1680, 1920]
            assert waveclock.select(events, 399, 15, c, name).gathering
            assert all(
                s.candidate for s in wave_radar.forecast(events, 380, 15, name, c)
            )
    assert tables.schedules == original
    tables.shift(mc.MOLTEN, -5)
    adjusted = mc.align(mc.MOLTEN, tables.schedules[mc.MOLTEN], 490)
    assert adjusted["events"][0]["t"] == 205
    assert adjusted["events"][2]["window"] == (445, 625)
    tables.reset()
    assert tables.schedules == original
    assert mc.align("天界封锁", original["天界封锁"], 500) is original["天界封锁"]
    print("熔火随机时段、采集首批、矿工预警、雷达保持未知、手调和切图通过")


def test_miners():
    tables = engine.Tables()
    original = deepcopy(tables.schedules)
    source = tables.schedules[mc.MINERS]
    tr = mc.Tracker()
    c = clearance.Tracker()

    def rows(now):
        return mc.align(mc.MINERS, source, now, tr)["events"]

    def by_base(now):
        return {e["base"]: e["t"] for e in rows(now)}

    def view(now):
        return waveclock.select(rows(now), now, 15, c, mc.MINERS)

    assert rows(0) == mc.align(mc.MINERS, source, 0)["events"]
    tr.observe(Sample(300, 298.5625))
    assert by_base(300)[225] == 227 and by_base(300)[390] == 392
    assert tr.pending(390) and not tr.pending(480)
    assert view(377).seconds == 15 and view(377).urgent
    # 临近第一波时停。已触发的发船提示不回拨，未到的发令跟随实测经过时间。
    tr.observe(Sample(390, 378.5625))
    assert by_base(390)[225] == 227 and by_base(390)[390] == 402
    tr.observe(Sample(400, 378.5625))
    assert view(400).seconds == 12 and not view(400).active
    tr.observe(Sample(411.5, 390))
    assert not tr.pending(390) and view(411.5).active and view(411.5).gathering
    c.dismiss((mc.MINERS, view(411.5).wave["t"]), rows(411.5))
    assert view(412).wave["base"] == 780
    before = by_base(412)
    for bad in (
        None,
        Sample(400, 378.5625),
        Sample(411.5, 389),
        Sample(440, 430),
        Sample(441, 389),
        Sample(445.2, 390),
    ):
        tr.observe(bad)
        assert by_base(445) == before
    # 丢帧后恢复。不把时停重复加到已确认的旧波。
    tr.observe(Sample(750, 708.4375))
    assert by_base(750)[390] == before[390]
    assert by_base(750)[720] == 762
    assert by_base(750)[780] == 822
    assert [e["t"] for e in rows(750) if e["wave"]][1:] == [
        822,
        1092,
        1422,
        1632,
        1722,
        1962,
    ]
    assert view(807).seconds == 15 and view(807).urgent
    assert not wave_radar.forecast(rows(750), 760, 15, mc.MINERS, c)
    # 手调量只叠加一次，原表、未知项、重开的对局及其它图不受影响。
    shifted = dict(source, events=[dict(e, t=e["t"] + 5) for e in source["events"]])
    updated = mc.align(mc.MINERS, shifted, 750, tr)["events"]
    assert {e["base"]: e["t"] for e in updated} == {
        k: v + 5 for k, v in by_base(750).items()
    }
    assert mc.align(mc.MINERS, source, 750, mc.Tracker()) == mc.align(
        mc.MINERS, source, 750
    )
    custom = {"events": [{"base": 500, "t": 505, "wave": False}]}
    assert mc.align(mc.MINERS, custom, 750, tr) == custom
    for name in (mc.ESCORT, mc.MOLTEN):
        s = tables.schedules[name]
        assert mc.align(name, s, 750, tr) == mc.align(name, s, 750)
    assert tables.schedules == original
    print("营救矿工 双次停表、缺帧、清场、手调和跨图隔离通过")


if __name__ == "__main__":
    night()
    schedules(engine.Tables())
    test_miners()
