"""用最小的合成字段核对神庙分支、地面集结、显示、提示及清场。"""

import ctypes
from struct import pack, pack_into
from unittest.mock import patch

import clearance
import engine
import live
import main
import petview
import temple
import temple_clock as tc
import ui
import waveclock
from test_hierarch import labels, tick
from test_zhcn import choose


def blob(branch="A", side=2, late=1, both=False, enabled=1):
    b = bytearray(280)
    pack_into("<B4IB", b, 8, enabled, 90, side, late, 1, 0)
    pack_into("<4I", b, 32, 1, 30 * 4096, 1, 1)
    head = 80
    for pos in (0, 27):
        b[head + pos : head + pos + 19] = b"ShakurasTempleLife\0"
    for pos, x in ((19, 0), (46, 27), (55, 54), (65, 63), (75, 73)):
        pack_into("<I", b, head + pos, head + x)
    pack_into("<I2s", b, head + 59, 90 if branch == "A" or both else 0, b"A\0")
    pack_into("<I2s", b, head + 69, 90 if branch == "B" or both else 0, b"B\0")
    b[head + 83 : head + 110] = b"gt_Init08Difficulties_Func\0"
    stream = pack("<I", len(b)) + bytes(b)
    for pos, key in (
        (8, "gv_attackPatternSet"),
        (9, "gv_attackWavePattern"),
        (13, "gv_waveB_09mins_Branch"),
        (17, "gv_waveB_18mins_Branch"),
        (21, "gv_persistentAttackLevel"),
        (25, "gv_firstAttackWave"),
        (32, "auto_gf_SendAttackgatherfor_lp_attackVector"),
        (36, "auto_gf_SendAttackgatherfor_lp_gatherFor"),
    ):
        stream += pack("<BH", 1, len(key)) + key.encode() + pack("<II", pos, 2)
    return stream


def verify(tables):
    a, b = tc.pattern(blob()), tc.pattern(blob("B"))
    assert a.branch == "往日神庙-A" and b.branch == "往日神庙-B"
    for x in (
        b"",
        blob()[:-6],
        blob() + blob(),
        blob(both=True),
        blob(enabled=0),
        blob(side=0),
        blob(late=4),
        blob().replace(b"Shakuras", b"BadNames"),
    ):
        assert tc.pattern(x) is None

    def schedule(pattern):
        src = tables.schedules[pattern.branch]
        events = tc.align(src, pattern)["events"]
        assert [e["t"] for e in events] == sorted(e["t"] for e in events)
        assert all("spawn" not in e for e in src["events"])
        for e in src["events"]:
            # 旧表把右上空运和直接空投都按出生秒处理。地图仅为空投直接发提示。
            if e["wave"] and "空投" in e["label"]:
                assert e in events
        return {e["base"]: e for e in events if e["wave"]}

    A, B = schedule(a), schedule(b)
    for sig in (a, b):
        events = tc.align(tables.schedules[sig.branch], sig, {1412: 20, 1422: 10})["events"]
        c = clearance.Tracker()
        def view(t, events=events, c=c, sig=sig):
            return waveclock.select(events, t, 15, c, sig.branch)
        if sig == a:
            assert "右上" in view(1219).header and "左下" in view(1219).header
            assert "右上" not in view(1221).header
            c.dismiss((sig.branch, 1217))
            assert "右上" not in view(1219).header
        else:
            assert "右上" not in view(1222).header
            assert "左下" in view(1224).header and "右上15秒" in view(1224).header
            assert "已出" not in view(1224).header
            c.dismiss((sig.branch, 1224))
            assert view(1224).header == "15秒 · 右上"
            assert view(1239).wave["base"] == 1222
            assert view(1239).following["base"] == 1242
        for t in (1419, 1433, 1434, 1436):
            v = view(t)
            assert v.wave["base"] == 1412 and v.lanes == "左上＋右下"
            assert not v.following and v.active == (t >= 1434)
    assert [A[n]["t"] for n in (182, 257, 362, 542, 722, 1082, 1097, 1482)] == [
        199,
        289,
        384,
        559,
        744,
        1104,
        1129,
        1499,
    ]
    assert B[182]["t"] == 194 and B[252]["t"] == 284
    assert waveclock.lane(A[542]) == "左上＋右下"
    assert waveclock.lane(A[1482]) == "左上＋左下＋右下"
    assert "预计红点" in petview.direction(A[257])[2]
    assert tc.last_gather(tables.schedules[a.branch]["events"], a, 270) == (257, 30)
    assert tc.last_gather(tables.schedules[a.branch]["events"], a, 300) is None
    for i in (1, 2):
        for j in (1, 2):
            waves = schedule(tc.pattern(blob("B", i, j)))
            left, right = [waveclock.lane(waves[n]) for n in (542, 662)]
            assert (left, right) == (("左上", "右下") if i == 1 else ("右下", "左上"))
            north, south = [waveclock.lane(waves[n]) for n in (1082, 1097)]
            assert (north, south) == (("左上", "右下") if j == 1 else ("左下", "左下"))
    c = clearance.Tracker()
    for t, v in [(660, 1), (690, 9), (720, 0)]:
        c.observe("A", t, {"enemy": (v, 10)})
    assert c.active("A", A[662], 690)
    assert not c.active("A", A[662], 720)
    # 重复帧和倒序帧不能挤掉出兵前基线。累计数虽高于基线，但低于
    # 集结期峰值时暂不报清场，仍遵守 40 秒显示上限。
    for peak, still_active in ((12, True), (18, False)):
        c = clearance.Tracker()
        c.observe("A", 660, {"enemy": (1, 10)})
        for _ in range(6):
            c.observe("A", 690, {"enemy": (9, 18)})
        c.observe("A", 660, {"enemy": (0, 0)})
        c.observe("A", 720, {"enemy": (0, peak)})
        assert c.active("A", A[662], 720) is still_active
        assert not c.active("A", A[662], 724)
    assert temple.segment(681) == (602, 662) and temple.segment(682) is None
    for name, waves in ((a.branch, A), (b.branch, B)):
        for start, group in temple.SEGMENTS:
            for offset in (-5, 0, 5):
                events = [
                    dict(waves[n], t=waves[n]["t"] + 20 + offset) for n in group
                ]
                end = events[-1]["t"]
                assert temple.segment(start + offset - 1, events, offset) is None
                assert temple.segment(start + offset, events, offset) == group
                assert temple.segment(end - 1, events, offset) == group, (name, group)
                assert temple.segment(end, events, offset) is None
    print(
        "Temple A/B, both random routes, split pushes, same peak, no stale guidance OK"
    )


def script_clock(app):
    # 仅使用同版地图中核对过的脚本参数，老关键帧缺少种族则不臆测混编等待。
    for branch, air in (("往日神庙-A", {902: 3, 922: 5, 1157: 20}),
                        ("往日神庙-B", {997: 3, 1017: 5, 1157: 20, 1222: 15, 1242: 10})):
        sig = tc.Pattern(branch, 1, 1, 4, 20)
        source = app.data.schedules[branch]
        assert tc.last_gather(source["events"], sig, 1170) is None
        for race, extra in (("", 0), ("星灵", 2), ("人类", 4), ("异虫", 4)):
            aligned = tc.align(source, sig, race=race)
            rows = {e["base"]: e for e in aligned["events"] if e["wave"]}
            for b, wait in air.items():
                assert rows[b]["t"] == b + extra + wait + 2
                assert rows[b]["spawn"] == b and rows[b]["gather"] == wait
            for e in source["events"]:
                if e["wave"] and "空投" in e["label"]:
                    assert e == rows[e["base"]] and "gather" not in e
            for b, tiers in ((602, {"T4", "T2"}), (1352, {"T4", "T6"}),
                             (1482, {"T5", "T6", "T7"})):
                assert set(waveclock.wave_tiers(rows[b])) == tiers
            assert waveclock.lane(rows[1482]) == "左上＋左下＋右下"
            assert rows[1482]["t"] == 1499 + extra
            assert all("entry" not in e for e in source["events"])

    def feed(t, comp, branch="往日神庙-A"):
        app.game_time = t
        sig = tc.Pattern(branch, 1, 1, 4, 20)
        app.apply_live(app._sync_token, live.Frame(t, comp, temple_signal=sig))

    app._start_game(engine.GameSnapshot(30, "往日神庙"))
    if not app.collapsed:
        app._toggle_collapsed()
    feed(30, "袭扰炮击")
    assert app._temple.race == "星灵"
    tick(app, 1170)
    assert app.wave_view().wave["t"] == 1181 and app._dial_text == "00:11"
    tick(app, 1200)
    assert app.wave_view().wave["base"] == 1157
    with patch.object(app, "_play_alert") as play:
        for t in (1485, 1486, 1499, 1500, 1501, 1501, 1504, 1506):
            tick(app, t)
            v = app.wave_view()
            assert v.wave["base"] == 1482 and v.lanes == "左上＋左下＋右下"
            assert v.active == (t >= 1501)
            assert v.gathering == (1501 <= t < 1506)
            if t == 1500:
                assert app._dial_text == "00:01"
            if v.gathering:
                assert "已出" not in v.header and "预计" in v.header
                assert "已出" not in labels(app, "speech_text")[0]
                assert "25:01～25:06" in app.subline.cget("text")
        assert [(c.args[0], c.args[1]["base"]) for c in play.call_args_list] == [
            ("red_soon", 1482), ("red_spawn", 1482)
        ]
    app._end_game()
    assert not app._temple.race

    app._start_game(engine.GameSnapshot(30, "往日神庙"))
    feed(30, None)
    tick(app, 199)
    feed(200, "突击团")
    assert app.wave_view().wave["t"] == 199
    assert app.wave_view().upcoming["t"] == 293
    feed(210, "袭扰炮击")
    assert app._temple.race == "人类"
    app._end_game()

    app._start_game(engine.GameSnapshot(30, "往日神庙"))
    feed(30, None)
    feed(195, "袭扰炮击")
    tick(app, 196)
    assert app.wave_view().wave["t"] == 201
    app.adjust("now")
    assert app.wave_view().wave["t"] == 196
    app.adjust(0)
    assert app.wave_view().wave["t"] == 201
    app._end_game()
    print("Temple script timing, race samples, 3 directions, real late-wave anchors and one alert OK")


def display(app):
    choose(app, "Kerrigan", 3)
    app._start_game(engine.GameSnapshot(30, "往日神庙"))
    if not app.collapsed:
        app._toggle_collapsed()

    def feed(t, branch="A"):
        app.game_time = t
        f = live.read_frame(blob(branch), set(), app.data, t)
        app.apply_live(app._sync_token, f)

    feed(30)
    assert app._temple.signal and app.current_map == "往日神庙-A"
    feed(270)
    assert app._temple.confirmed[257] == 30
    tick(app, 270)
    assert app._dial_text == "00:19" and not app.wave_view().urgent
    tick(app, 274)
    assert app._dial_text == "00:15" and app.wave_view().urgent
    tick(app, 289)
    assert app._dial_text == "+00:00"
    feed(330, "B")
    assert app.current_map == "往日神庙-A"
    app._toggle_branch()
    feed(360)
    assert app.current_map == "往日神庙-B" and app.manual_map
    # B 线手动推迟一段，换回 A 线后不阻断同一段的自动确认。
    tick(app, 600)
    app.toggle_section()
    app._toggle_branch()
    app.game_time = 610
    signal = tc.Pattern("往日神庙-A", 2, 1, 2, 30)
    app.apply_live(app._sync_token, live.Frame(610, None, temple_signal=signal))
    assert app._temple.confirmed[602] == 30
    app.toggle_section()
    app.game_time = 670
    app.apply_live(app._sync_token, live.Frame(670, None, temple_signal=signal))
    assert 662 not in app._temple.confirmed
    # A 线本段已结束。下一段的 797 秒波次仍能从 819 校正到 829。
    tick(app, 804)
    assert app.wave_view().urgent and app.wave_view().wave["t"] == 819
    feed(810)
    assert app._temple.confirmed[797] == 30
    assert (app.current_map, 797, "next") not in app.alerted
    tick(app, 814)
    assert app.wave_view().wave["t"] == 829 and app._dial_text == "00:15"
    assert (app.current_map, 797, "next") in app.alerted
    app._temple.confirmed.update({1412: 20, 1422: 10})
    with patch.object(app, "_play_alert") as play:
        for t in (1418, 1419, 1421, 1421, 1434, 1435):
            tick(app, t)
            if t >= 1419:
                assert "左上＋右下" in app._speech[1]
                assert "左上＋右下" in app.headline.cget("text")
        assert [call.args[0] for call in play.call_args_list] == ["red_soon", "red_spawn"]
    app._end_game()
    assert not app._temple.signal and not app._temple.confirmed
    app._start_game(engine.GameSnapshot(30, "往日神庙"))
    feed(30)
    tick(app, 600)
    app.toggle_section()
    app.adjust(5)
    tick(app, 708)
    assert app.current_section() in app._sections
    assert app.wave_view().wave["t"] == 709
    app.toggle_section()
    assert not app._sections
    app._end_game()
    app._start_game(engine.GameSnapshot(30, "往日神庙"))
    feed(30)
    for t, peak in ((660, 1), (690, 7)):
        app._clearance.observe(app.current_map, t, {"enemy": (1, peak)})
    tick(app, 690)
    assert not app.wave_view().active
    app.adjust(5)
    assert not app.wave_view().active and not app.wave_view().urgent
    assert app.wave_view().wave["t"] == 749
    assert (app.current_map, 662, "active") not in app.alerted
    app._end_game()
    app._start_game(engine.GameSnapshot(30, "往日神庙"))
    feed(30, "B")
    assert app.current_map == "往日神庙-B"
    tick(app, 540)
    assert app.wave_view().wave["t"] == 554
    app.adjust(5)
    assert app.wave_view().wave["t"] == 559
    app.adjust(0)
    assert app.wave_view().wave["t"] == 554
    app._end_game()
    app._start_game(engine.GameSnapshot(230, "净网行动"))
    app.adjust("now")
    assert app.data.shifts["净网行动"] == 2
    for t in (591, 1023):
        tick(app, t)
        app.adjust("now")
        assert app.data.shifts["净网行动"] == 2
        assert "没有固定红点" in app.shift_info.cget("text")
    app._end_game()
    print("Temple auto switch, warning rearm, per-section offsets, fixed waves and reset OK")


def closed_waves(app):
    def start():
        app._start_game(engine.GameSnapshot(30, "往日神庙"))
        if not app.collapsed:
            app._toggle_collapsed()
        sig = tc.Pattern("往日神庙-A", 1, 1, 2, 15)
        app.apply_live(app._sync_token, live.Frame(30, None, temple_signal=sig))

    def next_only(base, target):
        view = app.wave_view()
        assert view.wave["base"] == base and view.wave["t"] == target
        assert view.upcoming == view.wave and not view.active and not view.urgent
        assert app._speech[0] != "red"

    # 收起后校时把同一波移回未来。旧的 624 秒既不能重新报警，也不能挤掉下一波。
    for t in (628, 628.9375, 629):
        start()
        tick(app, t)
        app.dismiss_guidance()
        choose(app, "Raynor", 2)
        with patch.object(app, "_play_alert") as play:
            app.adjust(5)
            next_only(662, 689)
            assert not any(c.cget("text") == "10:29" for _, c, _ in app.lines)
            tick(app, 629)
            next_only(662, 689)
            play.assert_not_called()
            tick(app, 674)
            tick(app, 689)
            assert [(c.args[0], c.args[1]["base"]) for c in play.call_args_list] == [
                ("red_soon", 662), ("red_spawn", 662)
            ]
        app._end_game()

    for normal in (False, True):
        start()
        with patch.object(app, "_play_alert") as play:
            for t, peak in ((600, 1), (630, 9)):
                if normal and t == 630:
                    tick(app, 609)
                    tick(app, 624)
                app.game_time = t
                app.apply_live(app._sync_token, live.Frame(
                    t, None, hostile={(2, "Zergling"): (1, peak)}
                ))
            next_only(662, 684)
            app.toggle_section()
            next_only(662, 704)
            tick(app, 644)
            next_only(662, 704)
            recorded = [c.args[0] for c in play.call_args_list]
            assert recorded == (["red_soon", "red_spawn"] if normal else [])
        app._end_game()

    start()
    tick(app, 630)
    for cid in ("Artanis", "Swann"):
        choose(app, cid, 3)
        assert app.wave_view().active
        app.dismiss_guidance()
        app._toggle_branch()
    next_only(662, 684)
    app._end_game()

    # 1217 空投和 1219 地面先后接管，同一场交战收起后微调不翻回空投。
    start()
    tick(app, 1217)
    assert app.wave_view().upcoming["t"] == 1219
    tick(app, 1223)
    app.dismiss_guidance()
    app.adjust(5)
    next_only(1248, 1253)
    app._end_game()

    # 同秒两路一起收起，之后分开校时也不能重现任一路。没有清过的另一波不受牵连。
    start()
    app._temple.confirmed.update({1412: 20, 1422: 10})
    tick(app, 1438)
    assert app.wave_view().lanes == "左上＋右下"
    app.dismiss_guidance()
    app._temple.confirmed[1422] = 20
    tick(app, 1439)
    next_only(1482, 1499)
    app._end_game()

    for name, first, second in (("天界封锁", 240, 480), ("虚空降临", 180, 300)):
        app._start_game(engine.GameSnapshot(first + 4, name))
        assert app.wave_view().active and app.wave_view().upcoming["t"] == second
        app.dismiss_guidance()
        app.adjust(5)
        next_only(second, second + 5)
        app._end_game()
        app._start_game(engine.GameSnapshot(first, name))
        assert app.wave_view().active and app.wave_view().urgent
        app._end_game()
    print("Manual and automatic closure, renewed warnings, simultaneous lanes and other maps OK")


def joined_risks(app):
    # 旧世机械团 T5 有坦克但没有怨灵，T3 有怨灵。同一秒要同时提醒散开与反隐。
    comp = next(c for c in app.data.comps if c["zh"] == "旧世机械团")

    def start(together):
        app._start_game(engine.GameSnapshot(30, "往日神庙"))
        if not app.collapsed:
            app._toggle_collapsed()
        choose(app, "Dehaka", 2)
        sig = tc.Pattern("往日神庙-A", 1, 1, 2, 15)
        app.apply_live(app._sync_token, live.Frame(30, None, temple_signal=sig))
        if together:
            app._temple.confirmed.update({1412: 20, 1422: 10})
        app.comp_var.set(engine.pretty_comp_name(comp))
        app._on_combo_changed()

    start(True)
    with patch.object(app, "_voice_enabled", return_value=True), patch.object(
        app._speaker, "play"
    ) as play:
        for t in (1419, 1434):
            tick(app, t)
            assert "左上＋右下" in labels(app, "speech_text")[0]
            assert "隐形·带反隐" in labels(app, "speech_text")[1]
            assert "隐形" in app.subline.cget("text") and "隐形" in app._message
            assert "反隐" in app.counter.cget("text")
            detail = app.prediction.cget("text")
            assert "T5＋T3" in detail and detail.count("怨灵战机") == 1
            assert app.wave_view().wave["base"] == 1412
        assert [c.args for c in play.call_args_list] == [
            ("red_soon", "kw_both"), ("red_spawn", "kw_both")
        ]
    assert all("same_time" not in e for e in app.active_schedule()["events"])
    app._end_game()

    start(False)
    with patch.object(app, "_voice_enabled", return_value=True), patch.object(
        app._speaker, "play"
    ) as play:
        for t in (1414, 1424, 1429, 1433, 1439):
            tick(app, t)
            assert ("隐形" in labels(app, "speech_text")[1]) == (t >= 1433)
        assert [c.args for c in play.call_args_list] == [
            ("red_soon", "kw_spread"), ("red_soon", "kw_stealth"),
            ("red_spawn", "kw_spread"), ("red_spawn", "kw_stealth"),
        ]
    app._end_game()

    # 同秒两路仍是后续波次时，额外预警也必须使用同一份候选。
    start(True)
    pair = [e for e in app.active_schedule()["events"] if e["t"] == 1434 and e["wave"]]
    other = dict(pair[0], t=1427, base=1405)
    with patch.object(app, "active_schedule", return_value={"events": [other, *pair]}), \
            patch.object(app, "_voice_enabled", return_value=True), \
            patch.object(app._speaker, "play") as play:
        tick(app, 1412)
        tick(app, 1419)
        assert [c.args for c in play.call_args_list] == [
            ("red_soon", "kw_spread"), ("red_soon", "kw_both")
        ]
        assert not ui.threats(app, app.wave_view().wave, comp)
        assert ui.threats(app, app.wave_view().following, comp) == ["怨灵战机"]
    app._end_game()
    print("Same-time routes, actual Tk detection text, voice and split-wave isolation OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test", "--no-save", "--no-hotkeys"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        verify(a.data)
        script_clock(a)
        display(a)
        closed_waves(a)
        joined_risks(a)
    finally:
        a.shutdown()
