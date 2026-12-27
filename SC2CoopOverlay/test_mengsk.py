"""国服本地脚本规则的双槽合成复测。绝不以这些样例替代实际蒙斯克同步帧。"""

from dataclasses import replace
from math import inf, nan
from struct import pack, pack_into

import coop_charge, coop_state, imperial, live, mandate, mengsk as m
from spear import MODIFIERS
from test_primal_pack import zone
from test_tychus import binary

MINE = {"1-S2-1-11"}
META = b"1-S2-1-11 Mengsk    1-S2-1-12 Raynor" + bytes(400)
COUNTS = (11, 4, 8, 6, 2, 1, 3, 1, 4, 1)


def raw(
    slot,
    p,
    energy=79,
    *,
    level=15,
    tier=None,
    guard=34,
    propaganda=126,
    issue="",
    charged=2,
    eta=15,
    layout=262,
    separate=False,
):
    """构造两个玩家区、脚本名称/数据和施法单位。对方冷却与本人不同。"""

    def rec(n, other=0):
        return [(c, 0, 0) for c in ([other, n] if slot else [n, other]) + [0, 0]]

    units = {
        k: rec(n, 2)
        for k, n in zip((*m.WEAPONS, "ArtilleryMengsk"), COUNTS[:4], strict=True)
    }
    for key, n in zip(m.GUARDS, COUNTS[4:], strict=True):
        units[key[0]] = rec(n - (len(key) > 1), 1)
        if len(key) > 1:
            units[key[1]] = rec(1)
    for k in (
        "TrooperMengsk",
        "SCVMengsk",
        "RavenMengsk",
        "TrooperMengskWeaponAAPickup",
        "TrooperMengskWeaponImprovedPickup",
        "ThorMengskAAWeapon",
        "BattlecruiserMengskYamato",
    ):
        units[k] = rec(3)
    units.update(
        {
            "CoopCasterMengsk": rec(1),
            "MedivacMengsk": rec(0 if p == 3 else 1),
            "SCV": rec(0, 14),
        }
    )
    ranks = {
        "PlayerCommander": rec(1, 1),
        "RaynorCommander": rec(0, 1),
        "MengskCommander": rec(1),
        "CommanderLevel": rec(level, 15),
        m.STABILIZERS: rec(0, 1),
        mandate.TIER: rec(int(energy // 25) if tier is None else tier),
    }
    if p:
        ranks["CommanderPrestigeMengsk" + live.PRESTIGE["Mengsk"][p - 1]] = rec(1)
    if issue == "prestige":
        ranks["CommanderPrestigeMengsk" + live.PRESTIGE["Mengsk"][p % 3]] = rec(1)
    unit_tag = (27 << 18) | 1
    links = tuple(((18 + x) << 18) | 1 for x in range(8))
    fields = {
        b"ZeratulProphecyArtifactNumber": 840,
        b"ZeratulProphecyCamera": 792,
        b"ZeratulProphecyHintUnit": 832,
        b"ZeratulPlayer": 1117,
        b"Fenix_ChampionAvengingProtocolBuffStackMaxCount": 48,
        b"GlobalCasterUnit": 216,
        b"GlobalCasterUnitSecondary": 280,
        b"SoACasterUnit": 354,
        b"Mengsk_ArtilleryExperimentalStrikeRange": 450,
        b"Mengsk_EnergyRegenRoyalGuard": 454,
        b"Mengsk_EnergyRegenTrooper": 458,
    }
    labels = b"".join(
        mandate.key(coop_state.PREFIX + k) + pack("<II", v, 2)
        for k, v in fields.items()
    )
    labels += mandate.key(b"libCOUI_gv_cU_GPUnit") + pack("<II", 546, 2)
    block = bytearray(1250)
    block[48:76] = coop_state.MARK
    block[796:832] = coop_state.HINTS
    pack_into("<iii", block, 450, 30720, round(guard * 4096), round(propaganda * 4096))
    for base in (216, 354, 546):
        pack_into(
            "<I",
            block,
            base + 4 * (slot + 1),
            unit_tag + int(issue == "panel" and base == 546),
        )
        if issue == "duplicate":
            pack_into("<I", block, base + 4 * (2 - slot), unit_tag)
    u = bytearray(576)
    pack_into("<I", u, 0, unit_tag)
    u[8:20] = pack("<HB", 881, slot + 1) * 2 + bytes(4) + b"\x40\x41"
    u[63:65] = bytes((slot + 1, slot + 1 if issue != "owner" else 2 - slot))
    j = layout
    u[j - 34 : j - 32] = b"\xff\xff"
    pack_into("<I", u, j - 16, round(energy * 4096))
    u[j : j + 48] = MODIFIERS
    u[j + 172 : j + 176] = b"   \x08"
    pack_into("<8I", u, j + 176, *links)
    if issue == "damaged":
        block[51] ^= 1
    if issue == "two":
        u *= 2

    def timer(name, left, period):
        return mandate.key(name) + pack("<III", round(left * 65536), period * 65536, 0)

    charges = bytearray(37)
    debt = 4 - charged
    pack_into("<II", charges, 0, round(8.5 * 65536) if debt else 4096, 4096 * debt)
    pack_into("<II", charges, 17, 60 * 65536 if debt else 4096, debt)
    clock = timer(mandate.NUKE, eta, 300)
    own = (
        clock
        + timer(mandate.STRIKE, 0, 10 if p == 1 else 30)
        + mandate.key(mandate.DRAFT)
        + charges
    )
    if issue == "clock":
        own += clock
    other = timer(mandate.NUKE, 207, 300) + timer(mandate.STRIKE, 9, 30)
    player = zone(other) + zone(own) if slot else zone(own) + zone(other)
    if separate:
        player = zone(b"") * 2
    return META + player + labels + pack("<I", len(block)) + bytes(block + u), {
        "unit": units,
        "entry": ranks,
    }


def frame(tables, slot, p, t=18, **kwargs):
    b, d = raw(slot, p, **kwargs)
    return live.read_frame(b + binary(d), MINE, tables, t)


def global_timer(left=2.0625, period=10, flags=0):
    # 独立构造完整头、互转初始记录和唯一辐射计时。
    morph = bytearray(37)
    for offset in (0, 17):
        pack_into("<I", morph, offset, 4096)
    return (
        b"\xa5" * 17 + b"\xff" * 4 + bytes(8) + pack("<I", 2)
        + mandate.key(b"Abil/SCVMengskMorphTrooper") + morph
        + mandate.key(b"Abil/TrooperMengskMorphSCV") + morph
        + pack("<I", 1) + mandate.key(mandate.STRIKE)
        + pack("<3I", round(left * 65536), period * 65536, flags)
    )


def draft(slot, link=(18 << 18) | 1, debt=3, left=33):
    h = bytearray(35)
    pack_into("<I", h, 0, link)
    for i in (8, 19):
        pack_into("<HB", h, i, 3349, slot + 1)
    pack_into("<I", h, 31, 1)
    payload = bytearray(37)
    pack_into("<II", payload, 0, round(left * 65536), debt * 4096)
    pack_into("<II", payload, 17, 60 * 65536, debt)
    return bytes(h) + mandate.key(mandate.DRAFT) + payload


def linked_meter(tables):
    timer = global_timer()

    def parse(blob, data):
        return live.read_frame(blob + binary(data), MINE, tables, 690).empire.meter

    for slot in range(2):
        own = draft(slot)
        noise = draft(1 - slot, link=0, debt=1)
        for p in range(4):
            b, d = raw(slot, p, separate=True, layout=304)

            good = parse(timer + b + own + noise, d)
            assert good.energy == 79 and good.draft == coop_charge.Stock(1, 4, 33, 60)
            assert good.strike == (2.0625 if p == 1 else None)
            assert parse(b + noise, d).draft is None
            for bad in (
                draft(1 - slot), draft(slot, link=(29 << 18) | 1), own + own,
                own[:21] + bytes((2 - slot,)) + own[22:], own[:31] + bytes(4) + own[35:],
                draft(slot, debt=5), draft(slot, left=60.0625), own[:-1],
            ):
                meter = m.measure(b + bad, d, slot, p).meter
                assert meter.draft is None and meter.energy == 79
            for issue in ("panel", "duplicate", "owner", "damaged", "two"):
                x, _ = raw(slot, p, separate=True, layout=304, issue=issue)
                assert parse(timer + x + own, d) == mandate.Meter(tier=3)
            # 两处都有可核实记录时，冲突不得选其一。
            x, _ = raw(slot, p, layout=304)
            assert parse(x + own, d).draft is None
            assert parse(x + draft(slot, debt=2, left=8.5), d).draft.amount == 2
        b, d = raw(slot, 1, separate=True, layout=304, level=3)
        assert parse(timer + b + own, d).strike is None
        b, d = raw(slot, 1, separate=True, layout=304)
        for bad in (
            timer[1:], timer * 2, timer[:-1], timer[0:34] + b"\0" + timer[35:],
            global_timer(0, 0), global_timer(period=30), global_timer(flags=1),
            global_timer(10.0625), timer + mandate.key(mandate.STRIKE),
        ):
            meter = parse(bad + b + own, d)
            assert meter.strike is None and meter.energy == 79 and meter.draft.amount == 1
        d["entry"]["MengskCommander"][1 - slot] = (1, 0, 0)
        assert not m.measure(timer + b, d, slot, 1)
        b, d = raw(slot, 1, separate=True, layout=303)
        assert parse(timer + b + own, d) == mandate.Meter(tier=3)
    print("Mengsk: linked 304 caster, draft and P1 global timer, duplicate, malformed, dual-slot OK")


def budget():
    for p in (0, 2):
        s = m.demo(p)

        def plan(value, t=0, eta=30, cd=0, period=(0, 0), *, p=p, s=s):
            item = replace(
                s, meter=replace(s.meter, energy=value, nuke=cd, support=period)
            )
            return m.read(item, p, t, eta)

        assert plan(99, 3, 3).reserve == "hold"
        assert plan(99, 0, 6).reserve == "hold"
        assert plan(100, 0, 4.125, 4.0625).reserve == "hold"
        assert plan(100, 0, 4, 4.0625).reserve == "cooldown"
        assert plan(100, 0, 4, 4).reserve == "hold"
        assert plan(100, 35, 0, 0, (160, 125)).reserve == "hold"
        assert plan(100, 34, 151).reserve == "projected"
        assert plan(60, 0, 90).reserve == "short"
        assert plan(77, 0, 30, 0, None).reserve == ""
        assert plan(88, 0, None).reserve == ""
        assert plan(90, 0, inf).reserve == ""
        assert not plan(99, 35.0625).sample
        assert not m.read(s, 1, 10, 20).points
        for bad in (nan, inf, -0.1):
            assert not plan(75, bad).points
            assert coop_charge.project(s.meter.draft, bad) is None
    for p in range(4):
        assert m.cost(p, "dogs") is None
        assert m.cost(p, "draft") == 25
        assert m.cost(p, "strike") == (20 if p == 1 else 25)
        assert m.cost(p, "nuke") == (None if p == 1 else 100)
        for charge in range(1, 5):
            money = max(78, charge * 25)
            assert (
                m.change((money, money), 0, 6, m.cost(p, "dogs", charge))
                == (money - charge * 25,) * 2
            )
        # 49 时选择，50 时施放，按一档扣款，不把选定档位擅自改为二档。
        assert m.change((50, 50), 0, 6, m.cost(p, "dogs", 1)) == (25, 25)
    print(
        "Mengsk: costs, cap, spend at selection tier, 99 / 3+3, cooldown sub-frame and stale boundaries OK"
    )


def matrix(tables):
    for slot in range(2):
        for p in range(4):
            f = frame(tables, slot, p)
            assert (f.cid, f.slot, f.prestige) == ("Mengsk", slot, p)
            s = f.empire
            assert s and s.counts == COUNTS, (s, f)
            assert s.meter.draft.amount == 2 and s.meter.strike == 0
            assert s.meter.nuke == (None if p == 1 else 15)
            assert s.tech == ("missing" if p == 2 else "")
            assert s.meter.energy == 79 and s.meter.support == (34, 126)
            assert m.read(s, p, 8.5, 30).draft.amount == 3
            assert m.read(s, p, 8.4375, 30).draft.amount == 2
            for energy in (0, 19, 20, 24, 25, 49, 50, 74, 75, 99, 100):
                b, d = raw(slot, p, energy=energy)
                got = m.measure(b, d, slot, p)
                assert got.meter.energy == energy
                assert (m.read(got, p, 0, 15).strike_state == "projected") == (
                    energy >= m.cost(p, "strike")
                )
                assert m.measure(b, d, 1 - slot, p) is None
            for issue in ("panel", "duplicate", "owner", "damaged", "two"):
                b, d = raw(slot, p, issue=issue)
                got = m.measure(b, d, slot, p)
                assert got.counts == COUNTS and got.meter.energy is None
                assert m.read(got, p, 0, 20).energy == "75–99"
            for bad in (
                {"tier": 2},
                {"energy": 99.25},
                {"energy": 101},
                {"tier": 6},
            ):
                b, d = raw(slot, p, **bad)
                assert m.measure(b, d, slot, p).meter == mandate.Meter()
            b, d = raw(slot, p, guard=-2)
            assert m.measure(b, d, slot, p).meter.period is None
            b, d = raw(slot, p, issue="clock")
            assert m.measure(b, d, slot, p).meter.nuke is None
            if p:
                assert frame(tables, slot, p, issue="prestige").empire is None
            b, d = raw(slot, p)
            # 6 座完工，3 座建造中。不能把排队的炮作为完工炮使用。
            d["unit"]["ArtilleryMengsk"][slot] = (6, 3, 29.2)
            row = m.measure(b, d, slot, p)
            assert row.counts[3] == 6 and row.building == 3
            assert (
                m.measure(b, d, slot, p, {("unit", "ArtilleryMengsk")}).counts[3]
                is None
            )
            d["unit"]["ArtilleryMengsk"][slot] = (0, 2, 30)
            assert m.read(m.measure(b, d, slot, p), p, 0, 20).strike_state == "empty"
            d["unit"]["TrooperMengskImproved"][slot] = (10, 0, 0)
            d["unit"]["TrooperMengskAA"][slot] = (9, 0, 0)
            d["unit"]["VikingMengskFighter"][slot] = (0, 0, 0)
            d["unit"]["VikingMengskAssault"][slot] = (4, 0, 0)
            got = m.measure(b, d, slot, p)
            assert got.counts[:3] == (10, 4, 9) and got.counts[8] == 4
            assert (
                m.measure(b, d, slot, p, {("unit", "VikingMengskFighter")}).counts[8]
                is None
            )
            d["entry"][m.STABILIZERS][slot] = (0, 1, 15.0)
            assert m.measure(b, d, slot, p).tech == ("research" if p == 2 else "")
            d["unit"]["MedivacMengsk"][slot] = (0, 0, 0)
            assert not m.measure(b, d, slot, p).tech
            for t in (0, 1, 26, 47, 400, 800, 1550, 4200, len(b) - 300):
                assert m.measure(b[:t], d, slot, p).meter.energy is None
            # 删掉尾部填充字节对前面完整的能量字段没有影响。
            assert m.measure(b[:-1], d, slot, p).meter.energy == 79
            tr = imperial.Tracker()
            tr.observe(f)
            for other in (
                replace(f, t=inf),
                replace(f, t=nan),
                replace(f, t=17),
                replace(f, t=40, slot=1 - slot),
            ):
                tr.observe(other)
                assert tr.at == 18 and tr.sample == s
            # 本人的相邻样本已经包含所有消耗，只校正，不再按冷却变化重复扣点。
            for time, money in ((48, 58), (78, 39), (108, 3), (138, 100), (168, 75)):
                next_frame = frame(tables, slot, p, time, energy=money)
                tr.observe(next_frame)
                tr.observe(replace(f, t=time))
                assert tr.sample.meter.energy == money
                assert m.read(tr.sample, p, 0, 20).points == (money, money)
            tr.observe(replace(f, t=180, lines=None))
            assert tr.sample is None
    print(
        "Mengsk: P0-P3, both slots, actual file parser, identities, weapons, 6 guards, unfinished buildings, stale/re-anchor OK"
    )


if __name__ == "__main__":
    import main

    a = main.create(["--test"])
    a.root.withdraw()
    try:
        budget()
        matrix(a.data)
        linked_meter(a.data)
    finally:
        a.shutdown()
