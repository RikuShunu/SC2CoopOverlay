"""诺娃本人槽位。只读现有关键帧，不握持原始字节，不按在场部队猜库存。"""

import struct
from dataclasses import dataclass, replace

import balance
import coop_state
import mandate
import probe

COST = "MasteryNovaGriffinCost"
NUKE = "MasteryNovaNukeAndHoloDecoyCooldown"
FIRST = {"兵营": "Barracks", "重工厂": "Factory", "星港": "Starport"}
STRIKE = b"Abil/NovaGriffinBombingRunActivate"
LIFT = b"Abil/NovaGriffinTransportLoadUnits"
PERIOD = 150
MAX_STOCK = 5
SHARED = 5
WARHEAD = b"Unit/NovaDecoy"
_ANCHOR, _MARK = probe._ANCHOR, probe._MARK


@dataclass(frozen=True)
class Unit:
    icon: str
    name: str
    link: str
    techs: tuple[tuple[str, str], ...]


# 顺序取自三个 TrainNova 的按钮和国服科技实验室。内部医疗运输机不在可训练菜单中。
ROSTER = {
    "兵营": (
        Unit(
            "marine",
            "精英陆战队员",
            "BarracksTrainNovaMarine",
            (
                ("MarineSuperStim", "超级强化剂"),
                ("LaserTargetingSystemNova", "激光瞄准系统"),
            ),
        ),
        Unit(
            "marauder",
            "劫掠者突击手",
            "BarracksTrainMarauderNova",
            (
                ("MarauderMagrailMunitions", "磁轨武器"),
                ("NovaConcussiveShells", "压制弹"),
            ),
        ),
        Unit(
            "ghost",
            "特战幽灵",
            "BarracksTrainGhostNova",
            (("GhostBlackOpsEMP", "EMP弹"), ("GhostBlackOpsTripleTap", "三连击")),
        ),
    ),
    "重工厂": (
        Unit(
            "goliath",
            "强击歌利亚",
            "FactoryTrainGoliathNova",
            (
                ("NovaUnitLockdown", "锁定飞弹"),
                ("AresClassWeaponsSystem", "阿瑞斯级瞄准系统"),
            ),
        ),
        Unit(
            "tank",
            "重型攻城坦克",
            "FactoryTrainSiegeTankNova",
            (
                ("SiegeTankSiegeModeProgressiveRangeIncease", "射程调节"),
                ("DeploySpiderMines", "蜘蛛雷"),
            ),
        ),
        Unit(
            "hellbat",
            "恶蝠游骑兵",
            "FactoryTrainHellbatNova",
            (
                ("HellbatJumpJetAssault", "喷气背包突击"),
                ("HellbatHellArmor", "地狱火装甲"),
            ),
        ),
    ),
    "星港": (
        Unit(
            "banshee",
            "隐秘女妖",
            "StarportTrainBansheeNova",
            (("BansheePermaCloak", "高级隐形力场"), ("BansheeAirstrike", "火箭弹幕")),
        ),
        Unit(
            "raven",
            "铁鸦II型",
            "StarportTrainRavenNova",
            (
                ("HealingDroneCloakHealBeam", "隐秘检伤"),
                ("RavenSuperScience", "强化加工"),
            ),
        ),
        Unit(
            "liberator",
            "掠袭解放者",
            "StarportTrainLiberatorNova",
            (
                ("MultiTaskMAFServosLiberator", "智能伺服器"),
                ("LiberatorStructureAttack", "掠袭火炮"),
            ),
        ),
    ),
}


@dataclass(frozen=True)
class Stock:
    count: int | None = None
    remaining: float | None = None
    tech: tuple[str, str] = ("?", "?")
    manual: bool = False
    period: int = PERIOD
    previous_cycle: bool = False


@dataclass(frozen=True)
class Warhead:
    remaining: float
    period: float
    mastery: int


@dataclass(frozen=True)
class Sample:
    p: int | None
    minerals: int | None = None
    rate: int | None = None
    discount: int | None = None
    nuke: int | None = None
    strike: float | None = None
    lift: float | None = None
    first: str | None = None
    stocks: tuple[tuple[str, Stock], ...] = ()
    warhead: Warhead | None = None
    hero: bool | None = None
    slot: int | None = None
    at: float | None = None
    pending: tuple[tuple[str, Stock], ...] = ()
    transport: float | None = None
    flow: tuple[int, int] | None = None  # 累计采矿、累计支出，仅用于本人短期收支


def block(blob, slot, *, shared=False):
    """经济区只接受唯一的余额、人口与矿速组合，技能区可独立校验。"""
    zone = probe.player_zone(blob, slot)
    if zone:
        return _economy(blob, *zone, shared)


def _economy(blob, pos, region, shared, strike_cost=None, flow=None):
    found = None
    for pad in range(0, 18, 2):
        # 不同指挥官的可选短字段造成轻微偏移。
        w = struct.unpack_from("<36q", blob, pos + 2561 + pad - 72)
        food, army, workers = w[0], w[4], w[5]
        m, v, earned, gas_earned = w[9], w[10], w[13], w[14]
        rate, gas_rate, spent, gas_spent = w[25], w[26], w[33], w[34]
        # 光环掉落不算采矿。两种资源的奖励可能不同，需两边均有整份奖励。
        bonus = m + spent - earned - 50, v + gas_spent - gas_earned
        # 选点返款可能留在累计支出里，不能把差额加回余额或采速。
        # 只接受气账闭合、精通已确认、矿差为实价整倍数且支出足够的记录。
        offset, gas_offset = bonus
        refund = (
            strike_cost is not None
            and gas_offset == 0
            and 0 < offset <= spent
            and offset % strike_cost == 0
        )
        if (
            any(bonus)
            and not refund
            and not (shared and all(0 < n < 100000 and n % 10 == 0 for n in bonus))
        ):
            continue
        if (
            0 < food <= 300 * 4096
            and food % 2048 == 0
            and food == army + workers
            and min(army, workers, m, v, earned, gas_earned, spent, gas_spent) >= 0
            and max(m, v) < 1_000_000
            and 0 <= rate <= 6000
            and 0 <= gas_rate <= 6000
        ):
            if found is not None:
                return
            found = m, rate, region
            totals = earned, spent
    if found is not None and flow is not None:
        flow.extend(totals)
    return found


def _payload(region, *links):
    tails = []
    for link in links:
        key = struct.pack("<BH", 1, len(link)) + link
        at = region.find(key)
        if at >= 0:
            if region.find(key, at + 1) >= 0:
                return b""
            tails.append(region[at + len(key) :])
    return tails[0] if len(tails) == 1 else b""


def _stock(region, link, *, first=False, transition=False):
    """首建确认后，允许首次生产前的 300 秒基础周期和后续 150 秒周期。"""
    key = link.encode("ascii")
    data = _payload(region, key, b"Abil/" + key)
    if len(data) < 36:
        return Stock()
    left, debt = struct.unpack_from("<II", data)
    span, missing = struct.unpack_from("<II", data, 17)
    period, fraction = divmod(span, 65536)
    # 仅向跨帧校验器提交候选。单帧调用和普通生产建筑仍须满足剩余不超过周期。
    overlap = (
        transition
        and first
        and period == PERIOD
        and missing
        and left <= 300 * 65536
        and not left % 4096
        and data[8:17] == bytes(9)
        and data[25:36] == bytes(11)
    )
    if (
        fraction
        or period not in ((PERIOD, 300) if first else (PERIOD,))
        or missing > MAX_STOCK
        or debt != 4096 * missing
        or (left > span and not overlap)
        or (missing and not left)
    ):
        return Stock()
    return Stock(MAX_STOCK - missing, left / 65536 if missing else None, period=period)


def charge(region, link, *, first=False):
    stock = _stock(region, link, first=first)
    return stock.count, stock.remaining


def _cooldown(blob, region, slot, link, period):
    # 玩家技能区与有明确施法者的单位技能区是两种记录。冲突时不给就绪结论。
    # 两项面板技能开局都是 120 秒。首次施放后才换成各自的复用周期。
    periods = (period, 120, SHARED)
    data = _payload(region, link)
    if link in region:
        if len(data) < 12:
            return
        left, total, flags = struct.unpack_from("<III", data)
        if flags or total not in (v * 65536 for v in periods) or left > total:
            return
        # 同一槽的单位记录若有冲突，不能凭玩家区的零值断定已经就绪。
        other = probe.cooldowns(blob, slot + 1, None, link, periods)
        if other not in ((), (left / 65536,)):
            return
        return left / 65536
    value = probe.cooldown(blob, slot + 1, None, link, periods)
    if value is not None:
        return value
    # 5 秒是狮鹫号共用短锁。空袭选点后的非整数周期还需验证选点技能。
    if link != STRIKE:
        return None
    marker = b"Abil/NovaGriffinBombingRunTargetingDummy"
    if probe.cooldown(blob, slot + 1, None, marker, (0.25,)) is None:
        return None
    adjusted = tuple(period - n / 16 for n in range(1, 161))
    return probe.cooldown(blob, slot + 1, None, link, adjusted)


def periods(p):
    return (120, 30) if p == 2 else (30, 120)


def _linked_timer(blob, slot, links, name):
    """只接受本人的唯一双重归属记录，且技能引用必须出现在同一面板施法者。"""
    key = struct.pack("<BH", 1, len(name)) + name
    found = None
    start = 0
    while (pos := blob.find(key, start)) >= 0:
        start = pos + 1
        h, end = pos - 36, pos + len(key)
        if h < 0:
            continue
        tag = struct.unpack_from("<I", blob, h)[0]
        if not tag:
            continue
        owner = blob[h + 8 : h + 11]
        local = owner[-1] == slot + 1 and owner == blob[h + 19 : h + 22]
        if not local and tag not in links:
            continue
        if not local or tag not in links or found is not None or end + 12 > len(blob):
            return
        left, span, flags = struct.unpack_from("<III", blob, end)
        if flags or left > span or left % 4096 or span % 4096:
            return
        found = tag, left / 65536, span / 65536
    return found


def _transport(blob, slot, period, strike):
    """空袭选点或运输后可能重写两项的周期。只把联动计时作为待核的运输余时。"""
    block = coop_state.locate(blob)
    if not block:
        return
    unit = mandate.caster(blob, mandate.identity(blob, block, slot), slot)
    if not unit or not unit.links:
        return
    air = _linked_timer(blob, slot, unit.links, STRIKE)
    lift = _linked_timer(blob, slot, unit.links, LIFT)
    if not air or not lift or air[0] == lift[0] or air[1] != strike:
        return
    _, left, span = lift
    # 运输重写空袭的五秒锁，或后续空袭重写运输周期。两格应经历相同的时间。
    if (
        not SHARED < span < period
        or abs(max(0, air[2] - (span - left)) - strike) > 1 / 16
    ):
        return
    return left


def nuke_periods(p, mastery):
    return (
        balance.NUKE_FIRST - 3 * mastery,
        (balance.NUKE_CD - 3 * mastery) * (0.5 if p == 3 else 1),
    )


def _hero(units, slot, invalid):
    """全局充能没有槽位。只认唯一的本人施法器、幽灵学院与在场诺娃。"""
    if not units:
        return None
    for name in ("CoopCasterNova", "GhostAcademyNova", "NovaCoop", "NovaReviveBeacon"):
        if ("unit", name) in invalid:
            return None
        rows = units.get(name)
        values = tuple(row[0] for row in rows) if rows else (0,) * 4
        if len(values) != 4 or any(v for i, v in enumerate(values) if i != slot):
            return None
        if values[slot] not in (0, 1):
            return None
        if values[slot] != int(name != "NovaReviveBeacon"):
            return False
    return True


def _warhead(blob, seconds, p, mastery):
    """NovaCoopCasterNuke 的全局充能。第二个同名记录只校验首轮，不作复用计时。"""
    key = struct.pack("<BH", 1, len(WARHEAD)) + WARHEAD
    pos = blob.find(key, 0, 65536)
    start = pos + len(key)
    mirror = start + 41 + len(key)
    if (
        pos < 4
        or mirror + 24 > len(blob)
        or blob[pos - 4 : pos] != struct.pack("<I", 1)
        or not blob.startswith(key, start + 41)
        or blob.find(key, mirror) >= 0
        or blob[start + 8 : start + 17] != bytes(9)
        or blob[start + 25 : start + 41] != bytes(12) + struct.pack("<I", 1)
    ):
        return
    left, debt = struct.unpack_from("<II", blob, start)
    span, missing = struct.unpack_from("<II", blob, start + 17)
    opening, maximum, flags = struct.unpack_from("<III", blob, mirror)
    sync = struct.unpack_from("<I", blob, mirror + 17)[0]
    elapsed = int.from_bytes(blob[mirror + 21 : mirror + 24], "little")
    first, reuse = nuke_periods(p, mastery)
    # 时间单位分别为 1/16 和 1/65536 秒。实测开局相差 24 帧，结算时仿真可能停止。
    if (
        flags
        or sync != seconds * 16
        or not 0 <= sync - elapsed <= 32
        or maximum != first * 65536
        or opening != max(0, maximum - sync * 4096)
        or span not in (maximum, reuse * 65536)
        or missing not in (0, 1)
        or debt != 4096 * missing
        or not 0 < left <= span
        or left % 4096
        or (not missing and left != span)
    ):
        return
    remaining = left / 65536 if missing else 0
    if span == maximum:
        if abs(remaining - max(0, first - elapsed / 16)) > 1 / 16:
            return
    elif elapsed / 16 + remaining - reuse < first - 1 / 16:
        # 复用记录反推的施放不能早于首次充满。
        return
    return Warhead(remaining, span / 65536, mastery)


def measure(blob, entries, slot, p, invalid, *, units=None, seconds=None):
    if slot not in (0, 1):
        return

    def row(key):
        values = entries.get(key)
        if values and len(values) > slot and ("entry", key) not in invalid:
            return values[slot]

    def level(key):
        v = row(key)
        if v and not v[1] and 0 <= v[0] <= 30:
            return v[0]

    def tech(key):
        v = row(key)
        if v:
            done, queued, left = v
            if (done, queued) == (1, 0):
                return "完成"
            if (done, queued) == (0, 1) and 0 < left <= 600:
                return "在研"
            if (done, queued) == (0, 0):
                return "未研"
        return "?"

    zone = probe.player_zone(blob, slot)
    m, rate, region = None, None, b""
    flow = []
    if zone:
        pos, region = zone
        teammate = entries.get("KerriganCommander", ())
        shared = (
            ("entry", "KerriganCommander") not in invalid
            and len(teammate) >= 2
            and teammate[1 - slot][0] == 1
            and not teammate[slot][0]
        )
        discount = level(COST)
        # 本人的空袭费用只取决于精通，威望尚待确认也可独立校验矿账。
        price = 1000 - 10 * discount if discount is not None else None
        m, rate, region = _economy(blob, pos, region, shared, price, flow) or (
            None,
            None,
            region,
        )
    strike = lift = first = None
    transport = None
    if p in range(4):
        s, l = periods(p)
        strike = _cooldown(blob, region, slot, STRIKE, s)
        lift = _cooldown(blob, region, slot, LIFT, l)
        if (
            lift is None
            and strike is not None
            and zone
            and LIFT not in region
            and seconds is not None
            and seconds >= 120
            and ("entry", "NovaCommander") not in invalid
            and ("unit", "CoopCasterNova") not in invalid
            and [r[0] for r in entries.get("NovaCommander", ())]
            == [int(i == slot) for i in range(4)]
            and [r[0] for r in (units or {}).get("CoopCasterNova", ())]
            == [int(i == slot) for i in range(4)]
        ):
            transport = _transport(blob, slot, l, strike)
    hero = _hero(units, slot, invalid)
    warhead = None
    if (
        zone
        and seconds is not None
        and hero
        and p in range(4)
        and ("entry", NUKE) not in invalid
        and ("entry", "NovaCommander") not in invalid
        and [r[0] for r in entries.get("NovaCommander", ())]
        == [int(i == slot) for i in range(4)]
    ):
        points = level(NUKE)
        # 零点不一定出现在稀疏表中。只在另一项满点且首轮双记录也吻合时接受。
        if NUKE not in entries and level(COST) == 30:
            points = 0
        if points is not None:
            warhead = _warhead(blob, seconds, p, points)
    stocks = []
    pending = []
    if p == 1:
        candidates = []
        clean = True
        for building, key in FIRST.items():
            name = "CommanderPrestigeNovaBio" + key + "First"
            v = row(name)
            if ("entry", name) in invalid or (v and (v[0] not in (0, 1) or v[1])):
                clean = False
            if v and v[0] == 1:
                candidates.append(building)
        if clean and len(candidates) == 1:
            first = candidates[0]
        for building, roster in ROSTER.items():
            for u in roster:
                item = _stock(region, u.link, first=building == first, transition=True)
                techs = tuple(tech(k) for k, _ in u.techs)
                if item.remaining and item.remaining > item.period:
                    pending.append((u.icon, replace(item, tech=techs)))
                    item = Stock()
                stocks.append((u.icon, replace(item, tech=techs)))
    return Sample(
        p,
        m,
        rate,
        level(COST),
        level(NUKE),
        strike,
        lift,
        first,
        tuple(stocks),
        warhead,
        hero,
        slot,
        seconds,
        tuple(pending),
        transport,
        tuple(flow) if flow else None,
    )
