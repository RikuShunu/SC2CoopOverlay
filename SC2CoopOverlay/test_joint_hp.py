"""神庙两路同秒。使用发布数据，画布和完整面板不能只报首路。"""

import ctypes
from unittest.mock import patch

import engine
import live
import main
import voice
import temple_clock as tc
from test_hierarch import labels, tick
from test_zhcn import choose


def verify(a):
    a._start_game(engine.GameSnapshot(30, "往日神庙"))
    if not a.collapsed:
        a._toggle_collapsed()
    choose(a, "Dehaka", 2)
    sig = tc.Pattern("往日神庙-A", 1, 1, 2, 15)
    a.apply_live(a._sync_token, live.Frame(30, None, temple_signal=sig))
    a._temple.confirmed.update({1412: 20, 1422: 10})
    comp = next(c for c in a.data.comps if c["zh"] == "旧世机械团")
    a.comp_var.set(engine.pretty_comp_name(comp))
    a._on_combo_changed()
    tick(a, 1403)
    a.dismiss_guidance()
    a._hover = True
    tick(a, 1404)
    wave = a.wave_view().wave
    assert wave["t"] == 1434 and wave["same_time"][0]["base"] == 1422, wave
    total = a.estimate(wave, comp)
    assert total[0] == "参考血盾 19,235～22,900", total
    assert labels(a, "speech_text") == total[:2], a._speech
    assert total[0] in a.prediction.cget("text")
    both = next(c for c in a.data.comps if c["id"] == "Invasionary Swarm")
    assert a.estimate(wave, both)[0] == "参考血盾 18,445～18,645"
    with (
        patch.object(a, "totals", {"往日神庙-A@1412": [6, 18, 3, 19, 25]}),
        patch.object(a, "peers", {}),
    ):
        assert a.estimate(wave, comp) is None
        short = dict(wave, same_time=(dict(wave, same_time=()),))
        assert a.estimate(short, comp)[0] == "血盾约 19～25"
    a._temple.confirmed.update({1412: 15, 1422: 15})
    tick(a, 1405)
    assert a.estimate(a.wave_view().wave, comp)[0] == "血盾约 9,770～11,780"
    a._end_game()
    print(
        "Temple: joint HP at 1434, composition, missing and duplicate rows, split routes and both UIs OK"
    )


def check_unknown_tier(a):
    a._start_game(engine.GameSnapshot(800, "亡者之夜"))
    if not a.collapsed:
        a._toggle_collapsed()
    choose(a, "Dehaka", 0)
    comp = next(c for c in a.data.comps if c["zh"] == "肆虐扩散")
    a.comp_var.set(engine.pretty_comp_name(comp))
    a._on_combo_changed()
    for unseen in (False, True):
        a.preferences["unseen"].set(unseen)
        tick(a, 825)
        wave = a.wave_view().wave
        assert wave["t"] == 840 and not wave["meta"]
        clip = voice.wave_clips("red_soon", 15, a.risk(wave, comp))
        assert bool(clip[1]) == unseen
        assert ("带反隐" in a._speech[2]) == unseen
        if not unseen:
            assert "潜伏者" in a.counter.cget("text") and "未确认" in a.counter.cget(
                "text"
            )
    a._end_game()
    print(
        "Night drop: unknown tier kept as forecast only, cloak mutation and actual speech OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        verify(a)
        check_unknown_tier(a)
    finally:
        a.shutdown()
