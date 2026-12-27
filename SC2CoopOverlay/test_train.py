"""列车独立于红点、战损和血盾。验证列车提醒窗口、校正、状态重开和挂件。"""
from types import SimpleNamespace
from unittest.mock import patch

import engine
import live
import main
import train_clock as tc
import wave_radar
from test_zhcn import choose


def check():
    data = engine.Tables()
    schedule = data.schedules[tc.MAP]
    events = schedule["events"]
    routes = [(e["base"], e["train"]) for e in events if e.get("train")]
    assert routes == [(300, "upper"), (480, "middle"), (660, "upper"), (720, "bonus"),
                      (840, "pair"), (1020, "middle"), (1200, "pair"), (1260, "bonus"),
                      (1380, "middle"), (1500, "extra")]
    timetable = tc.Timetable()
    calls = []
    for due, route in routes:
        assert not tc.upcoming(events, due-15.01)
        early = tc.upcoming(events, due-15)
        assert early.route == route and early.seconds == 15
        assert "预计" in early.bubble[2]
        assert not wave_radar.forecast(events, due-15, 15, tc.MAP, None)
        timetable.report(early, lambda name: False)
        assert due not in timetable.reported
        for now in (due-14.1, due-5, due-.2, due, due+3.99):
            d = tc.upcoming(events, now)
            assert d.seconds == max(0, int(due-now+.999))
            timetable.report(d, calls.append)
        assert calls[-1] == "train_" + route
        assert not tc.upcoming(events, due+4)
    assert len(calls) == len(routes)
    # 不补播已经发车的短句，不把红点或其他事件当列车。
    tc.Timetable().report(tc.upcoming(events, 300), calls.append)
    assert len(calls) == len(routes)
    assert not tc.upcoming([dict(t=90, wave=True, train="pair")], 85)
    assert not tc.upcoming([dict(t=90, wave=False, train="unknown")], 85)

    def stamp(t, left, p=1, slot=0):
        return live.Frame(t, None, cid="Vorazun", slot=slot, lines={}, prestige=p,
                          eclipse=SimpleNamespace(p=p, stop_period=240, stop=left))

    owner = ("Vorazun", 0)
    for valid, previous, current in (
        (True, stamp(780, 0), stamp(810, 230.0625)),
        (True, stamp(780, 0, 3), stamp(810, 230, 3)),
        (False, stamp(780, 0), stamp(810, 0)),
        (False, stamp(750, 0), stamp(810, 230)),
        (False, stamp(780, 0), stamp(810, 230, slot=1)),
        (False, stamp(780, 0), stamp(810, 230, 3)),
        (False, stamp(780, 0, 2), stamp(810, 230, 2)),
        (False, stamp(780, 15), stamp(810, 215)),
        (False, stamp(780, 0), stamp(810, 255)),
    ):
        tab = tc.Timetable()
        for f in (previous, current, current):
            tab.observe(f, owner, data, f.t)
        assert bool(tab.delays) == valid
        aligned = tab.align(schedule)
        assert all(e["t"] == e["base"] + (
            20 if valid and e["base"] >= 840 and e.get("train") else 0
        ) for e in aligned["events"])
        assert all(e["t"] == e["base"] for e in events)
    tab = tc.Timetable()
    for f in (stamp(780, 0), stamp(810, 230), stamp(840, 200), stamp(1030, 10), stamp(1060, 220)):
        tab.observe(f, owner, data, f.t)
    assert tab.delays[840] == 20 and tab.delays[1200] == 40
    # 一经播报、进入十五秒窗口或手动校时，不再挪动这班列车。
    for kind in ("reported", "close", "manual"):
        tab = tc.Timetable()
        if kind == "reported":
            tab.reported.add(840)
        if kind == "manual":
            data.shift(tc.MAP, 12)
        for frame in (stamp(780, 0), stamp(810, 230)):
            tab.observe(frame, owner, data, 825 if kind == "close" else frame.t)
        assert 840 not in tab.delays
        if kind == "manual":
            assert not tab.delays
        data.reset()


def display(a):
    a._start_game(engine.GameSnapshot(824.9, tc.MAP))
    a.cfg.update(sound=False, voice=False, suggest_first=False, train_alerts=True)
    if not a.collapsed:
        a._toggle_collapsed()
    choose(a, "Tychus", 3)
    a.game_time = 285
    a._loss.until = 294
    a.changed()
    assert "战损" in a._speech[1] and "上路列车" in a._speech[2] and a._dial_text == "00:15"
    a.game_time = 290
    a.changed()
    assert "上路列车" in a._speech[1] and a._dial_text == "00:10"
    a._loss.until = 0
    with patch.object(a, "_play_alert") as say:
        for cid in a.data.commander_by_id:
            choose(a, cid, 3)
            for t, expected in ((825, "00:15"), (832, "00:08"), (840, "00:00")):
                a.game_time = t
                a.changed()
                a.refresh_clock()
                assert a._speech[1].startswith("上中双列车"), (cid, a._speech)
                assert a._dial_text == expected, (cid, a._dial_text)
                assert not a._pet_event or not a._pet_event.get("train")
        assert sum(args[0] == "train_pair" for args, kw in say.call_args_list) == 1
        a.game_time = 845
        a.changed()
        assert "双列车" not in str(a._speech)
        a.game_time = 1005
        a.cfg["train_alerts"] = False
        a.changed()
        assert not a.train_view() and "中路列车" not in str(a._speech)
        a.cfg["train_alerts"] = True
        a.changed()
        a._toggle_collapsed()
        a.changed()
        assert a.timer_tag.cget("text") == "列车预报" and a.timer.cget("text") == "00:15"
        a._end_game()
        assert not a._trains.reported and not a._trains.delays
        a._start_game(engine.GameSnapshot(825, "虚空降临"))
        assert not a.train_view()
    print("10 departures / 18 commanders / own time-stop / disable and reset OK")


if __name__ == "__main__":
    check()
    app = main.create(["--test"])
    app.root.withdraw()
    try:
        display(app)
    finally:
        app.shutdown()
