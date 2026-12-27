"""离线测试。构造双人关键帧，不连接游戏，不保存设置。"""

import ctypes
from dataclasses import replace
from types import SimpleNamespace as Event

import battle
import brood_ui
import engine
import live
import main
import petview
import zagara
from test_hierarch import labels, tick
from test_spear import cd
from test_zhcn import choose
from tests071 import row


def sample(
    tables, t=712, slot=0, p=3, ally=False, hero=1, count=20, extra=b"", workers=26
):
    def pair(me, other=0):
        return (me, other, 0, 0) if slot == 0 else (other, me, 0, 0)

    names = b"5-S2-1-7\0Zagara\0" + bytes(22) + b"5-S2-1-8\0Abathur\0"
    units = {
        "Drone": workers,
        "Hive": 1,
        "ZagaraVoidCoop": hero if p != 1 else 0,
        "BanelingNest": 1,
        "ScourgeNest": 1,
        "Baneling": count,
        "BanelingBurrowed": 3,
        "HotSSplitterlingBig": 5,
        "HotSSplitterlingMedium": 66,
        "Scourge": 12,
        "ZagaraCorruptor": 3,
        "InfestedAbomination": 5,
        "InfestedAbominationBurrowed": 1,
    }
    entries = {
        "PlayerCommander": pair(1, 1),
        "ZagaraCommander": pair(1),
        "AbathurCommander": pair(0, 1),
        "ZagaraGroundAttacksLevel1": pair(1),
        "ZergFlyerWeaponsLevel1": pair(1),
    }
    if p:
        entries["CommanderPrestigeZagara" + live.PRESTIGE["Zagara"][p - 1]] = pair(1)
    entries.update({k: pair(int(i != 2), 1) for i, (k, _) in enumerate(zagara.TECH)})
    raw = (
        names
        + b"".join(row(k, pair(n, 9), unit=True) for k, n in units.items())
        + bytes(64)
    )
    raw += b"".join(row(k, v) for k, v in entries.items()) + bytes(64) + extra
    return live.read_frame(raw, {"5-S2-1-8" if ally else "5-S2-1-7"}, tables, t)


def skills(slot, tunnel=12, drop=71):
    return cd(slot, 17, b"Abil/ImpalerDeepBurrow", tunnel, 20) + cd(
        slot, 18, b"ZagaraVoidCoopInfestedPods", drop, 120
    )


def records(tables):
    for slot in (0, 1):
        extra = skills(slot) + skills(1 - slot, 8, 99)
        for p in range(4):
            f = sample(tables, p=p, slot=slot, extra=extra)
            assert f.prestige == p and f.ally == "Abathur"
            assert f.brood.pair == ((6, 3) if p == 2 else (28, 12))
            assert f.brood.cds == ((12, 71) if p == 3 else (None, None))
            assert f.brood.tech == (True, True, False, True)
            assert f.lines["ground_attack"].done == f.lines["air_attack"].done == 1
            assert f.troops.supply == (32, 12)
            assert sample(tables, p=p, slot=slot, ally=True, extra=extra).brood is None
        for wrong in (
            skills(1 - slot),
            skills(slot) * 2,
            skills(slot, 21, 121),
            skills(slot)[:24],
        ):
            assert sample(tables, slot=slot, extra=wrong).brood.cds == (None, None)
        assert sample(tables, slot=slot, hero=0, extra=extra).brood.cds == (None, None)
        assert sample(tables, slot=slot, hero=2).brood is None
        assert sample(tables, slot=slot, count=65535).brood is None
    print(
        "Both slots P0-P3, unit variants, supply, 4 techs, ally and malformed records OK"
    )


def clocks(tables):
    q = zagara.Tracker()

    def left(t):
        s = q.read(3, t)
        return tuple(m.wait for m in s.meters)

    q.mark(3, "drop", 599)
    assert not q.marks
    assert left(0) == (None, 600) and left(595) == (None, 5)
    assert left(604) == (None, None)
    q.mark(3, "tunnel", 700)
    q.mark(3, "drop", 700)
    assert left(700) == (20, 120) and left(700.8) == (20, 120)
    assert left(720) == (0, 100) and left(724) == (None, 96)
    assert not q.read(3, 814).alarm() and q.read(3, 815).alarm()
    assert q.read(3, 815).before_wave(5) and not q.read(3, 815).before_wave(4)
    assert not q.read(3, 815).before_wave(None)
    assert left(820) == (None, 0) and left(824) == (None, None)
    q.mark(3, "undo", 824)
    assert left(720) == (None, None)
    f = sample(tables, extra=skills(0)).brood
    q.observe(830, f, "Abathur")
    q.observe(829, None, "")
    assert left(830) == (12, 71) and left(840) == (2, 61)
    q.mark(3, "tunnel", 840)
    assert left(840) == (20, 61)
    q.observe(841, replace(f, cds=(8, 60)), "Abathur")
    assert left(841) == (8, 60)
    assert left(887) == (None, None) and not q.read(3, 887).abathur
    assert not q.read(1, 842).abathur
    q.observe(890, None, "")
    assert left(890) == (None, None)
    q.observe(900, sample(tables, p=1).brood, "Abathur")
    q.mark(1, "bane", 900)
    q.mark(1, "scourge", 910)
    assert [m.wait for m in q.read(1, 920).meters] == [10, 20]
    assert [m.wait for m in q.read(1, 930).meters] == [30, 10]
    q.observe(931, sample(tables, p=1, workers=40, count=132).brood, "Abathur")
    assert q.read(1, 931).alarm() and not q.read(1, 935).alarm()
    assert not q.marks and all(m.wait is None for m in q.read(1, 932).meters)
    q.observe(950, sample(tables, p=2).brood, "Abathur")
    assert "毒囊爆裂" in q.read(2, 950).explain()
    print(
        "Manual vs sample clocks, first drop and 5s, finite ready, stale, cap, hive cycles OK"
    )


def disrupted(tables):
    tr = zagara.Tracker()
    p1 = sample(tables, p=1).brood
    p3 = sample(tables, p=3).brood
    dead = replace(p3, hero=False)
    tr.observe(570, dead, "")
    tr.observe(590, None, "")
    assert not tr.read(3, 595).alarm()
    tr.observe(596, p3, "")
    assert tr.read(3, 596).alarm()
    tr.mark(3, "drop", 700)
    tr.observe(700, dead, "")
    tr.mark(3, "drop", 700)
    tr.observe(730, p3, "")
    assert tr.read(3, 731).meters[1].wait is None
    tr.mark(3, "drop", 740)
    tr.observe(750, replace(p3, cds=(0, 5.875)), "")
    assert not tr.read(3, 750).before_wave(5.5)
    assert tr.read(3, 750).before_wave(5.875)
    tr.observe(760, replace(p1, supply=149), "")
    tr.mark(1, "bane", 761)
    tr.observe(790, p1, "")
    assert tr.read(1, 791).meters[0].wait is None
    tr.mark(1, "bane", 800)
    tr.observe(830, None, "")
    assert tr.read(1, 890).meters[0].wait is None
    tr.observe(910, p1, "")
    assert tr.read(1, 910).meters[0].wait is None
    tr.mark(1, "bane", 945)
    tr.observe(940, replace(p1, nests=(0, 1)), "")
    tr.observe(950, p1, "")
    assert tr.read(1, 951).meters[0].wait == 24
    tr.mark(3, "drop", 952)
    tr.mark(1, "undo", 953)
    assert tr.read(3, 954).meters[1].wait == 118
    tr.observe(970, p3, "")
    assert tr.read(3, 971).meters[1].wait == 101
    print(
        "Death and revive, partial observations, supply cap, hatching expiry and prestige isolation OK"
    )


def loss(tables):
    events = [{"t": 100, "wave": True}]
    for delta in (19, 20, 45):
        monitor = battle.Loss()
        for t, n in [(85, 20 + 2 * delta), (112, 20)]:
            f = sample(tables, t=t, count=n, p=1)
            f.hostile = {(2, "Zergling"): (1, 10)}
            monitor.observe("天界封锁", f, events)
        assert (monitor.until > 112) == (delta >= 20)
    print("19/20/45 combat supply, including expended banelings OK")


def check_session(a):
    choose(a, "Zagara", 3)
    a._start_game(engine.GameSnapshot(712, "往日神庙-A"))
    try:
        if not a.collapsed:
            a._toggle_collapsed()
        a.apply_live(a._sync_token, sample(a.data, extra=skills(0)))
        assert labels(a, "brood_time") == ("12", "1:11")
        l = a.pet_layout()
        pos = Event(x=l.gx + 22 * l.g, y=l.gy + 100 * l.g)
        assert brood_ui.click(a, pos)
        assert labels(a, "brood_time") == ("20", "1:11")
        a.locked = True
        try:
            assert not brood_ui.click(a, pos)
        finally:
            a.locked = False
        a.apply_live(a._sync_token - 1, sample(a.data, t=713))
        a.apply_live(a._sync_token, sample(a.data, t=700))
        assert a._brood.at == 712
        tick(a, 761)
        assert labels(a, "brood_time") == ("—", "—")
        a.cast("drop")
        assert labels(a, "brood_time") == ("—", "2:00")
        a.cast("undo")
        assert labels(a, "brood_time") == ("—", "—")
        a.cast("drop")
    finally:
        a._end_game()
    assert not a._brood.marks and not a._brood.sample
    print("Real Tk + session: hit, lock, stale, wrong session, undo, reset OK")


def check_demo(a):
    for p in range(4):
        choose(a, "Zagara", p)
        a.enter_demo()
        try:
            assert a._current_prestige_index() == p
            tick(a, 1378)
            assert a._face == "normal"
            if p == 3:
                assert "空投快好了" in tick(a, 1380)[1]
            if p < 3:
                assert labels(a, "brood_count") == (
                    ("×8", "×5") if p == 2 else ("×24", "×16")
                )
                assert len(labels(a, "hatch_time")) == (1, 2, 0)[p]
            assert "战损" in tick(a, 1386)[1] and a._face == "regroup"
            assert (
                "阿巴瑟" in tick(a, 1390.2)[2]
                and "空转" in a._speech[1]
                and a._face == "idle"
            )
            assert "快升好了" in tick(a, 1394)[1]
            assert "反隐" in tick(a, 1397)[2] and a._face == "wave"
            if p != 3:
                continue
            for sizes in [
                (50,) * 4,
                (100,) * 4,
                (145,) * 4,
                (200,) * 4,
                (125, 170, 60, 150),
                (150, 50, 175, 125),
            ]:
                for k, v in zip(petview.SIZES, sizes):
                    a.zoom_vars[k].set(v)
                a.resize_pet()
                for t in (1378, 1380, 1386, 1390.2, 1397, 1412):
                    tick(a, t)
                    l = a.pet_layout()
                    for tag in ("bay", "dial", "time", "avatar", "speech"):
                        x, y, right, bottom = a.pet.bbox(tag)
                        assert (
                            min(x, y) >= -1 and right <= l.w + 1 and bottom <= l.h + 1
                        ), (sizes, tag, (x, y, right, bottom), l)
                    assert labels(a, "speech_text") == a._speech[1:], (
                        sizes,
                        a._speech,
                        labels(a, "speech_text"),
                    )
                tick(a, 1378)
                for x, label in ((22, "深槽虫道"), (120, "感染空投")):
                    a.on_pointer(Event(x=l.gx + x * l.g, y=l.gy + 100 * l.g))
                    assert label in a._speech[1]
                assert tick(a, 1397)[0] == "red"
                a.hover_pet(False)
        finally:
            a.toggle_demo()
    print(
        "P0-P3 demos, four reactions, correct priority, hover, six zoom combinations OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False)
    try:
        records(app.data)
        clocks(app.data)
        disrupted(app.data)
        loss(app.data)
        check_session(app)
        check_demo(app)
    finally:
        app.shutdown()
