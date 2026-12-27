"""沃拉尊。关键帧采样、战局内的卫队/召回记录和纯读数。绘制不修改计时。"""

from __future__ import annotations
from dataclasses import dataclass, replace
from math import ceil, isfinite
import recall
import spear
from probe import cooldown

NAMES = {"pylon": "黑暗水晶塔", "hole": "黑洞", "guard": "暗影卫队", "main": "时间停止"}
CLOCKS = {
    "pylon": b"Abil/SOADarkPylon",
    "guard": b"Abil/SOAShadowGuardCalldown",
    "main": b"Abil/SOATimeFreeze",
    "target": b"Abil/CommanderPrestigeVorazunTimeStop",
}
AIR = frozenset(
    ("Carrier", "Battlecruiser", "Tempest", "BroodLord", "Devourer", "Guardian")
)
FLOCK = frozenset(
    (
        "CorsairMP",
        "Corruptor",
        "VikingFighter",
        "Phoenix",
        "Liberator",
        "Banshee",
        "Mutalisk",
        "Scout",
        "Scourge",
        "VoidRay",
        "Viper",
        "ArbiterMP",
    )
)
PERIOD = 180
STALE = spear.STALE


def costs(p):
    return {"pylon": 13 if p == 1 else 25, "hole": 25, "guard": 50}


def air_risk(units, tier):
    # 只看本波有等级依据的候选，避免从全局阵容推断早期空军。
    if not tier:
        return False
    ids = set(units)
    return bool(AIR & ids) or len(ids & FLOCK) >= 2


@dataclass(frozen=True)
class Sample:
    p: int
    ships: int
    strength: int
    lifetime: float
    stop_period: int | None
    on_map: int
    recall: recall.Snapshot | None = None
    energy: float | None = None
    maximum: int | None = None
    pylon: float | None = None
    guard: float | None = None
    stop: float | None = None
    guard_known: bool = True
    ships_known: bool = True


def measure(blob, data, slot, p, ally, ally_p, invalid=()):
    if slot not in (0, 1) or p not in (0, 1, 2, 3):
        return None

    def n(k, table="entry"):
        row = data[table].get(k)
        return row[slot][0] if row and len(row) > slot else 0

    def army(k):
        return n(k, "unit")

    if army("SoACasterVorazun") != 1 or ("unit", "SoACasterVorazun") in invalid:
        return None
    # 稀疏表中未出现的兵种可以为零。冲突后被移除的记录则没有人数依据。
    ships_known = ("unit", "CorsairMP") not in invalid
    guard_known = not any(
        key in invalid for key in (
            ("unit", "VorazunShadowGuard"),
            ("entry", "ShadowGuardSpawnCount"),
            ("entry", "MasteryVorazunShadowGuardDuration"),
        )
    )
    ships = army("CorsairMP")
    size = 2 + 2 * min(1, n("ShadowGuardSpawnCount"))
    points = n("MasteryVorazunShadowGuardDuration")
    extra = n("MasteryVorazunStartingAndMaxSoAEnergy")
    alive = army("VorazunShadowGuard")
    if not (
        0 <= ships <= 100
        and 0 <= points <= 30
        and 0 <= extra <= 30
        and 0 <= alive <= 1000
    ):
        return None
    # 单位出现至计时启动约 3 秒。P3 同时缩短基础时长和精通增量。
    life = 3 + (60 + 2 * points) * (0.6 if p == 3 else 1)
    period = 240 if n("SOATimeFreezeUpgrade") else 300
    if ("entry", "SOATimeFreezeUpgrade") in invalid:
        period = None
    roster = None
    if p == 1 and ships_known and not any(
        key in invalid for key in (
            ("unit", "DarkTemplarShakuras"), ("unit", "Oracle"),
            ("unit", "Nexus"), ("unit", "DarkPylon"),
            ("entry", "CorsairPermanentCloak"), ("entry", "SOARecallonDeath"),
        )
    ):
        cloak = n("CorsairPermanentCloak") == 1
        counts = (
            ships if cloak else 0,
            army("DarkTemplarShakuras"),
            army("Oracle") if cloak else 0,
        )
        if sum(counts) <= 100:
            roster = recall.sample(
                blob,
                slot,
                counts,
                n("SOARecallonDeath") == 1,
                army("Nexus") > 0 or army("DarkPylon") > 0,
                ally,
                ally_p,
            )
    base = Sample(p, ships, size, life, period, alive, roster,
                  guard_known=guard_known, ships_known=ships_known)
    if ("entry", "MasteryVorazunStartingAndMaxSoAEnergy") in invalid:
        return base
    cap = 200 + 3 * extra
    source = spear.caster(blob, slot, cap, min_links=5, anonymous=True)
    if not source:
        return base
    energy, links = source

    def cd(key, seconds):
        return cooldown(blob, slot + 1, links, CLOCKS[key], (0, seconds))

    tower = cd("pylon", 30 if p == 1 else 60)
    guard = cd("guard", PERIOD)
    stop = cd("target" if p == 3 else "main", period) if period and n("SOATimeFreeze") else None
    if guard is None and tower is None and stop is None:
        return base
    return replace(base, energy=energy, maximum=cap, pylon=tower, guard=guard, stop=stop)


@dataclass(frozen=True)
class Reading:
    p: int
    energy: int | None
    maximum: int | None
    age: int | None
    skills: tuple
    ships: int | None
    recall: recall.Ready | None
    stop: int | None
    period: int | None
    reserve: int | None
    batches: int
    lower_bound: bool
    air: bool
    guard_marked: bool
    stop_marked: bool

    @property
    def echoes(self):
        if self.reserve is None:
            return "—"
        return ("≥" if self.lower_bound else "") + str(self.reserve)

    @property
    def ready(self):
        return "—" if self.stop is None else f"{self.stop // 60:02}:{self.stop % 60:02}"

    def skill_text(self, s):
        if s.seconds is None:
            return "等同步"
        return "预计可用" if not s.seconds else s.compact()

    def hover(self, index):
        if index == -2:
            return (
                "cyan",
                "亚顿之矛 +0.281/秒",
                "等待本人同步"
                if self.energy is None
                else f"约{self.energy}/{self.maximum} · {self.age}秒前同步",
            )
        if index in (-3, -4, -5):
            s = self.skills[-index - 3]
            label = f"{NAMES[s.key]} · {s.cost}能量"
            note = self.skill_text(s)
            if self.air and s.key == "hole":
                note = "预留25能量 · " + note
            return "cyan", label, note
        if index == -6:
            return (
                "cyan",
                "时间停止 · 点此校时",
                ("手计 " if self.stop_marked else "预计 ") + self.ready,
            )
        if index == -7:
            if self.p == 1:
                r = self.recall
                if not r:
                    return "cyan", "紧急召回", "等待本人同步"
                return (
                    "cyan",
                    *tuple(
                        (r.split() + [r.note or "约可再次召回", "只计常隐主力"])[:2]
                    ),
                )
            return (
                "cyan",
                "海盗船 · 本人在场",
                ("预留25能量开黑洞" if self.air else "空攻见右侧第四行"),
            )
        if index == -8:
            if self.p == 1:
                r = self.recall
                if not r or r.ready is None:
                    return "cyan", "紧急召回 · 240秒", r.note if r else "等待本人同步"
                return (
                    "cyan",
                    "先知 " + r.split()[-1].split()[-1]
                    if r.counts[2]
                    else "按当前编队估算",
                    (
                        f"下波约{r.by_wave}/{sum(r.counts)}可召回"
                        if r.by_wave is not None
                        else "等下一波固定时间"
                    ),
                )
            if self.p == 3:
                return (
                    "cyan",
                    f"已记卫队 {self.batches} 批",
                    f"现在时停约返场 {self.echoes} 名",
                )
            return (
                "cyan",
                "黑洞 · 25能量",
                ("本波可能有强空军" if self.air else "按当前能量折算次数"),
            )
        return None

    def detail(self):
        v = "—" if self.energy is None else f"约{self.energy}/{self.maximum}"
        line = f"亚顿之矛 {v}  +0.281/秒"
        desc = "  ".join(
            (short + " " + self.skill_text(s))
            for short, s in zip(("塔", "黑洞", "卫队"), self.skills)
        )
        main = (
            "时停 "
            + self.ready
            + (
                " 手计"
                if self.stop_marked
                else " 预计"
                if self.stop is not None
                else " 等同步"
            )
        )
        if self.p == 3:
            main += f" · 已记卫队 {self.batches} 批，现约返场 {self.echoes} 名"
        elif self.guard_marked:
            main += " · 已记卫队"
        rows = [line, desc, main]
        if self.p == 1:
            r = self.recall
            if r:
                rows.append(
                    "紧急召回 "
                    + r.fraction
                    + "  "
                    + (" · ".join(r.split()) or "暂无常隐主力")
                )
                if r.note:
                    rows.append(r.note)
                elif r.by_wave is not None:
                    rows.append(f"按当前编队，下波预计可召回 {r.by_wave} 名。")
            else:
                rows.append("紧急召回 · 待同步")
        if self.air:
            rows.append("本波可能有强空军，留 25 能量开黑洞。")
        return "\n".join(rows)

    def alarm(self, sec, level):
        if self.stop is not None and 0 < self.stop <= 8:
            return "时停即将就绪"
        if sec is None or not 27 < sec <= 35:
            return ""
        if self.air:
            return "空军来袭？留25能量"
        if self.stop is not None and self.stop <= sec and level in ("高", "极高"):
            return "时停落点召回卫队" if self.p == 3 else "这波可留时间停止"
        return ""


class Tracker:
    def __init__(self):
        self.sample = None
        self.at = None
        self.manual = {}
        self.stop_base = None
        self.recall = recall.Tracker()
        self.casts = []  # 只登记部署卫队的技能时间。时停会再次造兵，不能按出生总数叠加。
        self.partial = False

    def _add(self, t, size, life, manual):
        if self.casts and t - self.casts[-1][0] < PERIOD - 1:
            if not manual and abs(t - self.casts[-1][0]) < 20:
                self.casts[-1] = (t, size, life, False)
            return
        self.casts.append((t, size, life, manual))

    def observe(self, now, s):
        if self.at is not None and now <= self.at:
            return
        if self.stop_base and s and self.stop_base[0] != s.p:
            self.__init__()
        if s and (s.stop_period is not None or not self.stop_base):
            # 丢帧只撤掉实时读数，不能把已核实的 300 秒手计周期改成 240 秒。
            self.stop_base = s.p, s.stop_period
        if not s or s.guard is None:
            if now >= PERIOD:
                self.partial = True
        elif s.p == 3:
            # 此次冷却能核实最近一轮部署。先去掉该轮暂记，再由实测重建，
            # 避免零冷却否定了手计，却仍给返场名册多算一批。
            self.casts = [
                row for row in self.casts
                if not (row[-1] and 1 < now - row[0] < PERIOD)
            ]
            if now - (self.at or 0) > PERIOD and now >= 2 * PERIOD:
                self.partial = True
            if 0 < s.guard <= PERIOD:
                cast = now + s.guard - PERIOD
                if cast >= PERIOD - 1:
                    if s.guard_known:
                        self._add(cast, s.strength, s.lifetime, False)
                    else:
                        self.partial = True
        self.recall.observe(now, s.recall if s else None)
        self.sample = s
        self.at = now
        if s:
            for key, cd in (("main", s.stop), ("guard", s.guard)):
                last = self.manual.get((s.p, key))
                if (
                    last is not None
                    and now > last + 1
                    and cd is not None
                ):
                    self.manual.pop((s.p, key))

    def mark(self, p, key, t):
        if key == "undo":
            self.manual.clear()
            self.casts = [row for row in self.casts if not row[-1]]
            return
        if key not in ("main", "guard"):
            return
        s = self.sample if self.sample and self.sample.p == p else None
        if key == "guard" and p == 3:
            if self.casts and t - self.casts[-1][0] < PERIOD - 1:
                return
            if not s:
                self.partial = True
            if not s or s.guard_known:
                self._add(t, s.strength if s else 4, s.lifetime if s else 75, True)
            else:
                self.partial = True
        self.manual[p, key] = t

    def read(self, p, now, sec=None, air=False):
        s = self.sample
        age = now - self.at if self.at is not None else -1
        if not s or p != s.p or not isfinite(age) or not 0 <= age <= STALE:
            s = None
        energy = spear.project_energy(s, age)

        def left(cd):
            return max(0, cd - age) if cd is not None else None

        def mark(key):
            t = self.manual.get((p, key))
            return t if t is not None and t <= now else None

        period = self.stop_base[1] if self.stop_base and self.stop_base[0] == p else 240
        used = mark("main")
        called = mark("guard")
        stop = left(s.stop) if s and period is not None else None
        guard = left(s.guard) if s else None
        if guard is not None:
            guard = max(guard, PERIOD - now)
        if stop is not None:
            stop = max(stop, period - now)
        if used is not None and period is not None:
            stop = max(0, used + period - now)
        if called is not None:
            guard = max(0, called + PERIOD - now)
            # 同刻部署已在本帧开始整段复用冷却时，当前能量就是扣费后的值。
            reflected = s and called == self.at and called >= PERIOD and s.guard == PERIOD
            if energy is not None and called >= self.at and not reflected:
                # 先结算施放时的能量上限，再扣费和计算施放后的恢复。
                before = min(s.maximum, s.energy + (called - self.at) * spear.RATE)
                energy = min(s.maximum, max(0, before - 50) + (now - called) * spear.RATE)
        cds = {"pylon": left(s.pylon) if s else None, "hole": 0, "guard": guard}
        spells = tuple(spear.limit(k, v, energy, cds[k]) for k, v in costs(p).items())
        ready = (
            recall.read(s.recall, self.recall.checked, age, sec)
            if s and p == 1
            else None
        )
        reserve = None
        batches = [row for row in self.casts if row[0] <= now] if p == 3 else []
        if p == 3 and (not s or s.guard_known) and (
            (s and s.guard is not None and not self.partial) or batches
        ):
            reserve = 0
            for t, size, life, manual in batches:
                if now >= t + life:
                    reserve += size
                elif s and self.at >= t + 3:
                    # 有时停生成的卫队混在场内时，先扣满本批，避免把仍存活的主身计入。
                    reserve += max(0, size - s.on_map)
        return Reading(
            p,
            None if energy is None else int(energy),
            s.maximum if energy is not None else None,
            int(age) if s else None,
            spells,
            s.ships if s and s.ships_known else None,
            ready,
            ceil(stop) if stop is not None else None,
            period,
            reserve,
            len(batches),
            self.partial or not s,
            air,
            called is not None,
            used is not None,
        )


def visible(app, sec=None, air=False):
    if not app.in_game:
        return None
    p = app._current_prestige_index()
    meter = app._eclipse
    now = app.game_time
    if not app.demo:
        return meter.read(p, now, sec, air)
    # 一组独立的演示数据。回看、切威望不污染实战记录。
    demo = Tracker()
    rows = tuple(
        (i, int(i >= 10), {0: 18, 1: 18, 2: 107, 10: 56}.get(i, 0)) for i in range(16)
    )
    roster = recall.Snapshot((10, 6, 0), rows, 1) if p == 1 else None
    demo.observe(1378, Sample(p, 10, 4, 75, 240, 4, roster, 21, 290, 8, 115, 31))
    if p == 3:
        demo.casts = [
            (773, 4, 75, False),
            (953, 4, 75, False),
            (1133, 4, 75, False),
            *demo.casts,
        ]
    demo.partial = False
    demo.manual = meter.manual.copy()
    if now > 1423:
        demo.at = now - 45
    return demo.read(p, max(1378, now), sec, air or p == 2)
