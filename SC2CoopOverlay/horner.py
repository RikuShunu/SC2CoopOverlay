"""霍纳与汉。区分在场作战人口和「我的另一半」实际结算的阵营补给。"""

from dataclasses import dataclass
from struct import pack, unpack_from

import probe

# TheHornersStat 按归属分组，飞行和落地均不换阵营。
MATT = {
    "HHWraith": 4,
    "HHVikingFighter": 4,
    "HHVikingAssault": 4,
    "HHBattlecruiser": 10,
    "HHRaven": 2,
    "HHRavenSiegeMode": 2,
}
MIRA = {
    "HHReaper": 1,
    "HHReaperFlying": 1,
    "HHWidowMine": 2,
    "HHWidowMineBurrowed": 2,
    "HHHellion": 2,
    "HHHellionTank": 2,
}
PRESTIGES = (
    "CommanderPrestigeHornerMagMines",
    "CommanderPrestigeHornerStarport",
    "CommanderPrestigeHornerBombingPlatforms",
)
CAP = 100


@dataclass(frozen=True)
class Sample:
    p: int
    matt: int | None
    mira: int | None
    health: float | None
    speed: float | None
    full: bool
    matt_score: int | None = None
    mira_score: int | None = None
    mastery: int | None = None
    unlocked: bool | None = None
    measured: bool = False
    platforms: int | None = None
    galleons: int | None = None
    drones: int | None = None
    burrowed: int | None = None


# LibCOMI_h 的两个 fixed[16] 数组。声明偏移相对本局脚本区，不是文件绝对位置。
_NAMES = {
    b"cM_Fenix_ChampionAvengingProtocolBuffStackMaxCount": -124,
    b"mattFactionSupply": 64,
    b"cM_Horner_BomberPlatforms": 132,
    b"cM_Horner_BomberPlatforms_Ready": 196,
    b"kerriganPsiStrikeEnergyCost": 452,
}
_ANCHOR = pack("<7I", *([20] * 7))
_BAD = object()

# 录像开局的六项精通按此顺序对应玩家区的六个点数，第三项是「我的另一半」。
_TALENTS = (
    "MasteryHornerBomberRadius",
    "MasteryHornerBetterDeathRattle",
    "MasteryHornerMSOBonus",
    "MasteryHornerDoubleSalvageChance",
    "MasteryHornerAirStrikeDistance",
    "MasteryHornerMagMineUpgrades",
)
_MSO = _TALENTS[2]
_HORNER_HEADER = b"\xff" * 8 + pack("<H", 15)  # 指挥官编号，后接等级、精通等级


def _zero_confirmed(blob, slot, p, entries, invalid, count):
    """稀疏升级表可以省略零值。只有本槽的独立点数向量能补证这一项。"""
    if not isinstance(blob, (bytes, bytearray)) or count("PlayerCommander", 1, "entry") != 1:
        return False
    zone = probe.player_zone(blob, slot)
    if not zone:
        return False
    # 玩家区前的可变长段不能用全文件固定地址。只在本槽已验证的技能段前找唯一头。
    anchor = zone[0] - len(zone[1])
    start, end = max(0, anchor - 1200), anchor - 1000
    if end <= start:
        return False
    at = blob.find(_HORNER_HEADER, start, end)
    if at < 0 or blob.find(_HORNER_HEADER, at + 1, end) >= 0:
        return False
    level, mastery_level, *values = unpack_from("<15I", blob, at + len(_HORNER_HEADER))
    points = values[:6]
    if (
        level != 15
        or not 1 <= mastery_level <= 1000
        or any(values[6:12])
        or values[12] != p
        or points[2] != 0
        or not 0 < max(points) <= 30
    ):
        return False
    # 至少有一个正值可独立交叉验证。任意缺失的正值、损坏项或矛盾都保持未知。
    for key, n in zip(_TALENTS, points):
        if ("entry", key) in invalid:
            return False
        if (n or key in entries) and count(key, 30, "entry") != n:
            return False
    return True


def _scores(blob, slot):
    """唯一脚本区、预期相对位置、32 个组句柄和邻近常量均须吻合。"""
    if blob is None:
        return None
    if not isinstance(blob, (bytes, bytearray)):
        return _BAD
    prefix = b"libCOMI_gv_"
    mira = probe.script_offset(blob, prefix + b"miraFactionSupply")
    if (
        not mira
        or mira < 124
        or any(
            probe.script_offset(blob, prefix + name) != mira + delta
            for name, delta in _NAMES.items()
        )
    ):
        return _BAD
    base = None
    pos = mira - 124 + 4
    while (hit := blob.find(_ANCHOR, pos)) >= 0:
        pos = hit + 1
        start = hit + 124 - mira
        size = unpack_from("<I", blob, start - 4)[0]
        if not mira + 456 <= size <= len(blob) - start:
            continue
        here = start + mira
        groups = unpack_from("<32I", blob, here + 132)
        if (
            not groups[0]
            or groups != tuple(range(groups[0], groups[0] + 32))
            or unpack_from("<I", blob, here + 452)[0] != 35 * 4096
        ):
            continue
        if base is not None:
            return _BAD
        base = here
    if base is None:
        return _BAD
    values = unpack_from("<32I", blob, base)
    owner = slot + 1
    if any(v for i, v in enumerate(values) if i not in (owner, owner + 16)):
        return _BAD
    matt, mira = values[owner + 16], values[owner]
    if matt % 4096 or mira % 4096 or max(matt, mira) > 200 * 4096:
        return _BAD
    return matt // 4096, mira // 4096


def measure(data, slot, p, invalid=()) -> Sample | None:
    if (
        type(slot) is not int
        or slot not in (0, 1)
        or type(p) is not int
        or p not in (0, 1, 2, 3)
        or not isinstance(data, dict)
        or not isinstance(data.get("entry"), dict)
        or not isinstance(data.get("unit"), dict)
    ):
        return None

    def count(key, limit, table="unit", index=slot):
        row = data[table].get(key)
        if (
            (table, key) in invalid
            or not isinstance(row, (tuple, list))
            or len(row) != 4
        ):
            return None
        cell = row[index]
        if not isinstance(cell, (tuple, list)) or len(cell) != 3:
            return None
        # 单位表只验证第一项。升级与威望必须是已生效的独立记录。
        if table == "entry" and (
            type(cell[1]) is not int
            or type(cell[2]) not in (int, float)
            or any(cell[1:])
        ):
            return None
        n = cell[0]
        return n if type(n) is int and 0 <= n <= limit else None

    if [count("HornerCommander", 1, "entry", i) for i in range(4)] != [
        int(i == slot) for i in range(4)
    ]:
        return None
    for i, key in enumerate(PRESTIGES, 1):
        if ("entry", key) in invalid:
            return None
        if (key in data["entry"] or i == p) and count(key, 1, "entry") != int(i == p):
            return None

    def absent(key):
        return key not in data["unit"] and ("unit", key) not in invalid

    def army(roster):
        # 关键帧是稀疏表，从未出现的形态往往没有行。只汇总实际观察到的
        # 数量；缺行时必须另有脚本分数吻合才能确认零值或加成。
        total = 0
        for uid, cost in roster.items():
            if absent(uid):
                continue
            n = count(uid, 200 // cost)
            if n is None:
                return None
            total += n * cost
        return total

    matt, mira = army(MATT), army(MIRA)
    if (matt or 0) + (mira or 0) > 200 or not any(
        key.startswith("HH") for key in data["unit"] if isinstance(key, str)
    ):
        return None
    cap = 2 if p == 2 else 5
    platforms = count("HHBomberPlatform", 100 if p == 3 else 10)
    hull, built = (
        count("HHMercStarportNoArmy", cap),
        count("HHMercStarportUpgraded", cap),
    )
    hull_bad = hull is None and not absent("HHMercStarportNoArmy")
    built_bad = built is None and not absent("HHMercStarportUpgraded")
    total = (hull or 0) + (built or 0)
    galleons_ok = not (hull_bad or built_bad or total > cap)
    galleons = total if galleons_ok and (total or None not in (hull, built)) else None
    drones = count("HHGriffon", 6 * cap)
    buried = count("HHWidowMineBurrowed", 100)
    rank = count("CommanderLevel", 15, "entry")
    buff = count("HHSOBuff", 1, "entry")
    mastery = count(_MSO, 30, "entry")
    unlocked = None
    if rank and buff == int(rank == 15):
        unlocked = bool(buff)
    if (
        unlocked
        and _MSO not in data["entry"]
        and _zero_confirmed(data.get("blob"), slot, p, data["entry"], invalid, count)
    ):
        mastery = 0

    # 平台占马特 2 点。HHMercStarportCargo 只存在一帧，不能拿它统计已装机库。
    # 机库行为耗 3，脚本对带行为却读到零消耗的炮舰有计 6 的单独分支。
    ms = hs = None
    workers = count("HHSCV", 200)
    if (matt or 0) + (mira or 0) + 2 * (platforms or 0) + (workers or 0) > 200:
        return None
    pair = _scores(data.get("blob"), slot)
    if pair is not None and pair is not _BAD:
        raw_matt, raw_mira = pair
        if (
            matt is not None
            and (platforms is not None or absent("HHBomberPlatform"))
            and raw_matt == matt + 2 * (platforms or 0)
        ):
            ms = raw_matt
        if mira is not None and galleons_ok:
            extra = raw_mira - mira
            if 0 <= extra <= 6 * (built or 0) and extra % 3 == 0:
                hs = raw_mira
    measured = ms is not None and hs is not None
    if ms is None and not matt and any(absent(k) for k in MATT):
        matt = None
    if hs is None and not mira and any(absent(k) for k in MIRA):
        mira = None
    if pair is None:
        # 没有脚本块时只估算完整、无歧义的一侧，不触发双满。
        if (
            matt is not None
            and platforms is not None
            and all(not absent(k) for k in MATT)
        ):
            ms = matt + 2 * platforms
        if mira is not None and galleons == 0 and all(not absent(k) for k in MIRA):
            hs = mira

    def bonus(score):
        if not unlocked or mastery is None or score is None:
            return None
        return min(CAP, score) * (100 + mastery) / 200

    health, speed = bonus(hs), bonus(ms)
    full = (
        measured
        and health is not None
        and speed is not None
        and ms >= CAP
        and hs >= CAP
    )
    return Sample(
        p,
        matt,
        mira,
        health,
        speed,
        full,
        ms,
        hs,
        mastery,
        unlocked,
        measured,
        platforms,
        galleons,
        drones,
        buried,
    )
