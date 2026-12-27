"""双向科技等级、预警和同秒出兵的离线真实 Tk 回归。"""

import ctypes
from unittest.mock import patch

import clearance
import engine
import live
import main
import temple_clock
import ui
import voice
import waveclock
from test_hierarch import labels, tick
from test_switching import send
from test_zhcn import choose


def start(a, name, t):
    a._start_game(engine.GameSnapshot(t, name))
    choose(a, "Artanis", 0)
    if not a.collapsed:
        a._toggle_collapsed()


def tiers(a):
    assert waveclock.wave_tiers(None) == ()
    assert waveclock.wave_tiers({"label": "红点-左上T2＋右下T2"}) == ("T2",)
    assert waveclock.wave_tiers({"label": "T0 T8 T10 T4A XT6 T3.5 左下 2 秒"}) == ()
    assert waveclock.wave_tiers(
        {
            "label": "红点-左上T4＋右下T3",
            "meta": "T4|hybriddestroyer*2",
            "same_time": ({"meta": "T3"}, {"meta": "T1"}),
        }
    ) == ("T4", "T3", "T1")
    for name, tier2, tier3 in (
        ("往日神庙-A", ("T4", "T2"), ("T4", "T3")),
        ("往日神庙-B", ("T4",), ("T4",)),
    ):
        rows = {w["base"]: w for w in a.data.schedules[name]["events"] if w["wave"]}
        for base, expected in ((602, tier2), (662, tier3)):
            wave = rows[base]
            assert waveclock.wave_tiers(wave) == expected
            for comp in a.data.comps:
                ids, primary = ui.pool(a, wave, comp)
                assert primary == expected[0] and len(ids) == len(set(ids))
                assert set(ids) == {
                    u
                    for tier in expected
                    for u in a.data.enemy_tier(comp["id"], tier)["possible_units"]
                }
    print("Temple A/B, labels and separate routes, all 19 compositions OK")


def temple(a):
    for title, extra, clip in (
        ("艾尔先锋", "高阶圣堂", "kw_spread"),
        ("爆炸威胁", "飞蛇", "kw_both"),
    ):
        start(a, "往日神庙", 30)
        try:
            sig = temple_clock.Pattern("往日神庙-A", 1, 1, 2, 15)
            send(a, live.Frame(30, None, temple_signal=sig))
            comp = next(c for c in a.data.comps if c["zh"] == title)
            a.comp_var.set(engine.pretty_comp_name(comp))
            a._on_combo_changed()
            with (
                patch.object(a, "_voice_enabled", return_value=True),
                patch.object(a._speaker, "play") as voice,
            ):
                for t in (669, 684):
                    tick(a, t)
                    wave = a.wave_view().wave
                    assert wave["base"] == 662 and not wave.get("same_time")
                    text = labels(a, "speech_text")
                    assert "左上＋右下" in text[0] and extra in text[1], text
                    assert "T4＋T3" in a.prediction.cget("text")
                    if clip == "kw_both":
                        assert "埋地" in text[1] and "反隐" in text[1]
                assert [c.args for c in voice.call_args_list] == [
                    ("red_soon", clip),
                    ("red_spawn", clip),
                ]
        finally:
            a._end_game()
    print("Two-lane Tk countdown, spawn, burrow warning and voice selection OK")


def same_second(a):
    name = "天界封锁"
    events = a.data.schedules[name]["events"]
    for sequence, active in (
        (((0, 0), (20, 20), (19, 21)), True),
        (((0, 0), (20, 20), (0, 20)), False),
        (((0, 0), (20, 20), (1, 20)), True),
        (((0, 0), (20, 20), (0, 19)), True),
        (((20, 20), (0, 20), (10, 30)), True),
        (((20, 20), (0, 20), (0, 30)), False),
    ):
        start(a, name, 210)
        try:
            with patch.object(a, "_play_alert") as play:
                for t, pair in zip((210, 240, 270), sequence):
                    send(a, live.Frame(t, None, hostile={(2, "Zergling"): pair}))
                v = a.wave_view()
                assert v.active == active and v.wave["t"] == (240 if active else 480)
                assert v.upcoming["t"] == 480
                assert (a._clearance.closed is None) == active
                assert [x.args[0] for x in play.call_args_list] == ["red_spawn"]
                tick(a, 465)
                assert a.wave_view().urgent and "15秒" in labels(a, "speech_text")[0]
                assert play.call_args.args[0] == "red_soon"
        finally:
            a._end_game()
    # 仅有同秒基线时，保留原有清场能力。另一张图的数据不能进入基线。
    c = clearance.Tracker()
    c.observe("其他地图", 210, {"enemy": (0, 0)})
    c.observe(name, 240, {"enemy": (20, 20)})
    c.observe(name, 270, {"enemy": (20, 26)})
    assert not waveclock.select(events, 270, 15, c, name).active
    print("Same-second enemy counts, both correction directions, next alert OK")


def ghost_cloak(a):
    for unseen in (False, True):
        start(a, "天界封锁", 1000)
        try:
            comp = next(c for c in a.data.comps if c["zh"] == "突击团")
            a.comp_var.set(engine.pretty_comp_name(comp))
            a._on_combo_changed()
            a.preferences["unseen"].set(unseen)
            for t in (1005, 1020, 1025):
                tick(a, t)
                ev = a.wave_view().wave
                report = a.risk(ev, comp)
                assert report.detection and "防核" in report.warning
                assert ("全隐" in report.warning) == unseen
                assert voice.wave_clips("red_spawn", 0, report) == (
                    "red_spawn",
                    "kw_both",
                )
                if t < 1025:
                    text = labels(a, "speech_text")
                    assert ("全隐" in text[1]) == unseen and "防核" in text[1], text
                    assert ("全隐" in a._message) == unseen
                    assert "15秒" in text[0] if t == 1005 else "本波" in text[0]
        finally:
            a._end_game()
    print("Ghost and cloak mutation together, priority and reset OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False, suggest_first=False)
    try:
        tiers(a)
        temple(a)
        same_second(a)
        ghost_cloak(a)
    finally:
        a.shutdown()
