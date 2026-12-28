"""从 /game 的地图槽位到 Tk 挂件。仅用合成数据，全程不访问游戏和个人配置。"""

import ctypes
from itertools import product
from unittest.mock import patch

import ai_clock
import cradle_clock
import difficulty_clock
import engine
import launch_clock
import live
import lock_stop
import main
import molten_clock
import net_clock
import paired_routes
import temple_clock
import train_clock
import void_clock
import wave_radar
import waveclock
from test_hierarch import tick
from test_net_clock import fake as purifier_blob
from test_timing_routes import train_blob
from test_void_clock import snapshot

A, B = "往日神庙-A", "往日神庙-B"
MAPS = set("克哈裂痕 天界封锁 往日神庙 净网行动 湮灭快车 营救矿工 黑暗杀星 熔火危机 升格之链 死亡摇篮 虚空撕裂 机会渺茫 聚铁成兵 虚空降临 亡者之夜".split())


def layouts(tables):
    assert {k.split("-")[0] for k in tables.rules} == MAPS
    assert {k.split("-")[0] for k in tables.schedules} == MAPS
    cases = 0
    for name, rule in tables.rules.items():
        indexes, languages = zip(*rule["checks"])
        players = [{"name": ""} for _ in range(rule["total"])]
        assert not tables.detect(players)
        for names in product(*languages):
            for i, value in zip(indexes, names):
                players[i]["name"] = value
            assert tables.detect(players) == name, (name, names)
            cases += 1
        yield name, tuple(players)
    print(len(MAPS), "maps,", cases, "localized slot combinations OK")


def named(a, map_name):
    a.map_var.set(map_name)
    a._on_map_selected()


def read(a, t, now=None, **fields):
    a.game_time = t if now is None else now
    a.apply_live(a._sync_token, live.Frame(t, None, **fields))


def event(a, base):
    return next(e for e in a.active_schedule()["events"] if e["base"] == base)


def markers(a):
    return wave_radar.forecast(a.active_schedule()["events"], a.game_time, 15,
                               a.current_map, a._clearance)


def all_maps(a):
    for name, players in layouts(a.data):
        with patch.object(a, "_play_alert") as play:
            for round_number in range(2):
                old = a._sync_token
                # 第二局故意不送菜单，直接从上一局游戏时间退回开场。
                a._handle_snapshot(engine.GameSnapshot(1, players=players), "已连接")
                assert a.current_map == name and a._sync_token != old, (name, a.current_map)
                assert not a.manual_map and not a.alerted and not a.data.shifts
                assert not a._thrash.last and not a._temple.branch
                assert a._night_index == (1 if name == "亡者之夜" else None)
                if not a.collapsed:
                    a._toggle_collapsed()
                if name == void_clock.MAP:
                    assert not a.wave_view().wave and not markers(a)
                    raw = snapshot(round_number, 30)
                    a.game_time = 30
                    a.apply_live(a._sync_token, live.read_frame(raw, set(), a.data, 30))
                    assert a.current_map == void_clock.BRANCHES[round_number]
                if name == A:
                    pattern = temple_clock.Pattern((A, B)[round_number], 1, 2, 0, 0)
                    read(a, 30, temple_signal=pattern)
                    assert a.current_map == pattern.branch
                title = a.current_map
                first = next(e for e in a.active_schedule()["events"] if e["wave"])
                due = first["t"]
                play.reset_mock()
                for offset in (-16, -15, -15, -1):
                    tick(a, due + offset)
                    view = a.wave_view()
                    assert view.wave["base"] == first["base"] and not view.active, (title, view)
                    assert view.urgent == (offset >= -15), (title, offset, view)
                    if offset == -16:
                        assert not markers(a), (title, markers(a))
                    else:
                        assert a._pet_event == view.wave, (title, a._speech)
                        assert a._dial_text == f"00:{-offset:02}", (title, a._dial_text)
                        assert {m.bearing for m in markers(a)} == {
                            direction for direction, _, _ in wave_radar.bearings(view.lanes)
                        }, (title, view.lanes, markers(a))
                for offset in (0, 0, 1):
                    tick(a, due + offset)
                    assert a.wave_view().active and not markers(a), title
                red = [c.args[0] for c in play.call_args_list if c.args[0].startswith("red_")]
                expected = ["red_soon"]
                if not (first.get("estimate_only") or first.get("window")):
                    expected.append("red_spawn")
                assert red == expected, (title, red, expected)
                if name != "亡者之夜":
                    a.adjust(5)
                    assert a.data.shifts[title] == 5
                named(a, "虚空撕裂-左" if name != void_clock.MAP else A)
                assert a.manual_map
                named(a, "自动识别")
                assert not a.manual_map and a.current_map == title, (title, a.current_map)
        a._end_game()
    print("Two sessions per map, 15 s countdown, radar, no double alarm, override and reset OK")


def alias_checks(a):
    with patch.object(a, "_play_alert") as play:
        a._start_game(engine.GameSnapshot(1, "往日神庙"))
        p = lambda name: temple_clock.Pattern(name, 1, 1, 0, 0)
        read(a, 210, temple_signal=p(B))
        read(a, 240, 266, temple_signal=p(A))
        assert a._temple.checking
        tick(a, 269)
        read(a, 270, 276, temple_signal=p(B))
        tick(a, 284)
        assert [s.args[0] for s in play.call_args_list] == ["red_soon", "red_spawn"]
        a._end_game()
        play.reset_mock()
        a._start_game(engine.GameSnapshot(1, "往日神庙"))
        read(a, 150, temple_signal=p(A))
        tick(a, 184)
        a.game_time = 187
        named(a, B)
        tick(a, 194)
        named(a, "自动识别")
        tick(a, 199)
        assert [s.args[0] for s in play.call_args_list] == ["red_soon", "red_spawn"]
        assert not temple_clock.alerted({(A, 902, "active")}, (B, 902, "active"))
        a._end_game()
    print("Temple automatic A/B checks and manual switching share alerts OK")


def linked(a):
    a._start_game(engine.GameSnapshot(1))
    both = live.Frame(30, None, thrash=void_clock.sample(snapshot(), 30),
                      temple_signal=temple_clock.Pattern(B, 1, 1, 0, 0))
    a.game_time = 30
    a.apply_live(a._sync_token, both)
    assert not a.current_map and a._live_time < 30
    read(a, 30, thrash=both.thrash)
    assert a.current_map == void_clock.RIGHT
    a._end_game()

    a._start_game(engine.GameSnapshot(1, cradle_clock.MAP))
    order = (1, 2, 3, 4, 5)
    read(a, 210, cradle=cradle_clock.Sample(210, order, 1, 1, 24))
    tick(a, 227)
    assert event(a, 240)["t"] == 242
    assert markers(a) == (wave_radar.Signal("右上", 15, True),), markers(a)
    read(a, 240, cradle=cradle_clock.Sample(240, order, 2, 1, 24))
    assert markers(a) == (wave_radar.Signal("右上", 2, True),)
    a._end_game()

    a._start_game(engine.GameSnapshot(1, net_clock.MAP))
    for t, raw in ((480, purifier_blob(480, 1, 1)), (510, purifier_blob(510))):
        a.game_time = t
        a.apply_live(a._sync_token, live.read_frame(raw, set(), a.data, t))
    assert event(a, 606)["t"] == 585
    assert "预计" in str(a._speech), a._speech
    a._end_game()

    for title in paired_routes.MAPS:
        a._start_game(engine.GameSnapshot(1, title))
        due = 392 if title == paired_routes.PARTS else 422
        for t in (due - 62, due - 32):
            read(a, t, paired=paired_routes.Reading(title, t, 0))
        tick(a, due - 15)
        label = "右" if title == paired_routes.PARTS else "左"
        assert markers(a) == (wave_radar.Signal(label, 15),), (title, markers(a))
        a._end_game()

    for title, base, after in ((launch_clock.MAP, 450, 472), (molten_clock.MINERS, 390, 412),
                               ("湮灭快车", 420, 422), ("克哈裂痕", 480, 482)):
        a._start_game(engine.GameSnapshot(1, title))
        for t in (300, 330, 360):
            read(a, t, ai_clock=ai_clock.Sample(t, t - 21.5))
        assert event(a, base)["t"] == after, (title, event(a, base))
        a._end_game()

    for title, base in ((lock_stop.MAP, 1140), (train_clock.MAP, 1020)):
        a._start_game(engine.GameSnapshot(1, title))
        for t in (690, 720, 750, 780, 810, 840):
            seconds = t - (21.5 if t < 780 else 41.5625)
            if title == train_clock.MAP:
                a.game_time = t
                a.apply_live(a._sync_token, live.read_frame(train_blob(t, seconds), set(), a.data, t))
            else:
                read(a, t, ai_clock=ai_clock.Sample(t, seconds))
            if t == 750:
                before = event(a, base)["t"]
                a.adjust(5)
                a.adjust(0)
                assert title not in a.data.shifts
        assert event(a, base)["t"] == before + 20, (title, before, event(a, base))
        a._end_game()
    print("Mixed signals, stage changes, AI pauses vs game seconds, and calibration reset OK")


def levels(a):
    for title, first, low_first in (
        ("克哈裂痕", 122, 302), ("湮灭快车", 242, 362),
        ("聚铁成兵", 227, 392), ("黑暗杀星", 170, 482),
        ("死亡摇篮", 242, 362), ("营救矿工", 390, 780),
    ):
        a._start_game(engine.GameSnapshot(1, title))
        assert a._difficulty.pair is None and a.wave_view().wave["t"] == first
        read(a, 30, difficulty=difficulty_clock.Sample(30, (2, 2)))
        assert a.wave_view().wave["t"] == first
        read(a, 60, difficulty=difficulty_clock.Sample(60, (2, 2)))
        assert a.wave_view().wave["t"] == low_first, (title, a.wave_view().wave)
        read(a, 90)
        assert a.wave_view().wave["t"] == low_first
        tick(a, first - 15)
        assert not markers(a) and not a.wave_view().urgent
        a._end_game()
    for i, expected in enumerate((362, 482)):
        a._start_game(engine.GameSnapshot(1, void_clock.MAP))
        for t in (30, 60):
            read(a, t, difficulty=difficulty_clock.Sample(t, (2, 3)))
        assert "右" in a._speech[2] and "左" not in a._speech[2], a._speech
        read(a, 90, thrash=void_clock.sample(snapshot(i, 90), 90))
        assert a.wave_view().wave["t"] == expected
        tick(a, expected - 15)
        assert markers(a) == (wave_radar.Signal("右", 15),)
        a._end_game()
    print("Difficulty confirmation, missing packet and map reset OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test", "--no-save", "--no-hotkeys"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False, persistent_bubble=True, lead_seconds=15)
    try:
        all_maps(app)
        alias_checks(app)
        linked(app)
        levels(app)
    finally:
        app.shutdown()
