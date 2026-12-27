"""同秒手计、同步与重建的纯逻辑回归。无游戏、窗口、声音或设置依赖。"""

from dataclasses import replace
from struct import pack, pack_into
from types import SimpleNamespace

import griffin
import kerrigan
import nova
import vorazun


def test_same_tick_worm():
    for click_first in (False, True):
        for waits, expected in (((60, 0), "1/2"), ((0, 0), "1/2"), ((36, 0), "0/2")):
            tr = kerrigan.Tracker()
            prior = kerrigan.Sample(2, 0, 0, True, True, 2, None, (0, 0))
            tr.observe(570, prior)
            if click_first:
                tr.cast("worm", 600)
            tr.observe(600, replace(prior, exits=1, networks=waits))
            if not click_first:
                tr.cast("worm", 600)
            # 暂停期间反复渲染，迟到帧不能重算库存。
            tr.observe(599, prior)
            for t in (600, 600, 601):
                assert tr.view(t, 0, {}).worm == expected
                assert tr.view(t, 1, {}).worm is None
                assert tr.view(t, 3, {("Kerrigan", "network"): "3"}).worm == "2/3"
            if waits == (60, 0):
                tr.observe(630, replace(prior, exits=1, networks=None))
                assert tr.view(630, 0, {}).worm == "≈1/2"
                assert tr.view(660, 0, {}).worm == "≈2/2"


def test_network_rebuild():
    for cast, expected in ((599, "≈1/1"), (631, "≈0/1")):
        tr = kerrigan.Tracker()
        tr.observe(570, kerrigan.Sample(1, 0, 0, True, True, 1))
        tr.cast("worm", cast)
        tr.observe(600, kerrigan.Sample(0, 1, 0, True, True, 1))
        tr.observe(630, kerrigan.Sample(1, 1, 0, True, True, 2))
        assert tr.view(631, 2, {}).worm == expected
        # 即使已退出自动计数，明确手填的独立记录仍有效。
        assert tr.view(631, 0, {("Kerrigan", "network"): "3"}).worm == "2/3"


def test_same_tick_guard():
    for p in range(4):
        for click_first in (False, True):
            for raw, expected in ((180, 125), (0, 75), (None, 75)):
                s = vorazun.Sample(p, 0, 4, 75, 240, 4, energy=125, maximum=290, guard=raw)
                tr = vorazun.Tracker()
                tr.observe(570, replace(s, guard=0, energy=175))
                if click_first:
                    tr.mark(p, "guard", 600)
                tr.observe(600, s)
                if not click_first:
                    tr.mark(p, "guard", 600)
                assert tr.read(p, 600).energy == expected
                assert tr.read(p, 604).energy == expected + 1
                assert tr.read((p + 1) % 4, 604).energy is None
                assert tr.read(p, 604).batches == int(p == 3)
                assert tr.read(p, 646).energy is None


def _nova(p, what, sample, click_first):
    wave = {"wave": True, "label": "红点-左", "t": 720}
    app = SimpleNamespace(
        game_time=600,
        _live_time=570,
        _nova=replace(sample, strike=0, lift=0),
        in_game=True,
        demo=False,
        task_inputs={},
        skills={},
        active_schedule=lambda: {"events": [wave]},
        _current_prestige_index=lambda: p,
    )
    if click_first:
        griffin.mark(app, what)
    app._live_time = 600
    app._nova = sample
    griffin.reconcile(app.skills, 600, sample)
    if not click_first:
        griffin.mark(app, what)
    return app


def test_same_tick_griffin():
    for p in range(4):
        strike, lift = nova.periods(p)
        for click_first in (False, True):
            for action in ("strike", "lift"):
                fee = 700 if action == "strike" else 200
                s = nova.Sample(
                    p, 700, 0, 30, 0,
                    strike if action == "strike" else 5,
                    lift if action == "lift" else 5,
                )
                app = _nova(p, action, s, click_first)
                for t in (600, 600, 602, 630):
                    app.game_time = t
                    assert griffin.visible(app, p).result == "预计可炸"
                app.game_time = 646
                assert griffin.visible(app, p).minerals is None
                # 同时刻的帧尚未记录该次施放时，仍然扣除手计支出。
                for partial in (replace(s, strike=0, lift=0), replace(s, strike=5, lift=5)):
                    app = _nova(p, action, partial, click_first)
                    assert griffin.visible(app, p).result == f"差{fee}矿"


def test_nova_stock_fixed_point():
    link = nova.ROSTER["星港"][0].link
    key = pack("<BH", 1, len(link)) + link.encode()
    for period in (150, 300):
        tail = bytearray(36)
        pack_into("<II", tail, 0, 90 * 65536, 2 * 4096)
        for fraction in (0, 1, 32768, 65535):
            pack_into("<II", tail, 17, period * 65536 + fraction, 2)
            s = nova._stock(key + tail, link, first=True)
            assert s.count == (None if fraction else 3)
            assert s.remaining == (None if fraction else 90)



def test_field_owner():
    import spear
    from test_spear import obj, cd

    for me in (0, 1):
        ally = 1 - me
        data = {"unit": {"SoACasterArtanis": [(int(i == me), 0, 0) for i in (0, 1)]}, "entry": {}}
        head = obj(me, 80, 10) + cd(me, 11, spear.ORB, 4, 30)
        other = obj(ally, 140, 110)
        field = cd(ally, 112, spear.FIELD, 1, 1)

        def sample(extra):
            return spear.measure(head + extra, data, me, 2)

        assert sample(b"").field == 0
        assert sample(other + field) == sample(b"")
        assert sample(other + field + cd(me, 12, spear.FIELD, 1, 1)).field == 1
        for invalid in (
            field, other + field * 2, other + field[:-2], other + cd(ally, 12, spear.FIELD, 1, 1),
            other + cd(me, 112, spear.FIELD, 1, 1), other + cd(ally, 112, spear.FIELD, 1, 30),
            obj(ally, 140, 12) + cd(ally, 14, spear.FIELD, 1, 1),
        ):
            assert sample(invalid).field is None
            assert sample(invalid).energy == 80


def test_shadow_guard_conflicts():
    import probe
    from tests071 import row
    from test_spear import obj, cd

    for me in (0, 1):
        def own(n):
            return (n, 0, 0, 0) if me == 0 else (0, n, 0, 0)

        def sample(p, wrong=None):
            units = dict(SoACasterVorazun=1, CorsairMP=2, VorazunShadowGuard=4,
                         Nexus=1, Probe=32, DarkPylon=2, DarkTemplarShakuras=2)
            entries = dict(ShadowGuardSpawnCount=1, MasteryVorazunShadowGuardDuration=30,
                           SOATimeFreezeUpgrade=1, SOATimeFreeze=1, CorsairPermanentCloak=1)
            blob = b"".join(row(name, own(n), unit=True) for name, n in units.items())
            if wrong in units:
                blob += row(wrong, own(0), unit=True)
            # 避开单位表与升级表的交界行，确保损坏项来自同名重复。
            blob += row("Pylon", own(1), unit=True)
            blob += row("PlayerCommander", (1, 1, 0, 0))
            blob += b"".join(row(name, own(n)) for name, n in entries.items())
            if wrong in entries:
                blob += row(wrong, own(0))
            blob += obj(me, 125, 10) + cd(me, 11, vorazun.CLOCKS["guard"], 115, 180)
            blob += cd(me, 12, vorazun.CLOCKS["target"], 31, 240)
            blob += obj(1-me, 10, 105) + cd(1-me, 110, vorazun.CLOCKS["guard"], 1, 180)
            invalid = set()
            data = probe.records(blob, invalid=invalid)
            if wrong:
                assert ("unit" if wrong in units else "entry", wrong) in invalid
            return vorazun.measure(blob, data, me, p, "Fenix", 0, invalid)

        good = sample(3)
        for name in ("ShadowGuardSpawnCount", "MasteryVorazunShadowGuardDuration", "VorazunShadowGuard"):
            tracker = vorazun.Tracker()
            tracker.observe(720, sample(3, name))
            r = tracker.read(3, 720)
            assert r.energy == 125 and r.stop == 31 and r.reserve is None
            # 655 秒部署，寿命 75 秒。损坏记录不能创建虚假的早到期批次。
            tracker.observe(721, replace(good, guard=114))
            assert tracker.read(3, 721).reserve == 0
            assert tracker.read(3, 730).reserve == 4
            assert tracker.read(3, 730).batches == 1
            tracker.observe(750, sample(1, "CorsairMP"))
            r = tracker.read(1, 750)
            assert r.recall is None and r.ships is None and not r.batches
        tracker = vorazun.Tracker()
        tracker.observe(720, good)
        tracker.mark(3, "main", 721)
        tracker.observe(750, sample(3, "SOATimeFreezeUpgrade"))
        assert tracker.read(3, 750).stop == 211
        tracker.observe(780, good)
        assert tracker.read(3, 780).stop == 31 and not tracker.manual


def test_upgrade_owners():
    import engine
    import live
    import overlay
    from sync_ui import SyncUI

    tables = engine.Tables()
    overlay.extend(tables)
    track = next(t for t in tables.upgrade_rules["Raynor"]["tracks"] if t["id"] == "infantry_armor")
    names = live.prefixes("Raynor", track)
    key = "Raynor:infantry_armor"
    for me in (0, 1):
        def pair(mine, other=(1, 0, 0)):
            return (mine, other) if me == 0 else (other, mine)

        def parse(*rows):
            entries = {names[0]+"1": pair((1, 0, 0))}
            entries.update({name+"2": pair(row) for name, row in zip(names, rows)})
            return live.line(entries, me, "Raynor", track)

        def app():
            return SimpleNamespace(_live_lines={}, track_levels={}, _undo={}, _uncertain=set(),
                                   _research={}, _auto_marks={}, _durations={}, track_marks={},
                                   _sync_token=1, _nag={})

        done, idle, pending = (1, 0, 0), (0, 0, 0), (0, 1, 60)
        for bad in ((pending, (0, 1, 4)), (done, pending), (pending, done),
                    ((1, 1, 56),), ((0, 0, 60),), ((0, 1, 0),)):
            state = parse(*bad)
            assert state.bad and state.done == 1 and not state.target and state.seen == {1}
            a = app()
            SyncUI.update_line(a, key, track, 570, parse(pending))
            SyncUI.update_line(a, key, track, 600, state)
            assert key in a._uncertain and a.track_levels[key] == 1 and not a._research
        assert parse(idle, pending, pending) == live.Line(1, 2, 60)
        # 同一条记录中对方先升完。本人随后加速，不能借用队友的完成等级。
        a = app()
        SyncUI.update_line(a, key, track, 600, parse(pending))
        assert a._research[key] == 660
        SyncUI.update_line(a, key, track, 630, parse(idle, (0, 1, 15)))
        assert a._research[key] == 640
        SyncUI.update_line(a, key, track, 660, parse(done))
        assert a.track_levels[key] == 2 and a.track_marks[key] == 640 and not a._research
        # 另一局相同指挥官相同等级，清空旧局速度样本。
        b = app()
        SyncUI.update_line(b, key, track, 645, parse((0, 1, 5)))
        assert b._research[key] == 650 and not b._uncertain
        assert live.line({names[0]+"2": pair(idle, (1, 1, 9))}, me, "Raynor", track) == live.Line(0)

if __name__ == "__main__":
    test_field_owner()
    test_shadow_guard_conflicts()
    test_upgrade_owners()
    test_same_tick_worm()
    test_network_rebuild()
    test_same_tick_guard()
    test_same_tick_griffin()
    test_nova_stock_fixed_point()
    print("双槽技能与攻防冲突、加速完成、同秒手计、暂停、重建、切威望和库存周期校验通过。")
