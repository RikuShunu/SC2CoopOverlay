"""合成无名施法器、玩家冷却、共享资源与防核风险，不依赖游戏、私人存档或录像。"""

import ctypes
from struct import pack, pack_into
from unittest.mock import patch

import alarak
import engine
import kerrigan
import live
import main
import nova
import nuclear
import spear
import test_karax
import test_vorazun
from test_hierarch import tick
from test_nova import econ, key, stock
from test_spear import cd, obj
from test_zhcn import choose


def anonymous(slot, energy, base, short=False, distance=262):
    x = bytearray(obj(slot, energy, base, short))
    x[223:235] = bytes(12)
    del x[206 : 206 + (286 if short else 290) - distance]
    return bytes(x)


def casters(tables):
    for slot in (0, 1):
        for distance in (258, 262, 270):

            def unnamed(*args, distance=distance):
                return anonymous(*args, distance=distance)

            with (
                patch.object(test_karax, "obj", unnamed),
                patch.object(test_vorazun, "obj", unnamed),
            ):
                for p in range(4):
                    v = test_vorazun.frame(tables, slot, p).eclipse
                    assert (v.energy, v.pylon, v.guard, v.stop) == (21, 8, 115, 31)
                    k = test_karax.snapshot(tables, slot, p).forge
                    assert k.power and k.power.energy == 270
                assert (
                    test_karax.snapshot(tables, slot, foreign=True).forge.power is None
                )
                assert (
                    test_vorazun.frame(tables, slot, 3, missing=True).eclipse.energy
                    is None
                )
                assert (
                    test_vorazun.frame(tables, slot, 3, dupe=True).eclipse.energy
                    is None
                )
            x = anonymous(slot, 180, 30, distance=distance)
            assert not spear.caster(x, slot, 290)
            assert not spear.caster(x, 1 - slot, 290, anonymous=True)
            assert not spear.caster(x, slot, 179, anonymous=True)
            assert not spear.caster(x[:-160], slot, 290, anonymous=True)
            assert not spear.caster(x + x, slot, 290, anonymous=True)
            for i in (10, 13, 63, 64):
                b = bytearray(x)
                b[i] = 2 - slot
                assert not spear.caster(b, slot, 290, anonymous=True)


def prestiges():
    for cid, keys in live.PRESTIGE.items():
        for slot in (0, 1):
            names = ["CommanderPrestige" + cid + tag for tag in keys]
            row = [(int(slot == i), 0, 0) for i in range(4)]
            assert live.get_prestige({}, cid, slot) == 0
            for p, k in enumerate(names, 1):
                assert live.get_prestige({k: row}, cid, slot) == p
                assert live.get_prestige({k: row}, cid, 1 - slot) == 0
                assert live.get_prestige({}, cid, slot, {("entry", k)}) is None
            assert live.get_prestige({k: row for k in names}, cid, slot) is None
    assert (
        live.get_prestige(
            {}, "Nova", 0, {("entry", "CommanderPrestigeNovaBioStarportFirst")}
        )
        == 0
    )


def networks():
    name = b"Abil/BuildNydusCanal"
    data = {
        "unit": {"Drone": [(18, 0, 0)] * 4, "NydusNetwork": [(2, 0, 0)] * 4},
        "entry": {"VoidCoopGreaterNydusWorm": [(1, 0, 0)] * 4},
        "created": {},
    }
    for slot in (0, 1):
        left = cd(slot, 52, name, 12, 60)
        right = cd(slot, 75, name, 0, 0)
        foreign = cd(1 - slot, 80, name, 43, 60)
        sample = kerrigan.measure(data, slot, left + right + foreign)
        assert sample.networks == (12, 0)
        tr = kerrigan.Tracker()
        tr.observe(630, sample)
        assert tr.view(630, 3, {}).worm == "1/2"
        assert tr.view(642, 3, {}).worm == "2/2"
        assert tr.view(676, 3, {}).worm == "—/—"
        assert tr.view(630, 1, {}).worm is None
        for raw in (
            left + foreign,
            left + left,
            left + right + cd(slot, 76, name, 0, 0),
            right + cd(slot, 55, name, 0, 30),
        ):
            assert kerrigan.measure(data, slot, raw).networks is None


def first_recall():
    for slot in (0, 1):
        units = {
            "Probe": [(1, 0, 0)] * 4,
            "SOAMothershipv4": [(int(slot == i), 0, 0) for i in range(4)],
        }

        def check(raw, slot=slot, units=units):
            return alarak.measure(raw, {"unit": units}, slot, 3, "Tychus").wait

        name = b"Abil/AlarakMothershipMassRecall"
        first = cd(slot, 77, name, 0, 0)
        assert check(first) == 0
        assert check(first * 2) is None
        assert check(cd(1 - slot, 77, name, 0, 0)) is None
        assert check(cd(slot, 77, name, 1, 0)) is None
        assert check(cd(slot, 77, name, 0, 90)) is None
        assert check(cd(slot, 77, name, 30, 60)) == 30
        units.pop("SOAMothershipv4")
        assert check(first) is None


def player_data():
    def spell(name, left, period):
        return key(b"Abil/KerriganVoidCoop" + name) + pack(
            "<III", round(left * 65536), period * 65536, 0
        )

    pair = spell(b"EconDrop", 64.125, 96) + spell(b"CrushingGripWave", 114.375, 144)
    k = bytearray(econ(3, True))
    k[10:490] = pair.ljust(480, bytes(1))
    other = econ(3, False)
    for s, blob in enumerate((k + other, other + k)):
        cd = kerrigan._cooldowns(blob, s)
        assert cd == ((64.125, 96), (114.375, 144))
        assert kerrigan._cooldowns(blob, 1 - s) is None
        assert kerrigan._cooldowns(blob.replace(pair, pair * 2), s) is None
        assert (
            kerrigan._cooldowns(
                blob.replace(pair, spell(b"EconDrop", 123, 96) + pair[44:]), s
            )
            is None
        )
        tracker = kerrigan.Tracker()
        tracker.observe(720, kerrigan.Sample(2, 0, 0, True, True, 2, cd))

        def view(t, tracker=tracker):
            return tracker.view(t, 3, {})

        assert (view(720).aura.hi, view(720).wave.hi) == (65, 115)
        assert view(723).aura.hi == 62 and view(723).wave.hi == 112
        assert view(766).aura.source != "实测冷却"
        tracker.cast("aura", 730)
        assert view(731).aura.hi == 95
        tracker.observe(
            750, kerrigan.Sample(2, 0, 0, True, True, 2, ((0, 96), (4, 144)))
        )
        assert view(750).aura.label == "✓" and view(750).alarm(None) == "定身波快好了"
    cash = bytearray(econ(1, True))
    pack_into("<2q", cash, 490 + 2561, 580, 150)
    b = cash + other
    assert nova.block(b, 0) is None and nova.block(b, 0, shared=True)[:2] == (580, 1200)
    ally = {"KerriganCommander": [(0, 0, 0), (1, 0, 0)]}
    assert nova.measure(b, ally, 0, 1, set()).minerals == 580
    assert nova.measure(b, {}, 0, 1, set()).minerals is None
    pack_into("<q", b, 490 + 2561 + 8, 151)
    bad = nova.measure(b, ally, 0, 1, set())
    assert bad.minerals is None and bad.strike == 17


def nova_refund():
    pair = bytearray(econ(1, True) + econ(1, False))
    fields = 490 + 2561
    pack_into("<q", pair, fields + 24 * 8, 800)
    entries = {nova.COST: [(30, 0, 0), (10, 0, 0)]}
    s = nova.measure(pair, entries, 0, 1, set())
    assert (s.minerals, s.rate) == (500, 1200)
    assert nova.measure(pair, {}, 0, 1, set()).minerals is None
    pack_into("<q", pair, fields + 24 * 8, 801)
    assert nova.measure(pair, entries, 0, 1, set()).minerals is None
    for link in (nova.LIFT, nova.STRIKE):
        for slot in (0, 1):
            raw = cd(slot, 41, link, 3.5, 5)
            assert nova._cooldown(raw, b"", slot, link, 30) == 3.5
            assert nova._cooldown(raw, b"", 1 - slot, link, 30) is None
    import griffin

    assert griffin.budget(2, 900, 0, 700, 1, 0, (10, 14))[1] == "第二波赶不上"
    assert griffin.budget(2, 900, 0, 700, 1, 0, (10, 15))[1] == "可空运转场"


def nova_first():
    link = "StarportTrainRavenNova"
    opening = stock(link, count=1, left=269, period=300)
    assert nova.charge(opening, link, first=True) == (1, 269)
    assert nova.charge(opening, link) == (None, None)
    assert nova.charge(opening + opening, link, first=True) == (None, None)
    assert nova.charge(stock(link, left=301, period=300), link, first=True) == (
        None,
        None,
    )
    for slot in (0, 1):
        start = cd(slot, 75, nova.STRIKE, 90, 120)
        assert nova._cooldown(start, b"", slot, nova.STRIKE, 30) == 90
        assert nova._cooldown(start, b"", 1 - slot, nova.STRIKE, 30) is None
        attack = cd(slot, 76, nova.STRIKE, 26, 26).replace(
            pack("<II", 26 * 65536, 26 * 65536), pack("<II", 26 * 65536, 1744896)
        )
        lock = cd(slot, 77, nova.LIFT, 4.375, 5)
        dummy = cd(slot, 78, b"Abil/NovaGriffinBombingRunTargetingDummy", 0, 1)[
            :-4
        ] + pack("<I", 16384)
        assert nova._cooldown(attack, b"", slot, nova.STRIKE, 30) is None
        assert nova._cooldown(attack + dummy + lock, b"", slot, nova.STRIKE, 30) == 26
        assert nova._cooldown(attack + dummy + lock, b"", slot, nova.LIFT, 120) == 4.375
        assert (
            nova._cooldown(attack + attack + dummy, b"", slot, nova.STRIKE, 30) is None
        )


def risk(app):
    def sample(g, n, invalid=()):
        values = {"Ghost": g, "Nuke": n}
        units = {k: [(v, 0, 0) for v in vals] for k, vals in values.items()}
        return nuclear.sample({"unit": units, "created": values}, invalid)

    g = (4, 1, 7, 0)
    n = (1, 1, 1, 0)
    assert not sample(g, (1, 1, 0, 0))
    assert sample(g, (1, 1, 0, 1)) == ()
    assert sample(g, n, {("unit", "Nuke")}) is None
    assert sample(g, (1, 1, 300, 0)) is None
    contacts = sample(g, n)
    assert contacts == (nuclear.Contact(2, 7, 1, 7, 1),)
    tr = nuclear.Tracker()
    tr.observe(630, live.Frame(630, None).contacts)
    assert tr.at == tr.until == -1 and not tr.level(630)
    tr.observe(660, contacts)
    tr.observe(665, None)
    tr.observe(664, ())
    tr.observe(665, ())
    assert tr.at == 660 and tr.until == 668
    assert [tr.level(t) for t in (659, 660, 668, 705, 706)] == [0, 2, 1, 1, 0]
    tr.observe(690, contacts)
    assert tr.level(690) == 1
    tr.observe(720, sample((2, 1, 9, 0), n))
    assert tr.level(720) == 2
    tr.observe(750, ())
    assert not tr.level(750)
    choose(app, "Vorazun", 3)
    app._start_game(engine.GameSnapshot(720, "虚空降临"))
    if not app.collapsed:
        app._toggle_collapsed()
    f = test_vorazun.frame(app.data, 1, 3)
    f.contacts = contacts
    app.apply_live(app._sync_token + 1, f)
    assert not app._nuclear.level(720)
    app.apply_live(app._sync_token, f)
    tick(app, 720)
    assert "防核" in app._message and app.pet.find_withtag("nuclear")
    tick(app, 729)
    assert app.pet.find_withtag("nuclear")
    app.game_time = 750
    app.apply_live(app._sync_token, live.Frame(750, None))
    tick(app, 750)
    assert app._nuclear.at == 720 and app.pet.find_withtag("nuclear")
    tick(app, 766)
    assert not app.pet.find_withtag("nuclear")
    app._end_game()
    assert not app._nuclear.level(720)
    app._start_game(engine.GameSnapshot(179, "往日神庙"))
    app.preferences["unseen"].set(True)
    app.apply_live(app._sync_token, live.Frame(
        179, None, cid="Vorazun", lines={}, prestige=3, contacts=contacts
    ))
    tick(app, 179)
    assert app._speech[0] == "red" and "15秒" in app._speech[1]
    assert "带反隐" in app._speech[2] and "防核" in app._message
    assert app.pet.find_withtag("nuclear")
    app.game_time = 180
    app.apply_live(app._sync_token, live.Frame(180, None, contacts=()))
    tick(app, 180)
    assert not app.pet.find_withtag("nuclear")
    app.preferences["unseen"].set(False)
    app._end_game()


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    prestiges()
    first_recall()
    networks()
    player_data()
    nova_refund()
    nova_first()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        casters(a.data)
        risk(a)
    finally:
        a.shutdown()
    print("双槽 × 18 位威望、三种无名结构、两项技能、经济校验及防核提示通过")
