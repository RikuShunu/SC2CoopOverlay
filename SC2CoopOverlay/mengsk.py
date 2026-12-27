"""蒙斯克。同步只采信最新的本人快照。计数、皇权、充能互不补猜。"""

from dataclasses import dataclass
from math import ceil, floor, isfinite

import coop_charge
import mandate

STALE = 35
STABILIZERS = "MedivacMengskSiegeTankAirlift"
WEAPONS = ("TrooperMengskImproved", "TrooperMengskFlamethrower", "TrooperMengskAA")
GUARDS = (
    ("MarauderMengsk",),
    ("GhostMengsk",),
    ("SiegeTankMengsk", "SiegeTankMengskSieged"),
    ("ThorMengsk", "ThorMengskSieged"),
    ("VikingMengskFighter", "VikingMengskAssault"),
    ("BattlecruiserMengsk",),
)
NAMES = (
    "B-2 大口径轻机枪",
    "火焰喷射器",
    "冰雹发射器",
    "大地碎裂炮",
    "壁垒卫士",
    "元首鬼影",
    "冲击分队",
    "黑色战锤",
    "天空之怒",
    "奥古斯特格勒的骄傲",
)
UNKNOWN = (None,) * 10


@dataclass(frozen=True)
class Sample:
    p: int
    counts: tuple = UNKNOWN  # 机枪、喷火、防空、炮、六种皇家卫队
    building: int | None = None
    tech: str = ""
    level: int | None = None
    meter: mandate.Meter = mandate.Meter()


def measure(blob, data, slot, p, invalid=()):
    if slot not in (0, 1) or p not in (0, 1, 2, 3):
        return

    def row(tab, key):
        seq = data.get(tab, {}).get(key)
        if (tab, key) in invalid or not seq or len(seq) <= slot:
            return
        r = seq[slot]
        if (
            not isinstance(r, (list, tuple))
            or len(r) != 3
            or not all(isinstance(x, int) and 0 <= x <= 500 for x in r[:2])
            or not isinstance(r[2], (int, float))
            or not isfinite(r[2])
            or r[2] < 0
        ):
            return
        return tuple(r)

    def count(*keys):
        # 从未出现的整组不存在记录。某种形态在场时，未出现过的另一形态可跳过。
        active = []
        for k in keys:
            r = row("unit", k)
            if r is not None:
                active.append(r[0])
            elif k in data.get("unit", {}) or ("unit", k) in invalid:
                return
        if active and sum(active) <= 200:
            return sum(active)

    def value(key, lo, hi):
        r = row("entry", key)
        if r and lo <= r[0] <= hi and r[1:] == (0, 0):
            return r[0]

    if value("MengskCommander", 1, 1) != 1:
        return
    # 全局辐射冷却本身不携带槽位。即便绕过 live 单独调用，也只接收唯一的本人。
    commanders = data["entry"]["MengskCommander"]
    if len(commanders) < 2 or any(
        not isinstance(r, (tuple, list)) or len(r) != 3 or tuple(r) != (0, 0, 0)
        for i, r in enumerate(commanders) if i != slot
    ):
        return
    armed = tuple(count(k) for k in WEAPONS)
    if sum(n or 0 for n in armed) > 200:
        armed = (None,) * 3
    guards = tuple(count(*keys) for keys in GUARDS)
    cannons = row("unit", "ArtilleryMengsk")
    total = (None, None)
    if cannons and sum(cannons[:2]) <= 200:
        total = cannons[:2]
    tech = ""
    if p == 2 and guards[2] and count("MedivacMengsk"):
        t = row("entry", STABILIZERS)
        if t == (1, 0, 0):
            tech = "done"
        elif t == (0, 0, 0):
            tech = "missing"
        elif t and t[:2] == (0, 1) and 0 < t[2] <= 600:
            tech = "research"
        else:
            tech = "unknown"
    level = value("CommanderLevel", 1, 15)
    tier = value(mandate.TIER, 0, 4)
    tier_invalid = tier is None and (
        mandate.TIER in data["entry"] or ("entry", mandate.TIER) in invalid
    )
    meter = mandate.Meter()
    if count("CoopCasterMengsk") == 1 and not tier_invalid:
        meter = mandate.read(blob, slot, p, tier, level)
    return Sample(p, armed + (total[0],) + guards, total[1], tech, level, meter)


def cost(p, action, rank=None):
    """战争恶犬按选中时的技能档位结算。没有档位就不反推。"""
    if p not in (0, 1, 2, 3):
        return None
    if action == "dogs":
        return 25 * rank if rank in (1, 2, 3, 4) else None
    return {
        "draft": 25,
        "strike": 20 if p == 1 else 25,
        "nuke": None if p == 1 else 100,
    }.get(action)


def earnings(seconds, period):
    """快照没有本次等待进度。给出维持当前增益、不再消费时的粗略区间。

    下界允许首次等待按旧速率走满 6 秒，以后的等待向上取整到游戏帧。
    上界允许下一个游戏帧就到账，随后按当前速率逐点回。封顶不存余量。
    """
    if seconds <= 0:
        return 0, 0
    if (
        not period
        or not isfinite(seconds)
        or not isfinite(period)
        or not 0 < period <= 6
    ):
        return None
    ticks = floor(seconds * 16)
    short = max(1, floor(period * 16))
    long = ceil(period * 16)
    return max(0, 1 + (ticks - 96) // long), (1 + (ticks - 1) // short if ticks else 0)


def change(points, elapsed, period, spend=0):
    """在当前时点先消费，再按游戏秒推演。快照自带历史消费，不再次扣款。"""
    if (
        points is None
        or spend is None
        or not 0 <= spend <= points[0] <= points[1] <= 100
    ):
        return
    bonus = earnings(elapsed, period)
    if bonus is None:
        return
    return tuple(
        min(100, v - spend + inc) for v, inc in zip(points, bonus, strict=True)
    )


@dataclass(frozen=True)
class Reading:
    p: int
    sample: Sample | None = None
    age: float = 0
    points: tuple | None = None
    draft: coop_charge.Stock | None = None
    nuke: int | None = None
    strike: int | None = None
    reserve: str = ""  # projected / hold / marginal / short / cooldown
    strike_state: str = ""

    @property
    def energy(self):
        if self.points is None:
            return "—"
        lo, hi = self.points
        if self.sample.meter.energy is None:
            # 只有四档能推出采样时恰好 100。档位不能保证到当前帧仍满。
            if lo == hi == 100:
                return "采100" if self.age else "100"
            return f"{lo}–{hi}"
        if not self.age:
            return str(lo)
        if self.sample.meter.period is None:
            return f"采{lo}"
        return f"≈{(lo + hi) // 2}"

    @property
    def counts(self):
        return self.sample.counts if self.sample else UNKNOWN


def after_draft(m, age, eta, p):
    # 上次读数到下波只经历一次初始等待。若中途到顶，超出的点不能先囤下。
    # min(100, e + x) - 花费 + y 等价于 min(e + x + y, 100 + y) - 花费。
    total = earnings(age + eta, m.period)
    later = earnings(eta, m.period)
    spend = cost(p, "draft")
    return tuple(
        min(100, min(m.energy + full, 100 + last) - spend)
        for full, last in zip(total, later, strict=True)
    )


def read(s, p, age, eta):
    if not s or p != s.p or not isfinite(age) or not 0 <= age <= STALE:
        return Reading(p)
    m = s.meter
    points = None
    if m.energy is not None:
        points = (m.energy, m.energy)
        if m.period:
            points = change(points, age, m.period)
    elif m.tier is not None:
        points = (m.tier * 25, min(100, m.tier * 25 + 24))

    def seconds(n):
        return max(0, ceil(n - age)) if n is not None else None

    draft = coop_charge.project(m.draft, age)
    strike = seconds(m.strike)
    nuke = seconds(m.nuke) if p != 1 else None
    status = ""
    if s.level is not None and s.level < 4:
        status = "locked"
    elif s.counts[3] == 0:
        status = "empty"
    elif p == 1 and strike is not None and age >= mandate.P1_PERIOD:
        # 两帧之间可能已经又施放并转完一轮。只撤短冷却灯，不影响皇权或征召。
        strike = None
        status = "stale"
    elif strike:
        status = "cooldown"
    elif strike == 0 and s.counts[3] and points and m.energy is not None and (m.period or not age):
        amount = cost(p, "strike")
        if points[1] < amount:
            status = "short"
        elif points[0] >= amount:
            status = "projected"
    advice = ""
    if (
        p in (0, 2)
        and s.level
        and s.level >= 10
        and eta is not None
        and isfinite(eta)
        and eta >= 0
    ):
        if m.nuke is not None and m.nuke > age + eta:
            advice = "cooldown"
        elif (
            nuke is not None
            and points
            and m.period
            and m.energy is not None
            and draft
            and draft.amount
        ):
            keep = change((m.energy, m.energy), age + eta, m.period)
            after = (
                after_draft(m, age, eta, p) if points[0] >= cost(p, "draft") else None
            )
            if keep[1] < 100:
                advice = "short"
            elif after and after[0] == 100:
                advice = "projected"
            elif after and after[1] < 100 and keep[0] == 100:
                advice = "hold"
            elif after:
                advice = "marginal"
    return Reading(p, s, age, points, draft, nuke, strike, advice, status)


def demo(p):
    """静态演示样本。不会写回本人识别、确认计时或配置。"""
    counts = (11, 4, 8, 8 if p == 1 else 6, 2, 1, 3, 1, 4, 1)
    m = mandate.Meter(
        79 if p != 1 else 44,
        3 if p != 1 else 1,
        (96, 144) if p == 2 else (34, 126),
        None if p == 1 else 15,
        0 if p == 1 else 8,
        coop_charge.Stock(2, 4, 37, 60),
    )
    return Sample(p, counts, 2 if p == 1 else 0, "missing" if p == 2 else "", 15, m)
