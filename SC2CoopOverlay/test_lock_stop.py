"""天界封锁。只回放合成双人同步帧及 Tk 窗口，不读游戏、不开语音。"""

import ctypes
from dataclasses import replace
from unittest.mock import Mock

import clearance
import engine
import lock_stop
import main
from test_hierarch import tick
from test_switching import send
from test_vorazun import frame
from test_zhcn import choose

MAP = lock_stop.MAP


def at(f, t, left, **kw):
    return replace(f, t=t, eclipse=replace(f.eclipse, stop=left), **kw)


def fixtures(data, p=1, slot=1):
    comp = "暗影科技团" if p == 3 else "暗影袭扰"
    f = replace(frame(data, slot, p), comp=comp)
    return at(f, 1080, 0), at(f, 1110, 240)


def guards(data):
    before, after = fixtures(data)
    schedule = data.schedules[MAP]
    closed = clearance.Tracker()

    def run(*frames, now=0, alerted=(), lead=15):
        tr = lock_stop.Tracker()
        for f in frames:
            tr.observe(f, ("Vorazun", 1), data, max(now, f.t), lead, alerted, closed)
        return tr

    for f in (
        replace(after, slot=0),
        replace(after, lines=None),
        replace(after, cid="Fenix", ally="Vorazun"),
        replace(after, prestige=3),
        replace(after, comp="艾尔先锋"),
        replace(after, comp=None),
        replace(after, eclipse=None),
        replace(after, eclipse=replace(after.eclipse, stop_period=300)),
        at(after, 1110, 209),
        at(after, 1110, 224.3),
        at(after, 1110, None),
        at(after, 1110, 241),
        at(after, 1110, float("nan")),
        at(after, 1110, 0),
        at(after, 1116, 240),
    ):
        assert run(before, f).align(schedule) is schedule
    for title in (None, "帝国战斗群", "爆炸威胁", "族长之军", "未知"):
        assert not run(*(replace(f, comp=title) for f in (before, after))).extra
    for p in (0, 2):
        assert not run(*fixtures(data, p)).extra
    assert not run(after, at(after, 1140, 210)).extra
    assert not run(before, replace(after, t=1095, lines=None), after).extra
    assert not run(at(before, 210, 31.4375), at(after, 240, 1.4375)).extra
    assert not run(at(before, 1080, 30), at(after, 1110, 239)).extra
    assert run(before, after, after, at(after, 1140, 210)).extra[1140] == 41
    assert run(before, at(after, 1115, 240)).extra[1140] == 41
    assert run(before, after, now=1124.9375).extra[1140] == 41
    assert 1140 not in run(before, after, lead=30).extra
    for now in (1125, 1140, 1151):
        tr = run(before, after, now=now)
        assert 1140 not in tr.extra and tr.extra[1260] == 45
    for key in ("next", "active"):
        assert 1140 not in run(before, after, alerted={(MAP, 1140, key)}).extra
    closed.dismiss((MAP, 1140), schedule["events"])
    assert 1140 not in run(before, after).extra
    print("本人、威望、编队、缺帧、重复、首建、临界、已报和已清保护通过")


def event(app, base):
    return next(e for e in app.active_schedule()["events"] if e["base"] == base)


def windows(a):
    for slot in (0, 1):
        if a.collapsed:
            a._toggle_collapsed()
        a._start_game(engine.GameSnapshot(1080, MAP))
        try:
            before, after = fixtures(a.data, slot=slot)
            send(a, before)
            a.cast("main")
            assert event(a, 1140)["t"] == 1140
            choose(a, "Fenix", 2)
            send(a, after)
            assert a._live_owner == ("Vorazun", slot)
            assert event(a, 1020)["t"] == 1020
            e = event(a, 1140)
            assert e["t"] == 1181 and e["estimated"] and e["meta"] == "T5"
            assert "推算" in a.headline.cget("text"), a.headline.cget("text")
            assert a.wave_view().lanes == "左＋右" and a.wave_view().seconds == 71
            a._toggle_collapsed()
            a._play_alert.reset_mock()
            tick(a, 1125)
            tick(a, 1140)
            assert not a.wave_view().urgent
            tick(a, 1166)
            assert a.wave_view().seconds == 15 and a.wave_view().urgent
            send(a, at(after, 1170, 180))
            for t in (1181, 1181.1875, 1183.1875):
                tick(a, t)
                assert a.wave_view().active and a.wave_view().wave["base"] == 1140
                if t == 1181:
                    a.adjust("now")
                    assert event(a, 1140)["t"] == 1181, event(a, 1140)
                    a.adjust(5)
                    a.adjust(-5)
                    assert event(a, 1140)["t"] == 1181
            assert [
                x.args[0]
                for x in a._play_alert.call_args_list
                if x.args[0].startswith("red")
            ] == [
                "red_soon",
                "red_spawn",
            ]
            # 刚刚刷出与微调必须以屏幕显示值为准，人工接管后不再追加时停。
            tick(a, 1185)
            a.adjust("now")
            assert event(a, 1140)["t"] == 1185
            a.adjust(5)
            assert event(a, 1140)["t"] == 1190
            prior = event(a, 1500)["t"]
            send(a, at(after, 1350, 0))
            send(a, at(after, 1380, 240))
            assert event(a, 1500)["t"] == prior
            a.adjust(0)
            assert event(a, 1500)["t"] == 1500
        finally:
            a._end_game()
        assert a._lock_stop is None and MAP not in a.data.shifts
    print("双槽本人、手记、换看、推算标题、双路单次预警及出兵、手动接管通过")


def p3_and_reset(a):
    f, _ = fixtures(a.data, 3)
    a._start_game(engine.GameSnapshot(330, MAP))
    try:
        send(a, at(f, 330, 0))
        send(a, at(f, 360, 230.6875))
        assert event(a, 480)["t"] == 509
        assert event(a, 840)["t"] == 885
        tick(a, 870)
        assert (MAP, 840, "next") in a.alerted
        send(a, at(f, 870, 0))
        send(a, at(f, 900, 213.5625))
        assert event(a, 840)["t"] == 885
        assert event(a, 1020)["t"] == 1093
        token = a._sync_token
        auto_stop = a._lock_stop
        for title in ("湮灭快车", MAP):
            a.map_var.set(title)
            a._on_map_selected()
            assert a._lock_stop is auto_stop
            send(a, at(f, a.game_time + 30, 0))
            send(a, at(f, a.game_time + 30, 240))
            for row in a.active_schedule()["events"]:
                expected = 2 if title == "湮灭快车" and row["wave"] else 0
                assert row["t"] == row["base"] + expected
        a.map_var.set("自动识别")
        a._on_map_selected()
        assert a.current_map == MAP and event(a, 1020)["t"] == 1093
    finally:
        a._end_game()
    a._start_game(engine.GameSnapshot(330, MAP))
    try:
        send(a, at(f, 330, 0))
        a.game_time = 360
        a.apply_live(token, at(f, 360, 230.6875))
        assert event(a, 480)["t"] == 480
        a.adjust(5)
        send(a, at(f, 360, 230.6875))
        assert event(a, 480)["t"] == 485
    finally:
        a._end_game()
    print("P3、再次施放、迟到帧、切图、手选、开新局及过期令牌通过")


def main_test():
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test", "--no-hotkeys", "--no-save"])
    a.root.withdraw()
    a._play_alert = Mock()
    a.cfg.update(sound=False, voice=False, lead_seconds=15)
    try:
        guards(a.data)
        windows(a)
        p3_and_reset(a)
    finally:
        a.shutdown()


if __name__ == "__main__":
    main_test()
