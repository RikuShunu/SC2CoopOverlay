"""仅使用当前帧中泰凯斯本人的奥丁、红色按钮、空运和队员记录。"""

from dataclasses import dataclass
from math import ceil, isfinite
from struct import pack, unpack_from

import probe

STALE = 45
PRESTIGES = tuple(
    "CommanderPrestigeTychus" + s for s in ("SquadAbilities", "LoneWolf", "Odin")
)
ODIN = b"Abil/TychusCalldownOdinTargeted"
MASTERY = "MasteryTychusOdinCooldown"
P3_MASTERY = "CommanderPrestigeTychusOdinMastery"
BUTTON = "TychusOdinRedButton"
PLATFORM = "TychusMedivacPlatform"
TRANSPORT = b"Abil/TychusMedicTransportLoadUnits"
RECRUITMENT = "CommanderPrestigeTychusLoneWolfRecruitment"

# LibCOUI 的单个泰凯斯面板。偏移以该局脚本表的命名变量为准，不使用文件绝对位置。
_PANEL = b"libCOUI_gv_cU_Tychus"
_NEIGHBORS = {
    b"SquadHeroes": -208,
    b"SquadUnitFrames": -148,
    b"SquadUnitTargets": -124,
    b"SquadNextIndex": -4,
    b"SquadSpawnSkip": 4,
}
_MARKER = pack("<7I", *([20] * 7))

# 国服 Unit/Name/*Nickname。只列单位表实有数，不把炮台、恢复器、招募和复活队列算作在场。
HEROES = {
    "TychusCoop": "泰凯斯",
    "TychusReaper": "老油条",
    "TychusWarhound": "天狼星",
    "TychusHERC": "弹头哥",
    "TychusFirebat": "布雷泽",
    "TychusMarauder": "响尾蛇",
    "TychusMedic": "尼卡拉中尉",
    "TychusSpectre": "纳克斯",
    "TychusGhost": "维嘉",
}


@dataclass(frozen=True)
class Sample:
    p: int
    odin: float | None = None
    active: float | None = None
    button: bool | None = None
    platforms: int | None = None
    ready: int | None = None
    transport: float | None = None
    heroes: tuple[str, ...] | None = None
    recruits: int | None = None


@dataclass(frozen=True)
class View:
    p: int
    odin: int | None = None
    active: int | None = None
    button: bool | None = None
    platforms: int | None = None
    ready: int | None = None
    transport: int | None = None
    heroes: tuple[str, ...] | None = None
    catch: bool | None = None
    recruits: int | None = None


def _time(value):
    return type(value) in (float, int) and 0 <= value <= 2**31 and isfinite(value)


def _charges(blob, me, platforms, pending, count, points):
    """以游戏显示的当前次数为准。确认同局唯一泰凯斯、平台归属、脚本布局和小队。"""
    if (
        not count
        or platforms is None
        or type(pending) is not int
        or not 0 <= pending <= 3 - platforms
        or not platforms + pending
    ):
        return None
    # 同一条 0/0 单位技能可能来自在建平台。这里只用它核对主体数，不据此授予次数。
    periods = (0,) if points is None else (0, 120 - 1.5 * points)
    clocks = probe.cooldowns(blob, me + 1, None, TRANSPORT, periods)
    if (
        clocks is None
        or len(clocks) != platforms + pending
        or probe.cooldowns(blob, 2 - me, None, TRANSPORT, periods) != ()
    ):
        return None
    offset = probe.script_offset(blob, _PANEL + b"MedivacCurrentCharges")
    marker = probe.script_offset(
        blob, b"libCOMI_gv_cM_Fenix_ChampionAvengingProtocolBuffStackMaxCount"
    )
    if (
        not marker
        or not offset
        or offset <= 208
        or any(
            probe.script_offset(blob, _PANEL + name) != offset + delta
            for name, delta in _NEIGHBORS.items()
        )
    ):
        return None
    # 与霍纳使用同一局的脚本区。检查长度、六个英雄槽、两组 UI 控件句柄的交错顺序。
    start = marker + 4
    value = None
    while (hit := blob.find(_MARKER, start)) >= 0:
        start = hit + 1
        base = hit - marker
        size = unpack_from("<I", blob, base - 4)[0]
        if not max(offset + 5, marker + len(_MARKER)) <= size <= len(blob) - base:
            continue
        pos = base + offset
        frames = unpack_from("<12I", blob, pos - 148)
        if not frames[0] or frames != tuple(
            frames[0] + 7 * i + j if i < 5 else 0 for j in range(2) for i in range(6)
        ):
            continue
        index, charges, skip = unpack_from("<IIB", blob, pos - 4)
        heroes = unpack_from("<6I", blob, pos - 208)
        if (
            value is not None
            or index != count
            or skip not in (0, 1)
            or not all(heroes[:index])
            or any(heroes[index:])
            or len(set(heroes[:index])) != index
            or charges + sum(t > 0 for t in clocks) != platforms
        ):
            return None
        value = charges
    return value


def _odin(blob, me, p, mastery, boost, alive):
    zone = probe.player_zone(blob, me)
    if not zone:
        return None, None
    region = zone[1]
    key = pack("<BH", 1, len(ODIN)) + ODIN
    i = region.find(key)
    end = i + len(key)
    if i < 0 or region.count(ODIN) != 1 or end + 12 > len(region):
        return None, None
    # 本机 P3 实帧到期后的有符号尾差最小为 -0.0595703125 秒，限一游戏帧内。
    raw, period, flags = unpack_from("<iII", region, end)
    if flags or not -4096 < raw <= period:
        return None, None
    first = period == 600 * 65536
    if first:
        if alive or raw < 0:
            return None, None
    else:
        # CommanderTychus.xml。P3 的每点返还量 1.6 在 Galaxy fixed 中是 6554/4096。
        # 只认与本人精通相符的实际周期。无精通行时也需周期恰好匹配合法档位。
        if p == 3 and mastery is not None and boost is not None and boost != mastery:
            return None, None
        points = mastery if mastery is not None else boost
        allowed = (points,) if points is not None else range(31)
        if not any(
            period
            == ((216 if p == 3 else 360) - 4 * n) * 65536
            + (6554 * 16 * n if p == 3 else 0)
            for n in allowed
        ):
            return None, None
    left = max(0, raw) / 65536
    other = probe.cooldowns(blob, me + 1, None, ODIN, (period / 65536,))
    if other not in ((), (left,)) or (alive and not left):
        return None, None
    # P3 在场时间 120 秒。退场、提前死亡靠单位行确认，不凭冷却倒推出一台奥丁。
    active = None
    if p == 3:
        if alive == 0 or first:
            active = 0
        elif alive == 1:
            remaining = 120 - (period - raw) / 65536
            if remaining > 0:
                active = remaining
    return left, active


def measure(blob, data, me, p, invalid=()) -> Sample | None:
    if (
        type(me) is not int
        or me not in (0, 1)
        or type(p) is not int
        or p not in range(4)
        or not isinstance(blob, (bytes, bytearray))
        or not isinstance(data, dict)
        or not isinstance(data.get("entry"), dict)
        or not isinstance(data.get("unit"), dict)
    ):
        return None
    units = data["unit"]

    def number(key, maximum=1, table="entry", slot=me):
        rows = data[table].get(key)
        if (
            (table, key) in invalid
            or not isinstance(rows, (list, tuple))
            or len(rows) != 4
        ):
            return None
        row = rows[slot]
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            return None
        n, pending, left = row
        if type(n) is not int or not 0 <= n <= maximum:
            return None
        if table == "entry":
            if type(pending) is not int or not _time(left):
                return None
            if key == BUTTON and not n and pending == 1 and left > 0:
                return 0
            if pending or left:
                return None
        return n

    def unique(key, table, present=1):
        return all(
            number(key, 1, table, i) == (present if i == me else 0) for i in range(4)
        )

    def seen(key, table="entry"):
        return key in data[table] or (table, key) in invalid

    if not unique("TychusCommander", "entry") or not unique("CoopCasterTychus", "unit"):
        return None
    for index, name in enumerate(PRESTIGES, 1):
        if (p == index or seen(name)) and not unique(name, "entry", int(p == index)):
            return None
    if p != 3 and seen(P3_MASTERY) and number(P3_MASTERY, 30) != 0:
        return None

    points = number(MASTERY, 30)
    boost = number(P3_MASTERY, 30) if p == 3 else None
    alive = number("TychusOdin", 1, "unit")
    odin = active = None
    if not (
        seen(MASTERY)
        and points is None
        or p == 3
        and seen(P3_MASTERY)
        and boost is None
        or seen("TychusOdin", "unit")
        and alive is None
    ):
        odin, active = _odin(blob, me, p, points, boost, alive)

    # 研发键是 TychusOdinRedButton。首个正样本出现前，稀疏升级表缺行不能证明未研究。
    level = number(BUTTON) if p != 3 else None
    button = None if level is None else bool(level)
    # 空运次数必须由面板脚本直接给出。暂不外推下一座平台的恢复时间。
    platforms = number(PLATFORM, 3, "unit")
    total = number("TychusHeroCount", 5)
    # 招募层数用于说明满足独狼条件时的加成。它不是逐人激活标志，阵亡也不会退层。
    recruits = None
    if p == 2 and total and number(RECRUITMENT, 5) == total:
        recruits = total
    ready = None
    if platforms is not None and number(PLATFORM, 0, "unit", 1 - me) == 0:
        ready = _charges(
            blob,
            me,
            platforms,
            units[PLATFORM][me][1],
            total,
            number("MasteryTychusMedivacBuff", 30),
        )
    members = []
    for uid, nickname in HEROES.items():
        if not seen(uid, "unit"):
            continue
        count = number(uid, 1, "unit")
        if count is None:
            members = None
            break
        if count:
            members.append(nickname)
    heroes = None
    if members is not None and len(members) <= 5 and (members or "TychusCoop" in units):
        heroes = tuple(members)
        if recruits is not None and len(heroes) > recruits:
            recruits = None
    return Sample(
        p, odin, active, button, platforms, ready, heroes=heroes, recruits=recruits
    )


def read(sample, p, age, eta=None) -> View:
    """age 和 eta 为自本帧至今、从现在到下波的游戏秒。只比较奥丁冷却。"""
    if (
        type(p) is not int
        or p not in range(4)
        or not isinstance(sample, Sample)
        or type(sample.p) is not int
        or sample.p != p
        or not _time(age)
        or age > STALE
    ):
        return View(p)

    def seconds(value):
        return max(0, ceil(value - age)) if _time(value) else None

    odin = seconds(sample.odin)
    active = seconds(sample.active) if p == 3 else None
    catch = None
    if odin is not None and _time(eta) and eta > 0:
        catch = sample.odin - age <= eta
    return View(
        p,
        odin,
        active,
        sample.button if p != 3 else None,
        sample.platforms,
        sample.ready,
        seconds(sample.transport),
        sample.heroes,
        catch,
        sample.recruits if p == 2 else None,
    )


def demo(p) -> Sample | None:
    """演示仅启用有证据的字段。"""
    if type(p) is not int or p not in range(4):
        return None
    return Sample(
        p,
        odin=83,
        active=59 if p == 3 else None,
        button=True if p != 3 else None,
        platforms=3,
        ready=2,
        heroes=("泰凯斯", "老油条", "天狼星", "响尾蛇", "纳克斯"),
        recruits=5 if p == 2 else None,
    )
