"""天命皇权的快照证据。单位、指挥官和威望在调用前由 live 双槽确认。

只接受具有归属的施法单位、技能或本人的玩家表。模组名称在没选蒙斯克的
对局里也会存在，不能全文搜索名字后就取旁边的数字。
"""

from dataclasses import dataclass
from struct import pack, unpack_from

import coop_charge
import coop_state
import probe
from spear import MODIFIERS

TIER = "ZergMengskCalldownLevel"
NUKE = b"Abil/NuclearAnnihilationMengsk"
STRIKE = b"Abil/ArtilleryMengskGlobalExperimentalStrike"
P1_PERIOD = 10
DRAFT = b"Abil/BunkerDepotDropMengsk"
BASE = coop_state.PREFIX


@dataclass(frozen=True)
class Unit:
    energy: float
    links: tuple


@dataclass(frozen=True)
class Meter:
    energy: int | None = None
    tier: int | None = None
    support: tuple | None = None  # 已应用威望、科技和精通的卫队项及宣传项
    nuke: float | None = None
    strike: float | None = None
    draft: coop_charge.Stock | None = None

    @property
    def period(self):
        return 240 / (40 + sum(self.support)) if self.support is not None else None


def valid(tag):
    return 0 < tag >> 18 < 8192 and bool(tag & 0x3FFFF)


def identity(blob, block, slot):
    """分别核对全局施法者、亚顿之矛通用引用和本人面板持有的引用。"""
    if slot not in (0, 1):
        return
    a, b, c, d = (
        block.addr(blob, key, 64)
        for key in (
            BASE + b"GlobalCasterUnit",
            BASE + b"SoACasterUnit",
            b"libCOUI_gv_cU_GPUnit",
            BASE + b"GlobalCasterUnitSecondary",
        )
    )
    if not all((a, b, c, d)) or d != a + 64 or len({a, b, c, d}) != 4:
        return
    pairs = [unpack_from("<2I", blob, pos + 4) for pos in (a, b, c)]
    tag = pairs[0][slot]
    if valid(tag) and all(v[slot] == tag and v[1 - slot] != tag for v in pairs):
        return tag


def caster(blob, tag, slot):
    """命中能量和引用表分开判。无技能引用不代表能量为零。"""
    if tag is None or slot not in (0, 1) or not valid(tag):
        return
    owner = slot + 1
    start = 0
    target = pack("<I", tag)
    found = None
    while (i := blob.find(target, start)) >= 0:
        start = i + 1
        if i + 350 > len(blob) or blob[i + 63 : i + 65] != bytes((owner, owner)):
            continue
        unit = blob[i + 8 : i + 11]
        if (
            unit[-1] != owner
            or not any(unit[:2])
            or unit != blob[i + 11 : i + 14]
            or blob[i + 14 : i + 20] != bytes(4) + b"\x40\x41"
        ):
            continue
        j = blob.find(MODIFIERS, i + 240, i + 365)
        if (
            j - i not in (258, 262, 270, 286, 290, 304)
            or blob[j - 34 : j - 32] != b"\xff\xff"
            or blob[j - 12 : j] != bytes(12)
        ):
            continue
        if found is not None:
            return
        energy = unpack_from("<I", blob, j - 16)[0] / 4096
        links = ()
        if blob[j + 172 : j + 175] == b"   " and j + 176 <= len(blob):
            n = blob[j + 175]
            if 1 <= n <= 24 and j + 176 + 4 * n <= len(blob):
                tags = unpack_from(f"<{n}I", blob, j + 176)
                if len(set(tags)) == n and all(valid(x) for x in tags):
                    links = tags
        found = Unit(energy, links)
    return found


def support(blob, block):
    """两个修正项只在本局唯一蒙斯克为本人时有意义。"""
    origin, guard, people = (
        block.addr(blob, BASE + b"Mengsk_" + key)
        for key in (
            b"ArtilleryExperimentalStrikeRange",
            b"EnergyRegenRoyalGuard",
            b"EnergyRegenTrooper",
        )
    )
    if not origin or guard != origin + 4 or people != origin + 8:
        return
    radius, g, t = unpack_from("<3i", blob, origin)
    # 4~7.5 以 0.5 为步长。上界仅用于拒绝损坏值，不是单位人口规则。
    if radius not in range(4 * 4096, 8 * 4096, 2048) or not (
        0 <= g <= 600 * 4096 and 0 <= t <= 600 * 4096
    ):
        return
    return g / 4096, t / 4096


def key(name):
    return pack("<BH", 1, len(name)) + name


def _player(region, name):
    mark = key(name)
    pos = region.find(mark)
    if pos < 0:
        return None
    tail = pos + len(mark)
    return -1 if region.find(mark, tail) >= 0 else tail


def timer(blob, slot, links, region, name, seconds):
    """首次冷却不明、周期错误或玩家与技能记录冲突时不报就绪。"""
    hit = _player(region, name)
    if hit is not None:
        if hit < 0 or hit + 12 > len(region):
            return
        left, cycle, flags = unpack_from("<III", region, hit)
        if flags or cycle != seconds * 65536 or left > cycle:
            return
        if links and probe.cooldowns(blob, slot + 1, links, name, (seconds,)) not in (
            (),
            (left / 65536,),
        ):
            return
        return left / 65536
    if links:
        return probe.cooldown(blob, slot + 1, links, name, (seconds,))


def _strike(blob, slot, links, region, p):
    """P1 另有全局表。仅在唯一蒙斯克、三处本人施法者引用已经核实后使用。"""
    first = key(b"Abil/SCVMengskMorphTrooper")
    head = blob[:65536]
    if p != 1 or first not in head:
        return timer(blob, slot, links, region, STRIKE, P1_PERIOD if p == 1 else 30)
    # 两个互转记录均为未欠层的初始值，后接单个全局冷却。开局周期为 0
    # 只表示还没有可用的冷却证据，不能当成就绪。
    empty = pack("<I13xI16x", 4096, 4096)
    second = key(b"Abil/TrooperMengskMorphSCV")
    strike = key(STRIKE)
    prefix = (
        b"\xa5" * 17 + b"\xff" * 4 + pack("<3I", 0, 0, 2)
        + first + empty + second + empty + pack("<I", 1) + strike
    )
    i = head.find(prefix)
    if i < 0 or head.count(first) != 1 or head.count(second) != 1 or blob.count(strike) != 1:
        return
    pos = i + len(prefix)
    if pos + 12 <= len(head):
        left, period, flags = unpack_from("<III", head, pos)
        if not flags and period == P1_PERIOD * 65536 and left <= period:
            return left / 65536


def _recruits(blob, slot, links, region):
    """征召的单位充能头是 35 字节。名称相同的脚本数据没有施法者引用。"""
    pos = _player(region, DRAFT)
    stock = None
    if pos is not None:
        stock = coop_charge.decode(region, pos, 4, 60 * 65536)
        if stock is None:
            return
    if not links:
        return stock
    mark = key(DRAFT)
    start, linked = 0, None
    while (i := blob.find(mark, start)) >= 0:
        start = i + len(mark)
        h = i - 35
        if h < 0 or unpack_from("<I", blob, h)[0] not in links:
            continue
        if (
            linked is not None
            or blob[h + 10] != slot + 1
            or not any(blob[h + 8 : h + 10])
            or blob[h + 8 : h + 11] != blob[h + 19 : h + 22]
            or blob[h + 31 : i] != pack("<I", 1)
        ):
            return
        linked = coop_charge.decode(blob, start, 4, 60 * 65536)
        if linked is None or (stock is not None and stock != linked):
            return
    return linked or stock


def read(blob, slot, p, tier, level):
    """档位只能限制区间，不能从第 3 档补出 75 点。0 档也不等于 0 点。"""
    block = coop_state.locate(blob)
    tag = identity(blob, block, slot) if block else None
    unit = caster(blob, tag, slot)
    if unit is None:
        return Meter(tier=tier)
    energy = unit.energy
    if (
        not 0 <= energy <= 100
        or not energy.is_integer()
        or (tier is not None and tier != int(energy) // 25)
    ):
        return Meter()
    factors = support(blob, block)
    if level is None or (level < 5 and factors != (0, 0)):
        factors = None
    table = probe.player_zone(blob, slot)
    region = table[1] if table else b""
    nuke = strike = None
    if level and level >= 10 and p != 1:
        nuke = timer(blob, slot, unit.links, region, NUKE, 300)
    if level and level >= 4:
        strike = _strike(blob, slot, unit.links, region, p)
    draft = _recruits(blob, slot, unit.links, region)
    return Meter(int(energy), tier, factors, nuke, strike, draft)
