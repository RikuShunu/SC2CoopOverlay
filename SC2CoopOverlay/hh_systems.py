"""霍纳与汉的兵种科技、星港充能与精确打击候选。只读本局本人槽。"""

import json
import struct
from dataclasses import dataclass
from math import ceil, isfinite
from pathlib import Path

import horner
import probe

STALE = 45
MAX_STOCK = 5


@dataclass(frozen=True)
class Unit:
    icon: str
    name: str
    forms: tuple[str, ...]
    techs: tuple[tuple[str, str], ...]
    link: str = ""
    period: int = 0


# 名称取国服研究按钮。佣兵一律为常规科技在前，阵亡触发在后。
MIRA = (
    Unit(
        "reaper",
        "收割者",
        ("HHReaper", "HHReaperFlying"),
        (
            ("HHReaperFlight", "喷气背包加力"),
            ("HHReaperG4ClusterBombs", "LE9型集束炸弹"),
        ),
    ),
    Unit(
        "mine",
        "寡妇雷",
        ("HHWidowMine", "HHWidowMineBurrowed"),
        (
            ("HHWidowMineBurrowedRange", "黑市发射器"),
            ("HHWidowMineDeathBlossom", "处决飞弹"),
        ),
    ),
    Unit(
        "hellion",
        "恶火",
        ("HHHellion",),
        (
            ("HHHellionRocket", "焦油炸弹"),
            ("HHHellionStimDeath", "喷雾刺激发射器"),
        ),
    ),
    Unit(
        "hellbat",
        "恶蝠",
        ("HHHellionTank",),
        (
            ("HHHellionAttackDoT", "爆燃液体"),
            ("HHHellionFearDeath", "狂火炸药"),
        ),
    ),
)
MATT = (
    Unit(
        "wraith",
        "阿斯忒瑞亚怨灵战机",
        ("HHWraith",),
        (
            ("HHWraithFury", "火控复检"),
            ("HHWraithPermaCloak", "未登记的隐形系统"),
        ),
        "HHStarportTrainWraith",
        150,
    ),
    Unit(
        "viking",
        "德摩斯维京战机",
        ("HHVikingFighter", "HHVikingAssault"),
        (
            ("HHVikingPiercingAttacks", "撕裂弹"),
            ("HHVikingRockets", "狂暴飞弹"),
        ),
        "HHStarportTrainViking",
        150,
    ),
    Unit(
        "battlecruiser",
        "至尊战列巡航舰",
        ("HHBattlecruiser",),
        (("HHBattlecruiserYamatoAttacks", "超载反应堆"),),
        "HHStarportTrainBattlecruiser",
        150,
    ),
    Unit(
        "raven",
        "忒伊亚铁鸦",
        ("HHRaven", "HHRavenSiegeMode"),
        (("HHMultiLock", "多线程传感器"),),
        "HHStarportTrainRaven",
        90,
    ),
)
ROSTERS = (MIRA + MATT, MIRA, MATT, ())
LABEL = {"?": "未知", "0": "未研", "~": "在研", "1": "已研"}
SYMBOL = {"?": "?", "0": "○", "~": "◐", "1": "✓"}


@dataclass(frozen=True)
class Record:
    count: int | None
    tech: tuple[str, ...]
    stock: int | None = None
    left: float | None = None


@dataclass(frozen=True)
class Sample:
    p: int
    records: tuple[Record, ...] = ()
    napalm: str = "?"
    platforms: int | None = None
    jump: str = "?"


@dataclass(frozen=True)
class Cell:
    icon: str
    name: str
    text: str
    status: str
    detail: str
    count: int | None = None
    stock: int | None = None
    seconds: int | None = None
    catch: bool | None = None
    tech: tuple[str, ...] = ()
    lit: bool = False


@dataclass(frozen=True)
class State:
    p: int
    cells: tuple[Cell, ...]
    note: str = ""

    def hover(self, index):
        if type(index) is not int or not 0 <= index < len(self.cells):
            return None
        c = self.cells[index]
        title = c.name
        if self.p != 3:
            title += " · 在场" + ("—" if c.count is None else str(c.count))
        if self.p == 2 and c.stock is not None:
            title += f" · 库存{c.stock}/5"
        return ("gold" if c.status == "warn" else "cyan", title, c.detail)

    def detail(self):
        lines = [self.note] if self.note else []
        for i in range(len(self.cells)):
            _, title, text = self.hover(i)
            lines.append(f"{title}　{text}")
        return "\n".join(lines)


def _stock(region, unit):
    """与诺娃的玩家充能记录同型。只接受精确链接，且 P2 周期和两份欠量必须相符。"""
    link = unit.link.encode("ascii")
    pos = None
    for name in (link, b"Abil/" + link):
        key = struct.pack("<BH", 1, len(name)) + name
        at = region.find(key)
        if at < 0:
            continue
        if pos is not None or region.find(key, at + 1) >= 0:
            return None, None
        pos = at + len(key)
    if pos is None or len(region) - pos < 36:
        return None, None
    left, debt = struct.unpack_from("<II", region, pos)
    period, missing = struct.unpack_from("<II", region, pos + 17)
    if (
        period != unit.period * 65536
        or missing > MAX_STOCK
        or debt != missing * 4096
        or left > period
        or (missing and not left)
    ):
        return None, None
    return MAX_STOCK - missing, left / 65536 if missing else None


def measure(blob, data, me, p, invalid=()):
    if (
        type(p) is not int
        or p not in range(4)
        or type(me) is not int
        or me not in (0, 1)
        or not isinstance(data, dict)
        or not isinstance(data.get("unit"), dict)
        or not isinstance(data.get("entry"), dict)
    ):
        return None

    def row(table, key, slot=me):
        rows = data[table].get(key)
        if (
            (table, key) in invalid
            or not isinstance(rows, (list, tuple))
            or len(rows) != 4
            or not isinstance(rows[slot], (list, tuple))
            or len(rows[slot]) != 3
            or type(rows[slot][0]) is not int
        ):
            return None
        return rows[slot]

    def count(key, maximum):
        r = row("unit", key)
        return r[0] if r and 0 <= r[0] <= maximum else None

    def tech(key, slot=me):
        r = row("entry", key, slot)
        if r and type(r[1]) is int and type(r[2]) in (int, float):
            done, queued, left = r
            if done in (0, 1) and queued == 0 and left == 0:
                return str(done)
            if done == 0 and queued == 1 and 0 < left <= 600:
                return "~"
        return "?"

    if any(tech("HornerCommander", i) != str(int(i == me)) for i in range(4)):
        return None
    for i, key in enumerate(horner.PRESTIGES, 1):
        if ("entry", key) in invalid or (
            (i == p or key in data["entry"]) and tech(key) != str(int(i == p))
        ):
            return None
    # unit 是稀疏表。确认本人仍有基地、工人或星港之后，未出现的行才按零计；
    # 有冲突或内容损坏的行仍然是未知。单一形态的实有数量可独立显示。
    anchored = any(
        count(k, 200)
        for k in (
            "HHSCV",
            "HHCommandCenter",
            "HHCommandCenterFlying",
            "HHStarport",
            "HHStarportFlying",
        )
    )

    def group(keys, cap):
        n = 0
        for key in keys:
            if key not in data["unit"] and ("unit", key) not in invalid:
                continue
            value = count(key, cap)
            if value is None:
                return None
            n += value
        confirmed = n or anchored or all(k in data["unit"] for k in keys)
        return n if confirmed and n <= cap else None

    if p == 3:
        return Sample(
            p,
            napalm=tech("HHBomberNapalm"),
            platforms=group(("HHBomberPlatform",), 100),
        )
    region = b""
    if (
        p == 2
        and isinstance(blob, (bytes, bytearray))
        and group(("HHStarport", "HHStarportFlying"), 1) == 1
    ):
        zone = probe.player_zone(blob, me)
        if zone:
            region = zone[1]
    records = []
    for unit in ROSTERS[p]:
        cap = 200 // (horner.MATT if unit.link else horner.MIRA)[unit.forms[0]]
        n = group(unit.forms, cap)
        flags = tuple(tech(k) for k, _ in unit.techs)
        stock, left = _stock(region, unit) if region else (None, None)
        records.append(Record(n, flags, stock, left))
    return Sample(p, tuple(records), jump=tech("FleetwideJump"))


def _status(flags):
    if all(flag == "1" for flag in flags):
        return "ready"
    if "~" in flags:
        return "pending"
    return "unknown" if "?" in flags else "off"


def _technology(unit, r, p):
    flags = r.tech
    text = "—" if "?" in flags else f"{flags.count('1')}/{len(flags)}"
    detail = "  ".join(SYMBOL[f] + n for f, (_, n) in zip(flags, unit.techs))
    active = bool(r.count)
    if p == 1 and active and "0" in flags:
        status = "warn"
    else:
        status = _status(flags)
    return Cell(
        unit.icon, unit.name, text, status, detail, r.count, tech=flags, lit=active
    )


def _fleet(unit, r, age, eta, opening):
    stock, seconds, catch = r.stock, None, None
    # 首循环的整周期只是初始化值。库存有效，实际充能起点要等后续快照校准。
    if opening and stock == 0 and r.left == unit.period:
        return Cell(
            unit.icon, unit.name, "0", "pending", "开局充能待校准",
            count=r.count, stock=0, tech=r.tech, lit=bool(r.count),
        )
    if stock is not None and stock < MAX_STOCK:
        if r.left is None or r.left <= age:
            # 计时已过，无法排除玩家刚刚消费了库存。等待新帧，不虚增一组。
            stock = None
        else:
            seconds = ceil(r.left - age)
            if type(eta) in (int, float) and isfinite(eta) and eta > 0:
                catch = r.left - age <= eta
    if stock is None:
        text = "—" if r.count is None else f"场{r.count}"
        detail, status = "充能未确认 · 不推算可用次数", "unknown"
    elif stock == MAX_STOCK:
        text, detail, status = str(stock), "库存已满 · 未用前不再充能", "ready"
    else:
        text = str(stock)
        note = (
            "下波前可多一组"
            if catch
            else "下波前来不及"
            if catch is False
            else "下波未定"
        )
        detail, status = (
            f"预计 {seconds} 秒充能 · {note}",
            "ready" if catch else "pending",
        )
    return Cell(
        unit.icon,
        unit.name,
        text,
        status,
        detail,
        r.count,
        stock,
        seconds,
        catch,
        r.tech,
        bool(r.count),
    )


# 同一份编队资料用于排除空中单位。防空只列有对空手段的候选，
# 例如女妖和巢虫领主既不是精确打击目标，也不因会飞而被当成防空。
_FIELD = json.loads((Path(__file__).parent / "data/field.json").read_text("utf8"))[
    "units"
]
_PRIORITY = (
    "SiegeTank",
    "HighTemplar",
    "Disruptor",
    "Reaver",
    "Infestor",
    "Goliath",
    "Thor",
    "Hydralisk",
    "Marine",
    "LurkerMP",
    "SwarmHostMP",
    "Colossus",
    "Baneling",
    "Ghost",
)
_AA = (
    "Scourge",
    "VikingFighter",
    "Goliath",
    "Thor",
    "Hydralisk",
    "Corruptor",
    "Devourer",
    "Phoenix",
    "CorsairMP",
    "Marine",
    "WidowMine",
    "Battlecruiser",
    "Carrier",
    "Stalker",
    "Dragoon",
    "Mutalisk",
    "Liberator",
    "Wraith",
    "Scout",
    "Tempest",
    "VoidRay",
    "Archon",
    "ArbiterMP",
    "Sentry",
    "Ghost",
    "Cyclone",
)
_SHORT = {
    "SiegeTank": "坦克",
    "HighTemplar": "高阶",
    "Goliath": "歌利亚",
    "Marine": "陆战",
    "SwarmHostMP": "宿主",
    "DarkTemplar": "隐刀",
    "VikingFighter": "维京",
    "Battlecruiser": "战巡",
    "VoidRay": "虚空舰",
    "Tempest": "风暴舰",
    "ArbiterMP": "仲裁者",
    "Sentry": "哨兵",
    "Wraith": "怨灵",
}


def _candidate(key, title, choices, status):
    first = choices[0]
    name = _SHORT.get(first, _FIELD[first][0])
    names = "、".join(_FIELD[k][0] for k in choices[:2])
    return Cell(
        key,
        title,
        name if len(name) <= 3 else "候选",
        status,
        "本波候选 · " + names,
        lit=True,
    )


def _strike(s, units, tier):
    text = "—" if s.napalm == "?" else LABEL[s.napalm]
    platforms = "—" if s.platforms is None else str(s.platforms)
    bomb = Cell(
        "napalm",
        "凝固汽油弹",
        text,
        _status((s.napalm,)),
        f"装载凝固汽油弹 · {LABEL[s.napalm]} · 平台{platforms}",
        count=s.platforms,
        tech=(s.napalm,),
        lit=s.napalm == "1",
    )
    ids = set()
    if tier in ("T1", "T2", "T3", "T4", "T5", "T6", "T7") and units:
        ids = {
            k
            for k in units
            if isinstance(k, str) and k in _FIELD and not k.lower().startswith("hybrid")
        }
    if not ids:
        return (
            bomb,
            Cell("strike", "精确打击", "—", "unknown", "等待本波科技等级和编队候选"),
            Cell("aa", "防空风险", "—", "unknown", "缺少本波候选 · 航线风险未知"),
        )
    ground = {k for k in ids if not _FIELD[k][3]}
    targets = [k for k in _PRIORITY if k in ground] + sorted(
        ground.difference(_PRIORITY)
    )
    threats = [k for k in _AA if k in ids]
    strike = (
        _candidate("strike", "精确打击", targets, "ready")
        if targets
        else Cell("strike", "精确打击", "空军", "off", "候选全为空军 · 改找地面目标")
    )
    aa = (
        _candidate("aa", "防空风险", threats, "warn")
        if threats
        else Cell("aa", "防空风险", "—", "off", "候选未见常规防空 · 仍需看航线")
    )
    return bomb, strike, aa


def read(p, sample, age, units, tier, eta, *, opening=False):
    """age 和 eta 均为游戏秒。样本失效时仍可用独立的本波编队作 P3 判断。"""
    if type(p) is not int or p not in range(4):
        return State(p, ())
    if (
        not isinstance(sample, Sample)
        or sample.p != p
        or type(age) not in (int, float)
        or not 0 <= age <= STALE
        or len(sample.records) != len(ROSTERS[p])
    ):
        sample = Sample(
            p, tuple(Record(None, ("?",) * len(u.techs)) for u in ROSTERS[p])
        )
    if p == 3:
        return State(
            p, _strike(sample, units, tier), "仅看本波编队候选，不含航线守军和建筑。"
        )
    if p == 2:
        cells = tuple(_fleet(u, r, age, eta, opening) for u, r in zip(MATT, sample.records))
        return State(
            p, cells, "库存按组计，场为在场架数。预计充能不计资源、科技和后续消耗。"
        )
    cells = tuple(_technology(u, r, p) for u, r in zip(ROSTERS[p], sample.records))
    note = (
        "核心科技在前，阵亡触发在后。"
        if p
        else "米拉与马特 · 战术跳跃 " + LABEL[sample.jump]
    )
    return State(p, cells, note + "　✓已研　◐在研　○未研　?未知")


def demo(p):
    """独立演示数据，运行时的 measure/read 不会调用此函数。"""
    if type(p) is not int or p not in range(4):
        return None
    if p == 3:
        return Sample(p, napalm="1", platforms=12)
    counts = (12, 4, 0, 2, 4, 2, 1, 1)
    flags = (
        ("1", "1"),
        ("1", "~"),
        ("0", "0"),
        ("0", "1"),
        ("1", "1"),
        ("1", "0"),
        ("~",),
        ("1",),
    )
    stocks = ((2, 12), (0, 70), (1, 36), (5, None))
    records = tuple(
        Record(counts[i], flags[i], *(stocks[i - 4] if p == 2 else (None, None)))
        for i in (range(4, 8) if p == 2 else range(len(ROSTERS[p])))
    )
    return Sample(p, records, jump="1")
