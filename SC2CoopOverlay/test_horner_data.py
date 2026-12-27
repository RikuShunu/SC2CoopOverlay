"""霍纳与汉。合成同一局的双人表和脚本变量区，不访问个人设置。"""

from itertools import product
from struct import pack, pack_into

import horner
import probe


def _blob(slot, matt, mira, *, duplicate=False, broken=False, stray=False):
    # 独立构造声明、全局块和两侧阵营数组，偏移与游戏帧的绝对文件位置无关。
    offsets = {
        b"cM_Fenix_ChampionAvengingProtocolBuffStackMaxCount": 132,
        b"miraFactionSupply": 256,
        b"mattFactionSupply": 320,
        b"cM_Horner_BomberPlatforms": 388,
        b"cM_Horner_BomberPlatforms_Ready": 452,
        b"kerriganPsiStrikeEnergyCost": 708,
    }
    decl = bytearray()
    for key, offset in offsets.items():
        name = b"libCOMI_gv_" + key
        decl += pack("<BH", 1, len(name)) + name + pack("<II", offset, 2)
    block = bytearray(740)
    pack_into("<7I", block, 132, *([20] * 7))
    pack_into("<32I", block, 388, *range(2200, 2232))
    pack_into("<I", block, 708, 35 * 4096)
    pack_into("<I", block, 256 + (slot + 1) * 4, round(mira * 4096))
    pack_into("<I", block, 320 + (slot + 1) * 4, round(matt * 4096))
    if stray:
        pack_into("<I", block, 320 + (2 - slot) * 4, 100 * 4096)
    if broken:
        pack_into("<I", block, 388 + 4, 3)
    part = pack("<I", len(block)) + block
    return bytes(decl + part * (2 if duplicate else 1))


def _row(slot, value, other=0):
    return [
        (value if i == slot else other if i == 1 - slot else 0, 0, 0.0)
        for i in range(4)
    ]


def payload(slot=0, p=0, mastery=30):
    """供界面测试使用的双满样本。两支队伍各 100，队友的单位不得串入。"""
    entry = {
        "PlayerCommander": _row(slot, 1, 1),
        "HornerCommander": _row(slot, 1),
        "CommanderLevel": _row(slot, 15, 10),
        "HHSOBuff": _row(slot, 1),
        "MasteryHornerMSOBonus": _row(slot, mastery),
    }
    if p:
        entry[horner.PRESTIGES[p - 1]] = _row(slot, 1)
    unit = {k: _row(slot, 0, 3) for k in (*horner.MATT, *horner.MIRA)}
    for key, value in {
        "HHBattlecruiser": 10,
        "HHReaper": 100,
        "HHSCV": 0,
        "HHBomberPlatform": 0,
        "HHMercStarportNoArmy": 0,
        "HHMercStarportUpgraded": 0,
        "HHGriffon": 0,
    }.items():
        unit[key] = _row(slot, value)
    return {"unit": unit, "entry": entry, "blob": _blob(slot, 100, 100)}


def sample(slot=0, p=0, mastery=30):
    result = horner.measure(payload(slot, p, mastery), slot, p)
    assert result and result.measured and result.full
    return result


def test_slots():
    for slot, p, points in product(range(2), range(4), (0, 15, 30)):
        s = sample(slot, p, points)
        assert (s.p, s.matt, s.mira) == (p, 100, 100)
        assert s.health == s.speed == 50 + points / 2
        data = payload(slot, p, points)
        assert horner.measure(data, 1 - slot, p) is None
        assert horner.measure(data, slot, (p + 1) % 4) is None
        data["entry"]["CommanderPrestigeHornerMagMinesMastery"] = _row(slot, 1)
        assert horner.measure(data, slot, p) == s
        data["entry"]["HornerCommander"] = _row(slot, 1, 1)
        assert horner.measure(data, slot, p) is None
    for bad in (True, False, None, 1.0, -1, 4, "1"):
        assert horner.measure(payload(), bad, 0) is None
        assert horner.measure(payload(), 0, bad) is None


def test_forms():
    for slot, p in product(range(2), range(4)):
        data = payload(slot, p)
        for key in (*horner.MATT, *horner.MIRA):
            data["unit"][key] = _row(slot, 1, 100)
        data["unit"]["HHMercStarportUpgraded"] = _row(slot, 2)
        data["unit"]["HHBomberPlatform"] = _row(slot, 2)
        data["unit"]["HHGriffon"] = _row(slot, 12)
        data["unit"]["HHMercStarportCargo"] = _row(slot, 1)
        data["unit"]["HHBomber"] = _row(slot, 2)
        data["unit"]["HHWraith_SpawnerUnit"] = _row(slot, 8)
        data["blob"] = _blob(slot, 30, 16)
        s = horner.measure(data, slot, p)
        assert (s.matt, s.mira, s.matt_score, s.mira_score) == (26, 10, 30, 16)
        assert (s.platforms, s.galleons, s.drones, s.burrowed) == (2, 2, 12, 1)
        assert s.measured and not s.full and (s.health, s.speed) == (10.4, 19.5)
        del data["blob"]
        s = horner.measure(data, slot, p)
        assert s.health is None and s.speed == 19.5 and not s.measured


def test_caps():
    data = payload()
    for matt, mira in ((80, 40), (40, 80), (100, 99), (98, 102), (102, 98)):
        data["unit"]["HHBattlecruiser"] = _row(0, 0)
        data["unit"]["HHRaven"] = _row(0, matt // 2)
        data["unit"]["HHReaper"] = _row(0, mira)
        data["blob"] = _blob(0, matt, mira)
        s = horner.measure(data, 0, 0)
        assert s.measured and not s.full
        assert s.speed == min(matt, 100) * 130 / 200
        assert s.health == min(mira, 100) * 130 / 200
    data = payload()
    data["unit"]["HHReaper"] = _row(0, 101)
    assert horner.measure(data, 0, 0) is None
    data = payload()
    del data["blob"]
    s = horner.measure(data, 0, 0)
    assert s.health == s.speed == 65 and not s.measured and not s.full


def test_unknown():
    for key, n in (
        ("MasteryHornerMSOBonus", 31),
        ("HHSOBuff", 0),
        ("CommanderLevel", 14),
    ):
        data = payload()
        data["entry"][key] = _row(0, n)
        s = horner.measure(data, 0, 0)
        assert not s.full and s.speed is s.health is None
        del data["entry"][key]
        assert not horner.measure(data, 0, 0).full
    for table, key in (
        ("unit", "HHReaperFlying"),
        ("unit", "HHRavenSiegeMode"),
        ("unit", "HHMercStarportUpgraded"),
        ("unit", "HHBomberPlatform"),
        ("entry", "MasteryHornerMSOBonus"),
        ("entry", "HHSOBuff"),
    ):
        data = payload()
        assert not horner.measure(data, 0, 0, {(table, key)}).full
        for row in (None, [], [None] * 4, _row(0, True), _row(0, -1)):
            data[table][key] = row
            assert not horner.measure(data, 0, 0).full
        del data[table][key]
        if table == "entry":
            assert not horner.measure(data, 0, 0).full
    data = payload()
    for blob in (
        b"",
        data["blob"][:-1],
        _blob(1, 100, 100),
        _blob(0, 100, 100, duplicate=True),
        _blob(0, 100, 100, broken=True),
        _blob(0, 100, 100, stray=True),
        _blob(0, 100, 99.5),
        _blob(0, 100, 101),
        _blob(0, 98, 100),
    ):
        data["blob"] = blob
        s = horner.measure(data, 0, 0)
        assert not s.full and not s.measured and None in (s.health, s.speed)


def test_sparse():
    # 没生产过的形态通常没有单位行。可核对实际出现的单位，不能补造双满。
    for slot, p in product((0, 1), range(4)):
        data = payload(slot, p)
        units = data["unit"] = {
            "HHBattlecruiser": _row(slot, 10),
            "HHReaper": _row(slot, 100),
        }
        s = horner.measure(data, slot, p)
        assert s.full and s.measured and s.health == s.speed == 65
        assert s.drones is s.galleons is s.platforms is None
        del units["HHReaper"]
        s = horner.measure(data, slot, p)
        assert not s.full and s.health is None and s.mira is None
        del data["blob"]
        s = horner.measure(data, slot, p)
        assert s.matt == 100 and s.mira is s.health is s.speed is None
        units["HHBattlecruiser"] = _row(slot, 9)
        units["HHBomberPlatform"] = _row(slot, 5)
        units["HHMercStarportUpgraded"] = _row(slot, 1)
        units["HHWidowMineBurrowed"] = _row(slot, 47)
        data["blob"] = _blob(slot, 100, 100)
        s = horner.measure(data, slot, p)
        assert s.full and (s.matt, s.mira, s.burrowed) == (90, 94, 47)
        del units["HHMercStarportUpgraded"]
        assert not horner.measure(data, slot, p).full
        del units["HHBomberPlatform"]
        assert horner.measure(data, slot, p).speed is None
        data = payload(slot, p)
        data["entry"]["CommanderLevel"] = _row(slot, 14)
        data["entry"]["HHSOBuff"] = _row(slot, 0)
        s = horner.measure(data, slot, p)
        assert s.unlocked is False and s.health is s.speed is None and not s.full


def frame_blob(slot=0, p=0, mastery=30, *, ring=None):
    """可交给 live.read_frame 的合成二人局，霍纳与汉一侧使用虚构编号 5-S2-1-7。"""

    def row(name, values, stride):
        block = bytearray(stride - 4)
        block[-309] = 1
        block[-113:-105] = pack("<4H", *(v[0] for v in values))
        block[-3:] = pack("<BH", 1, len(name))
        return bytes(block) + name.encode() + b"hB00"

    test = payload(slot, p, mastery)
    if ring is not None:
        matt, mira = ring
        assert matt % 4 == 0
        test["unit"]["HHBattlecruiser"] = _row(slot, 0)
        test["unit"]["HHWraith"] = _row(slot, matt // 4)
        test["unit"]["HHReaper"] = _row(slot, mira)
        test["unit"]["HHSCV"] = _row(slot, 20)
        test["blob"] = _blob(slot, matt, mira)
    test["entry"]["ArtanisCommander"] = _row(1 - slot, 1)
    blob = b"5-S2-1-7\0Horner\0" + bytes(28) + b"5-S2-1-8\0Artanis\0" + bytes(100)
    blob += b"".join(row(n, values, 1433) for n, values in test["unit"].items())
    blob += bytes(24) + b"".join(
        row(n, values, 313) for n, values in test["entry"].items()
    )
    return blob + test["blob"]


def test_sparse_mastery():
    """本人槽独立向量明确为零，才允许把稀疏表缺项补回。"""
    from test_hh_systems import zone

    names = (
        "MasteryHornerBomberRadius", "MasteryHornerBetterDeathRattle",
        "MasteryHornerMSOBonus", "MasteryHornerDoubleSalvageChance",
        "MasteryHornerAirStrikeDistance", "MasteryHornerMagMineUpgrades",
    )
    for slot, p in product(range(2), range(4)):
        def make(*, owner=slot, commander=15, rank=15, mastery=246, prestige=p,
                 points=(0, 30, 0, 30, 0, 30), guard=0, duplicate=False):
            data = payload(slot, p)
            del data["entry"][names[2]]
            for key, n in zip(names, points):
                if n and key != names[2]:
                    data["entry"][key] = _row(slot, n)
            head = b"\xff" * 8 + pack(
                "<H15I", commander, rank, mastery, *points, guard, 0, 0, 0, 0, 0, prestige
            )
            pair = bytearray(bytes(1200) + zone(b"") * 2)
            start = 1200 + owner * len(zone(b"")) - 1071
            pair[start:start + len(head)] = head
            if duplicate:
                pair[start - 90:start - 90 + len(head)] = head
            data["blob"] += pair
            return data

        def unknown(data, invalid=()):
            s = horner.measure(data, slot, p, invalid)
            assert s and s.measured and s.mastery is s.health is s.speed is None

        for points in ((0, 30, 0, 30, 0, 30), (30, 0, 0, 30, 10, 20)):
            s = horner.measure(make(points=points), slot, p)
            assert s and s.full and s.mastery == 0 and s.health == s.speed == 50
        for bad in (
            make(owner=1-slot), make(commander=19), make(rank=14), make(mastery=0),
            make(prestige=(p+1)%4), make(guard=1), make(duplicate=True),
            make(points=(0,30,1,29,0,30)), make(points=(0,)*6),
            make(points=(0,31,0,30,0,30)), make(points=(30,)*6),
        ):
            unknown(bad)
        for key in (*names, "PlayerCommander"):
            unknown(make(), {("entry", key)})
        for cell in (0, 10, 30):
            data = make()
            data["entry"][names[1]] = _row(1-slot, cell)
            unknown(data)
        for key in (names[1], "PlayerCommander"):
            data = make()
            del data["entry"][key]
            unknown(data)
        data = make()
        data["entry"][names[2]] = _row(slot, 31)
        unknown(data)
        del data["entry"][names[2]]
        data["blob"] = _blob(slot, 100, 100)
        unknown(data)


def test_binary():
    import engine
    import live

    tables = engine.Tables()
    for slot, p in product(range(2), range(4)):
        blob = frame_blob(slot, p)
        invalid = set()
        data = probe.records(blob, invalid=invalid)
        data["blob"] = blob
        assert horner.measure(data, slot, p, invalid) == sample(slot, p)
        frame = live.read_frame(blob, {"5-S2-1-7"}, tables, 500)
        assert frame.slot == slot and frame.couple == sample(slot, p)
        ally = live.read_frame(blob, {"5-S2-1-8"}, tables, 500)
        assert ally.slot == 1 - slot and ally.couple is None


if __name__ == "__main__":
    test_slots()
    test_forms()
    test_caps()
    test_unknown()
    test_sparse()
    test_sparse_mastery()
    test_binary()
    print("Horner slots, prestiges, scoring, mastery and verified dual caps OK")
