"""凯拉克斯的太阳锻炉。只接收 live 核对后的本人槽位，所有时间都是游戏秒。"""

from dataclasses import dataclass
from functools import cached_property
from math import ceil, floor, isfinite

import spear
from probe import cooldown

PERIOD = 6.3
PULSES = (0, 1, 3, 6)
CHRONO = b"Abil/SOAMapWideChrono"
START, REUSE, DURATION = 300, 240, 20
UNKNOWN, UNSET, PENDING, DONE = -1, 0, 1, 2
SOLAR = 4
TECH = (
    ("KaraxTurretRange", "强化瞄准", "炮台、巨石和电池射程 +2"),
    ("KaraxTurretAttackSpeed", "军械优化", "炮台和巨石攻速 +25%"),
    ("ShieldBatteryStructureBarrier", "强固屏障", "充能器可保护建筑"),
    ("KaraxEnergyRegenUpgrade", "快速恢复", "只加激励者和充能器回能"),
    ("SolarEfficiencyLevel", "太阳能利用率", "晶柱只算已完成等级"),
    ("SOARepairBeamExtraTarget", "强化修理系统", "重构光束多修两个目标"),
    ("SOAOrbitalStrikeUpgrade", "相位爆裂", "轨道轰炸附带眩晕"),
    ("SOASolarLanceUpgrade", "太阳耀斑", "射线枪留下持续火焰"),
)


def defense(p):
    # P2 仍能造护盾充能器。
    return (0, 2, 3) if p == 2 else (0, 1, 2, 3)


@dataclass(frozen=True)
class Power:
    energy: float
    maximum: int
    pulse: int
    bonus: float = 0
    remaining: float = 0
    uncertain: bool = False

    def gain(self, t, early):
        """下一次脉冲的相位未知。分别计算刚过一次、立即补一次两个边界。"""
        n = floor(t / PERIOD + 1e-9) + int(early)
        return spear.RATE * t + self.bonus * min(t, self.remaining) + self.pulse * n

    @cached_property
    def bounds(self):
        return self.full(True), self.full(False)

    def full(self, early):
        if self.energy >= self.maximum:
            return 0.0
        low, high = 0, (self.maximum - self.energy) / spear.RATE + 1
        for _ in range(36):
            mid = (low + high) / 2
            if self.energy + self.gain(mid, early) >= self.maximum:
                high = mid
            else:
                low = mid
        return high


@dataclass(frozen=True)
class Sample:
    p: int
    states: tuple
    level: int | None
    focus: tuple
    power: Power | None
    damaged: bool = False
    blocked: tuple = ()


def measure(blob, data, slot, p, seconds, invalid=()):
    if (
        slot not in (0, 1)
        or p not in range(4)
        or not data.get("entry")
        or not data.get("unit")
    ):
        return None

    def item(table, key):
        if (table, key) in invalid:
            return None
        if key not in data[table]:
            # 这是已经核实身份的稀疏表，无记录与检测到重复/损坏的记录分开处理。
            return (0, 0, 0)
        rows = data[table][key]
        if not rows or len(rows) != 4 or not rows[slot] or len(rows[slot]) != 3:
            return None
        return rows[slot]

    def count(key, table="unit", limit=65534):
        row = item(table, key)
        if row and type(row[0]) is int and 0 <= row[0] <= limit:
            return row[0]
        return None

    def progress(key):
        row = item("entry", key)
        if row:
            done, queued, left = row
            if (done, queued) == (0, 1):
                return (
                    PENDING
                    if isinstance(left, (float, int)) and 0 < left <= 600
                    else UNKNOWN
                )
            if (done, queued) in ((1, 0), (0, 0)):
                return DONE if done else UNSET
        return UNKNOWN

    if count("SoACasterKarax") != 1:
        return None
    levels = [progress(TECH[SOLAR][0] + str(i)) for i in range(1, 4)]
    # 不从三级记录猜前两级。正在研究的下一级也不能提前提高回能。
    level = levels.count(DONE)
    if (
        UNKNOWN in levels
        or levels != sorted(levels, reverse=True)
        or levels.count(PENDING) > 1
    ):
        level = None
    states = [
        progress(k) if i != SOLAR else UNKNOWN for i, (k, _, _) in enumerate(TECH)
    ]
    if level is not None:
        states[SOLAR] = PENDING if PENDING in levels else DONE if level else UNSET
    active, broken = count("SolarForge"), count("DamagedSolarForge")
    damaged = (active, broken) == (0, 1)
    running = (active, broken) == (1, 0)
    power = None
    points = count("MasteryKaraxStartingAndMaxSoAEnergy", "entry", 30)
    if points is not None and level is not None and (running or damaged or not level):
        maximum = 200 + 3 * points
        # 同一槽同时出现有名和无名施法器时，不能先取有名记录而忽略冲突。
        candidate = spear.caster(blob, slot, maximum, min_links=5, anonymous=True)
        # 无名施法器还需能连回本人的凯拉克斯技能，含 P3 开场冷却。
        if candidate and (
            spear.caster(blob, slot, maximum, min_links=5) == candidate or any(
                cooldown(blob, slot + 1, candidate[1], key, periods) is not None
                for key, periods in (
                    (CHRONO, (0, START, REUSE)),
                    (b"Abil/SOAPurifierBeam", (0, 450, 360, 180)),
                    (b"Abil/SOAThermalLanceActivate", (0, 120, 60)),
                )
            )
        ):
            energy, links = candidate
            pulse = PULSES[level] if running else 0
            bonus = remaining = 0
            uncertain = False
            if p != 3 and seconds >= START:
                mastery = count("MasteryKaraxSoAChronoRegen", "entry", 30)
                cd = cooldown(blob, slot + 1, links, CHRONO, (REUSE,))
                uncertain = mastery is None or bool(mastery and cd is None)
                if mastery and cd is not None:
                    remaining = max(0, cd - (REUSE - DURATION))
                    bonus = mastery * 0.15 if remaining else 0
            power = Power(energy, maximum, pulse, bonus, remaining, uncertain)

    tower = p != 2 and bool(count("PhotonCannon") or count("KhaydarinMonolith"))
    battery = bool(count("ShieldBattery"))
    sentry = bool(count("SentryPhasing") or count("SentryPurifier"))
    relevant = (tower or battery, tower, battery, battery or sentry)
    desired = [i for i in defense(p) if relevant[i] or p == 1]
    if p == 1:
        desired.append(5)
    if p == 3:
        desired = [4, 6, 7] + desired

    # 缺前置只在悬停里解释。已研究和在研不随建筑损毁而回退。
    rank = count("CommanderLevel", "entry") or 0
    council = count("TwilightCouncil")
    prerequisites = (
        count("Forge"),
        count("Forge"),
        count("Forge"),
        council,
        running
        and (
            level == 0
            or (level == 1 and council)
            or (level == 2 and (count("RoboticsBay") or count("FleetBeacon")))
        ),
        running and count("CyberneticsCore"),
        running and council,
        running and council,
    )
    blocked = []
    focus = []
    for i, required in enumerate((1, 1, 6, 4, 8 if level == 2 else 1, 8, 12, 12)):
        needs = states[i] == UNSET or (
            i == SOLAR and level in (1, 2) and states[i] != PENDING
        )
        if not needs:
            continue
        if not prerequisites[i] or 0 < rank < required:
            blocked.append(i)
        elif i in desired and (rank >= required or required == 1):
            focus.append(i)
    return Sample(p, tuple(states), level, tuple(focus), power, damaged, tuple(blocked))


@dataclass(frozen=True)
class Reading:
    sample: Sample
    age: int | None = None
    energy: int | None = None
    rate: str = "—"
    eta: str = "—"
    interval: str = ""
    waste: str = ""
    hot: bool = False

    def title(self, i):
        name = TECH[i][1]
        if self.sample.states[i] == UNKNOWN:
            return name + " · 待同步"
        if i == SOLAR:
            v = self.sample.level
            return name + (
                f" {v}→{v + 1}" if self.sample.states[i] == PENDING else f" {v}级"
            )
        return name + " · " + ("未研究", "研究中", "已完成")[self.sample.states[i]]

    def hover(self, idx):
        s = self.sample
        if idx == -2:
            if self.energy is None:
                return "cyan", "亚顿之矛 · 待同步", "等本人能量和锻炉数据"
            hint = self.waste or "预计满能 " + self.interval
            if s.power.uncertain:
                hint = "时空未核 · 仅算常规回能"
            elif s.damaged:
                hint = "锻炉受损 · 暂停补能"
            return (
                "gold" if self.hot else "cyan",
                f"约{self.energy}/{s.power.maximum} · {self.age}秒前采样",
                hint,
            )
        i = -3 - idx
        if i in (*defense(s.p), 4, 5, 6, 7):
            note = TECH[i][2]
            if i in s.blocked:
                note = "前置、建筑或等级未确认"
            if i == SOLAR and s.states[i] == PENDING:
                note = "研究中 · 按已完成等级计算"
            return "cyan", self.title(i), note

    def detail(self):
        s = self.sample
        if self.age is None:
            return "等待本人的科技与亚顿之矛快照。"
        head = f"快照 {self.age} 秒前 · 回能待确认"
        if self.energy is not None:
            head = (
                f"约 {self.energy}/{s.power.maximum}  {self.rate}  满能 {self.interval}"
            )
            if self.waste:
                head += "\n" + self.waste
            if s.damaged:
                head += " · 锻炉受损"
            if s.power.uncertain:
                head += "\n时空波动待核对，暂按常规回能估算"
            elif s.power.remaining > self.age:
                head += f" · 时空波动余 {ceil(s.power.remaining - self.age)} 秒"

        def line(ids):
            return "  ".join(
                ("射程", "攻速", "屏障", "回能", "效率", "修理", "爆裂", "耀斑")[i]
                + {UNKNOWN: "?", UNSET: "○", PENDING: "◐", DONE: "◆"}[s.states[i]]
                for i in ids
            )

        return "\n".join(
            (
                head,
                "防御  " + line(defense(s.p)),
                self.title(SOLAR) + "  " + line((5, 6, 7)),
            )
        )


def read(p, sample, age, wave=None):
    if not sample or sample.p != p or not isfinite(age) or not 0 <= age <= spear.STALE:
        return Reading(Sample(p, (UNKNOWN,) * len(TECH), None, (), None))
    power = sample.power
    if power is None:
        return Reading(sample, int(age))
    # 实测帧之间只外推，不假定有新的施法、消费或科技完成。
    energy = min(power.maximum, int(power.energy + power.gain(age, False)))
    rate = spear.RATE + power.pulse / PERIOD
    if age < power.remaining:
        rate += power.bonus
    a, b = [max(0, end - age) for end in power.bounds]
    lo, hi = floor(a + 1e-6), ceil(b - 1e-6)
    interval = (
        f"{lo}–{hi}s"
        if b - a >= 0.75
        else "≈" + (spear.clock(hi) if hi >= 60 else f"{hi}s")
    )
    # 仅当完整页是过长区间才压成单个估计值。已有单值时，两处必须同秒。
    eta = "≈" + spear.clock(round((a + b) / 2)) if hi > 99 and b - a >= 0.75 else interval
    if not hi:
        eta = interval = "已满" if power.energy == power.maximum and age < 1 else "约满"
    hot = wave is not None and isfinite(wave) and wave > b and not power.uncertain
    waste = ""
    if hot:
        excess = lambda early: max(
            0, power.energy + power.gain(age + wave, early) - power.maximum
        )
        minimum, maximum = floor(excess(False)), ceil(excess(True))
        if maximum:
            waste = f"下波前预计溢出{minimum}–{maximum}点"
    return Reading(
        sample, int(age), energy, f"+{rate:.2f}/s", eta, interval, waste, hot
    )


def visible(a, wave=None):
    if not a.in_game:
        return None
    p = a._current_prestige_index()
    if a.demo:
        demo = Sample(
            p,
            (DONE, UNSET, PENDING, DONE, DONE, DONE, UNSET, PENDING),
            2,
            (6,) if p == 3 else () if p == 2 else (1,),
            Power(270, 290, 3),
        )
        return read(p, demo, max(0, a.game_time - 1378) % 40, wave)
    return read(p, a._forge, a.game_time - a._live_time, wave)
