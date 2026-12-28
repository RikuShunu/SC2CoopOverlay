"""泰凯斯在真实 Tk 挂件上的离线回归。合成局不接游戏、不写入个人设置。"""

import ctypes
from dataclasses import replace
from types import SimpleNamespace

import dialogue
import engine
import live
import main
import petview
import tychus
import water_ui
import watergun
from test_hierarch import labels, start_for_alert, tick
from test_switching import send
from test_zhcn import choose


def point(a, x, y):
    l = a.pet_layout()
    return SimpleNamespace(x=round(l.gx + x * l.g), y=round(l.gy + y * l.g))


def begin(a, t=300, where=None):
    if where is None:
        start_for_alert(a, t)
    else:
        a._start_game(engine.GameSnapshot(t, where))
    if not a.collapsed:
        a._toggle_collapsed()


def snapshot(t, p, slot=0, line=None):
    return live.Frame(
        t,
        None,
        cid="Tychus",
        slot=slot,
        lines={k: line or live.Line(0) for k in watergun.LINES},
        prestige=p,
        outlaws=tychus.demo(p),
    )


def gameplay(a):
    for p in range(4):
        begin(a, 18)
        try:
            send(a, snapshot(18, p, p % 2))
            assert tick(a, 19)[1] == watergun.INTRO
            assert not labels(a, "odin_sign_text")
            a.game_time = 19.4375
            a.refresh_clock()
            assert not labels(a, "odin_sign_text")
            a.game_time = 19.5
            a.refresh_clock()
            assert labels(a, "odin_sign_text") == (watergun.SIGN,)
            assert a.pet.find_withtag("odin_mini")
            tick(a, 23)
            assert not labels(a, "odin_sign_text")
            send(a, snapshot(26, p, p % 2, live.Line(4, 5, 5)))
            assert "快升好了" in tick(a, 26)[1]
            assert (
                labels(a, "mark_attack_text")
                == labels(a, "mark_defense_text")
                == ("5s",)
            )
            assert a._pump.full is None
            send(a, snapshot(32, p, p % 2, live.Line(5, bad=True)))
            assert a._pump.full is None
            send(a, snapshot(33, p, p % 2, live.Line(5)))
            assert tick(a, 33) == watergun.RAIN, (a._speech, a._bars, a.sync_lines)
            a.game_time = 36.125
            a.refresh_clock()
            assert a._speech == watergun.RAIN
            a.game_time = 36.2
            a.refresh_clock()
            assert a._speech != watergun.RAIN
            send(a, snapshot(37, p, p % 2, live.Line(5)))
            assert a._speech != watergun.RAIN
        finally:
            a._end_game()
        begin(a)
        try:
            f = snapshot(300, p)
            f = replace(f, outlaws=replace(f.outlaws, odin=600))
            send(a, f)
            for k in petview.SIZES:
                a.zoom_vars[k].set(50)
            a.resize_pet()
            tick(a, 300)
            assert labels(a, "odin_text") == ("10:00",)
            for k in petview.SIZES:
                a.zoom_vars[k].set(100)
            a.resize_pet()
            assert a._pump.opening is None and labels(a, "flight_text") == ("2/3",)
            send(a, replace(f, slot=1, t=301, outlaws=None))
            assert a._pump.at == 300
            send(a, replace(f, t=301))
            assert a._pump.at == 301
            tick(a, 346)
            assert labels(a, "flight_text") == ("2/3",)
            tick(a, 346.01)
            assert labels(a, "flight_text") == ("—",), labels(a, "flight_text")
            send(a, replace(f, t=347, lines=None))
            assert a._pump.sample is None
            send(a, replace(f, t=348))
            choose(a, "Tychus", (p + 1) % 4)
            assert labels(a, "flight_text") == ("—",)
            choose(a, "Horner", 1)
            assert not a.pet.find_withtag("pump_rail")
            choose(a, "Tychus", p)
            assert labels(a, "flight_text") == ("2/3",)
        finally:
            a._end_game()
        begin(a, 707, "湮灭快车")
        try:
            send(a, snapshot(707, p, 1, live.Line(1)))
            for i in range(32):
                assert tick(a, 767 + i / 4)[0] == "red"
                assert (
                    labels(a, "mark_attack_text")
                    == labels(a, "mark_defense_text")
                    == ("停",)
                )
        finally:
            a._end_game()
        begin(a, 750, "湮灭快车")
        try:
            send(a, snapshot(750, p, 0, live.Line(2, 3, 24)))
            assert tick(a, 769)[0] == "red"
            assert (
                labels(a, "mark_attack_text")
                == labels(a, "mark_defense_text")
                == ("5s",)
            )
            assert tick(a, 773.9)[0] == "red"
            assert labels(a, "mark_attack_text") == ("1s",)
            tick(a, 774)
            assert "1s" not in labels(a, "mark_attack_text")
        finally:
            a._end_game()
    print(
        "Tychus: opening, 5/5 once, no bad/estimate, new session, stale and switch, 128 idle samples + red OK"
    )


def coverage():
    a = SimpleNamespace(
        game_time=100,
        _current_prestige_index=lambda: 3,
        in_game=True,
        demo=False,
        _pump=watergun.Tracker(),
    )
    wave = SimpleNamespace(upcoming={"t": 120})
    for active, cd, can, carry in [
        (20.01, 60, True, True),
        (20, 60, False, False),
        (1, 20, True, False),
        (None, None, None, None),
    ]:
        a._pump.at = 100
        a._pump.sample = tychus.Sample(3, odin=cd, active=active)
        state = watergun.visible(a, wave)
        assert state.available is can and state.covers is carry
    a._pump.sample = tychus.demo(3)
    wave.upcoming["window"] = (118, 122)
    assert watergun.visible(a, wave).available is None
    assert set(water_ui.TAGS) == set(tychus.HEROES.values())
    assert watergun.Panel(tychus.View(2, platforms=2)).flight == "?/2"
    print("Tychus: exact departure, spawn window and uncertain transport OK")


def preview(a):
    choose(a, "Tychus", 3)
    a.enter_demo()
    try:
        for p in range(4):
            choose(a, "Tychus", p)
            a._nag.clear()
            tick(a, 1383)
            assert a.pet.find_withtag("pump_normal")
            assert bool(a.pet.find_withtag("pump_glass")) == (p == 3)
            assert bool(a.pet.find_withtag("pump_button")) == (p != 3)
            if p == 2:
                assert labels(a, "team_text") == ("泰", "油", "狼", "蛇", "纳")
                assert labels(a, "potential_text") == ("+150%",)
            else:
                assert not labels(a, "team_text")
            for i, x in enumerate(
                (36, 99, 165, 35, 82, 107, 132, 157, 182) if p == 2 else (36, 99, 165)
            ):
                a.on_pointer(point(a, x, 100 if i < 3 else 132))
                assert a._hover_row == -2 - i
                assert labels(a, "speech_text") == a._speech[1:], (
                    i,
                    p,
                    a._speech,
                    labels(a, "speech_text"),
                )
            a._clear_hover()
            assert tick(a, 1386)[1:] == dialogue.alert("Tychus", "loss")[1:]
            assert a.pet.find_withtag("pump_regroup")
            assert "空转" in tick(a, 1390)[1] and a.pet.find_withtag("pump_idle")
            assert "快升好了" in tick(a, 1394)[1]
            msg = tick(a, 1397)
            assert msg[0] == "red" and "15秒" in msg[1] and "反隐" in msg[2]
            assert a.pet.find_withtag("pump_tow" if p == 3 else "pump_wave")
            assert labels(a, "mark_attack_text") == ("2s",)
            assert labels(a, "mark_defense_text") == ("停",)
        for zoom in ((50, 50, 50, 50), (145, 200, 50, 150), (200, 50, 150, 50)):
            for key, v in zip(petview.SIZES, zoom):
                a.zoom_vars[key].set(v)
            a.resize_pet()
            for p in range(4):
                choose(a, "Tychus", p)
                a._nag.clear()
                for t in (1378, 1380, 1386, 1390, 1397):
                    tick(a, t)
                    l = a.pet_layout()
                    for tag in (
                        "avatar",
                        "speech",
                        "dial",
                        "pump_rail",
                        "odin_sign",
                        "odin_sign_text",
                        "odin_mini",
                        "dogtags",
                    ):
                        if not a.pet.find_withtag(tag):
                            continue
                        x, y, u, v = a.pet.bbox(tag)
                        assert min(x, y) >= -1 and u <= l.w + 1 and v <= l.h + 1, (
                            zoom,
                            p,
                            t,
                            tag,
                            (x, y, u, v),
                            l,
                        )
                    for tag in (
                        "flight",
                        "active",
                        "potential",
                        "team",
                        "mark_attack",
                        "mark_defense",
                        "odin",
                    ):
                        assert not any("…" in v for v in labels(a, tag + "_text")), (
                            zoom,
                            p,
                            t,
                            tag,
                            labels(a, tag + "_text"),
                        )
                    for i, b in enumerate(a._bars):
                        pt = point(a, 120, water_ui.Y[b[0]])
                        assert water_ui.hit(l, pt.x, pt.y, a._bars, p, True) == (
                            i,
                            True,
                        )
    finally:
        a.toggle_demo()
    print(
        "Tychus: 6 portraits, tooltips P0-P3, red priority and 60 mixed-scale checks OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(
        sound=False,
        voice=False,
        auto_commander=True,
        auto_army=True,
        auto_upgrades=True,
        suggest_first=False,
    )
    try:
        coverage()
        gameplay(app)
        preview(app)
    finally:
        app.shutdown()
