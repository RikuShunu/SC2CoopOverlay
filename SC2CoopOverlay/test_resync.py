"""短断线、跨局、缺字段、重复计费及手动计时回归。全为合成帧。"""

import ctypes
from dataclasses import replace
from itertools import permutations
from types import SimpleNamespace
from unittest.mock import patch

import ascension
import engine
import griffin
import kerrigan
import live
import main
import nova
import resync
import spear
import sync_ui
import test_chain
import test_spear
import test_vorazun
import vorazun
from test_live_fix import anonymous
from test_zhcn import choose


def interface():
    for raw in (
        {},
        {"players": [{}]},
        {"players": [{}], "displayTime": None},
        {"players": [3]},
    ):
        with patch.object(engine, "fetch", side_effect=[{}, raw]):
            try:
                engine.read_game()
            except ValueError:
                pass
            else:
                raise AssertionError(raw)
    with patch.object(engine, "fetch", side_effect=[{}, {"players": []}]):
        assert not engine.read_game().in_game


def test_interrupted_order():
    # 新帧可能已消费或明确失去读数。乱序收到的旧满能不能在重连后复活。
    for slot in (0, 1):
        old = live.Frame(
            330, None, cid="Artanis", prestige=0, slot=slot, lines={},
            spear=spear.Sample(0, 140, 200, 0),
        )
        for sample in (replace(old.spear, energy=2, orbital=30), None):
            latest = replace(old, t=360, spear=sample)
            for order in permutations((old, replace(old, t=345), latest)):
                tr = resync.Calibration()
                for frame in order:
                    assert tr.defer(frame, 300, interrupted=True)
                assert tr.interrupted is latest
                assert tr.defer(replace(old, t=391), 300, interrupted=True)
                assert tr.pop(359.9375) is None
                assert tr.pop(360) is latest and tr.pop(360) is None
            tr = resync.Calibration()
            assert tr.defer(latest, 300, interrupted=True)
            assert tr.pop(360 + resync.STALE + 1 / 16) is None
            assert tr.interrupted is None


def test_pinned_buffers():
    for slot in (0, 1):
        owner = "Artanis", slot
        good = live.Frame(300, None, cid=owner[0], slot=slot, lines={}, prestige=0)
        for wrong in (replace(good, slot=1-slot), replace(good, cid="Karax")):
            for swap in (False, True):
                tr = resync.Calibration()
                first, second = (wrong, good) if swap else (good, wrong)
                assert tr.defer(first, 295)
                assert tr.defer(replace(second, t=330), 295, interrupted=True)
                tr.pin(owner)
                result = tr.pop(330)
                assert result == replace(good, t=330 if swap else 300)
                assert tr.pop(330) is None
        # 身份不完整的帧仍要允许撤下已经过期的读数。
        assert not resync.conflicts(owner, replace(good, slot=None))
        assert not resync.conflicts(owner, live.Frame(310, None))
        tr = resync.Calibration()
        assert tr.defer(good, 295)
        app = SimpleNamespace(
            in_game=True, demo=False, _sync_token=5, _live_time=270,
            _live_owner=owner, _calibration=tr, game_time=295, api_status="未连接",
        )
        for t in (None, "", True, float("nan"), float("inf"), -1):
            bad = replace(good, t=t)
            assert tr.defer(bad, 295, interrupted=True)
            sync_ui.SyncUI.apply_live(app, 5, bad)
            assert app._live_time == 270 and tr.pending is good and tr.interrupted is None


def sync(a):
    choose(a, "Artanis", 3)
    a._start_game(engine.GameSnapshot(30, "克哈裂痕"))
    f = test_spear.snapshot(a.data, 0, 3)

    def feed(t, e):
        a.apply_live(a._sync_token, replace(f, t=t, spear=replace(f.spear, energy=e)))

    feed(30, 20)
    a._handle_snapshot(engine.GameSnapshot(51), "已连接")
    a._handle_snapshot(None, "未连接")
    feed(60, 12)
    assert a._live_time == 30
    a._handle_snapshot(engine.GameSnapshot(62), "已连接")
    assert a._live_time == 60 and spear.visible(a).energy == 12
    a._handle_snapshot(engine.GameSnapshot(59), "已连接")
    assert a.game_time == 62
    feed(60, 10)
    assert a._spear.energy == 12
    a._handle_snapshot(engine.GameSnapshot(65), "已连接")
    feed(70, 5)
    feed(500, 140)
    assert a._spear.energy == 12
    a._handle_snapshot(engine.GameSnapshot(70), "已连接")
    assert a._spear.energy == 5
    token = a._sync_token
    feed(72, 3)
    a.manual_map = True
    a._handle_snapshot(None, "未连接")
    a._handle_snapshot(engine.GameSnapshot(2), "已连接")
    assert not a.manual_map and not a.current_map
    a._handle_snapshot(engine.GameSnapshot(30), "已连接")
    assert not a._calibration.pending and not a._spear
    a.apply_live(token, replace(f, t=30))
    assert not a._spear
    signal = ascension.Sample(30, 28.5625, 28.5625, False, 0)
    a.apply_live(
        a._sync_token, live.read_frame(test_chain.blob(signal), set(), a.data, 30)
    )
    assert a.current_map == ascension.MAP and a._chain.last == signal
    a._end_game()
    tr = ascension.Tracker()
    for t, e in [
        (1170, 943.8125),
        (1290, 1019.5625),
        (1320, 1019.5625),
        (1350, 1019.5625),
    ]:
        tr.observe(ascension.Sample(t, e, t - 1.4375, True, 120))
    assert tr.offset == 362
    print(
        "Interface interruption, short rewind, obsolete frames, map fallback, dropped resume and session reset OK"
    )


def power(d):
    for slot in range(2):
        with patch.object(test_spear, "obj", anonymous):
            assert test_spear.snapshot(d, slot, 3).spear.energy == 22.75
            assert test_spear.snapshot(d, slot, 3, duplicate=True).spear is None
        f = test_spear.snapshot(d, slot, 3)
        tr = resync.Calibration()

        def read(t, value, tr=tr, f=f):
            return tr.review(
                replace(f, t=t, spear=replace(f.spear, energy=value))
            ).spear

        assert read(30, 10)
        tr.review(replace(f, t=60, spear=None, prestige=None))
        assert read(90, 180) is None
        assert read(120, 188)
        assert read(150, 0)
        assert read(180, 190) is None
        assert read(210, 14)
    s = test_vorazun.frame(d, 0, 3).eclipse
    tr = vorazun.Tracker()
    tr.observe(300, replace(s, energy=200, maximum=200, guard=0))
    tr.mark(3, "guard", 301)
    assert tr.read(3, 341).energy == 161
    tr.observe(345, replace(s, guard=0, stop=0))
    assert not tr.manual
    tr.mark(3, "main", 350)
    tr.observe(360, replace(s, stop=0))
    assert tr.read(3, 360).stop == 0 and not tr.manual
    print(
        "Both slots, unnamed casters, outlier quarantine, correction, energy cap and zero CD OK"
    )


def spells(a):
    q = kerrigan.Tracker()
    s = kerrigan.Sample(2, 5, 0, True, True, 2, ((20, 96), (51, 144)), (40, 0))
    q.observe(560, s)
    q.cast("worm", 561)
    assert q.view(561, 3, {}).worm == "0/2"
    q.cast("aura", 565)
    q.observe(590, replace(s, hero=False, networks=(10, 31)))
    assert "aura" not in q.cast_at
    v = q.view(590, 3, {})
    assert v.aura.label == v.wave.label == "—" and not v.alarm(None) and v.worm == "0/2"
    q.observe(620, replace(s, networks=(0, 1)))
    assert q.view(620, 3, {}).worm == "1/2"
    choose(a, "Nova", 1)
    a._start_game(engine.GameSnapshot(500, "升格之链"))
    a.cast("strike")
    a.game_time = 530
    a.apply_live(
        a._sync_token,
        live.Frame(
            530,
            None,
            cid="Nova",
            prestige=1,
            lines={},
            ghost=nova.Sample(1, strike=0, lift=0),
        ),
    )
    assert ("Nova", "strike") not in a.skills and griffin.visible(a, 1).strike == 0
    a._end_game()
    choose(a, "Alarak", 2)
    a._start_game(engine.GameSnapshot(500, "湮灭快车"))
    a.cast("main")
    import test_alarak

    a.game_time = 530
    a.apply_live(a._sync_token, test_alarak.sample(a.data, 2, 0, time=530))
    assert ("Alarak", "main") not in a.skills
    a._end_game()
    print(
        "Cooldown ownership, Kerrigan death and manual-plus-measured networks, Nova and Alarak resync OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        interface()
        test_interrupted_order()
        test_pinned_buffers()
        sync(a)
        power(a.data)
        spells(a)
    finally:
        a.shutdown()
