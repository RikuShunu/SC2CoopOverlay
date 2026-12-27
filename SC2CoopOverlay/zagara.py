"""扎加拉挂件的数据与计时。只使用游戏秒，绝不根据按键、部队减少或空表猜施法。"""

from dataclasses import dataclass
from math import ceil

from probe import cooldown

STALE = 45
HATCH = 30
FIRST_DROP = 600
PERIOD = {"tunnel": 20, "drop": 120}
NAME = {
    "bane": "爆虫",
    "scourge": "爆蚊",
    "aberration": "畸变体",
    "corruptor": "腐化者",
    "tunnel": "深槽虫道",
    "drop": "感染空投",
}
SLOTS = {
    0: ("bane", "scourge"),
    1: ("bane", "scourge"),
    2: ("aberration", "corruptor"),
    3: ("tunnel", "drop"),
}
ACTIONS = {
    0: {"bane": "爆虫刚孵化"},
    1: {"bane": "爆虫刚孵化", "scourge": "爆蚊刚孵化"},
    2: {},
    3: {"tunnel": "已钻虫道", "drop": "已砸蟑螂"},
}
# 腐蚀强酸、毒囊爆裂和剧毒孢子也用于畸变体/腐化者阵亡孵出的单位。
TECH = (
    ("AberrationArmorAura", "肉身掩体"),
    ("HotSBanelingCorrosiveBile", "腐蚀强酸"),
    ("HotSRupture", "毒囊爆裂"),
    ("ScourgeSplashDamage", "剧毒孢子"),
)
BANELINGS = (
    "Baneling",
    "BanelingBurrowed",
    "HotSSplitterlingBig",
    "HotSSplitterlingBigBurrowed",
    "HotSHunter",
    "HotSHunterBurrowed",
)
NESTS = ("BanelingNest", "ScourgeNest")


@dataclass(frozen=True)
class Sample:
    p: int
    pair: tuple[int, int]
    nests: tuple[int, int]
    tech: tuple[bool, ...]
    supply: float | None
    hero: bool
    cds: tuple[float | None, float | None]

    @property
    def capped(self):
        return self.p == 1 and self.supply is not None and 140 <= self.supply <= 150


def measure(blob, data, slot, p, troops):
    """live.read_frame 已确认本人。稀疏单位表缺项只在有己方基准单位时视作 0。"""
    if slot not in (0, 1) or p not in ACTIONS:
        return None
    units, entries = data["unit"], data["entry"]

    def count(*keys):
        total = 0
        for key in keys:
            if key not in units:
                continue
            row = units[key]
            if len(row) != 4 or not row[slot]:
                raise ValueError(key)
            n = row[slot][0]
            if type(n) is not int or not 0 <= n <= 400:
                raise ValueError(key)
            total += n
        return total

    try:
        if not count(
            "Drone",
            "Hatchery",
            "Lair",
            "Hive",
            "ZagaraVoidCoop",
            "ZagaraVoidCoopBurrowed",
        ):
            return None
        heroes = count("ZagaraVoidCoop", "ZagaraVoidCoopBurrowed")
        if heroes > 1:
            return None
        pair = (
            (
                count("InfestedAbomination", "InfestedAbominationBurrowed"),
                count("ZagaraCorruptor", "Corruptor"),
            )
            if p == 2
            else (count(*BANELINGS), count("Scourge"))
        )
        nests = tuple(count(k) for k in NESTS)
        tech = tuple(
            k in entries and len(entries[k]) == 4 and entries[k][slot][0] == 1
            for k, _ in TECH
        )
        # 仅计算可确认的下界。不能把人口上限当成现有补给容量。
        supply = (
            sum(troops.supply) + count("Drone", "DroneBurrowed") if troops else None
        )
    except (IndexError, TypeError, ValueError):
        return None
    cds = (None, None)
    if p == 3 and heroes == 1:
        # 国服合作数据的 Cooldown.Link。虫道与其他潜地技能共用链接，必须再核对
        # 本人威望、唯一英雄、记录两处归属及周期。记录缺失或冲突不代表已经转好。
        cds = (
            cooldown(blob, slot + 1, None, b"Abil/ImpalerDeepBurrow", (20,)),
            cooldown(blob, slot + 1, None, b"ZagaraVoidCoopInfestedPods", (120,)),
        )
    return Sample(p, pair, nests, tech, supply, bool(heroes), cds)


@dataclass(frozen=True)
class Meter:
    key: str
    value: int | None = None
    wait: int | None = None
    source: str = ""
    tech: tuple[bool, ...] = ()
    ready_in: float | None = None

    @property
    def title(self):
        return NAME[self.key]

    @property
    def clock(self):
        if self.wait is None:
            return "—"
        if self.wait <= 0:
            return "就绪"
        return (
            f"{self.wait // 60}:{self.wait % 60:02}"
            if self.wait >= 60
            else str(self.wait)
        )

    @property
    def desc(self):
        if self.key in PERIOD:
            if self.wait is None:
                return self.source or "待确认"
            return (
                ("预计就绪" if self.wait <= 0 else f"{self.wait} 秒")
                + " · "
                + self.source
            )
        return "待同步" if self.value is None else f"×{self.value}"

    def hover(self, action):
        title = self.title + "  " + self.desc
        if self.key in PERIOD:
            return title, "施放后可点图标校时"
        if self.tech:
            names = TECH[:3] if self.key == "aberration" else TECH[3:]
            missing = "、".join(n for (_, n), ok in zip(names, self.tech) if not ok)
            return title, "缺 " + missing if missing else "相关科技已完成"
        if not action:
            return title, "本人在场数量"
        if self.wait is not None:
            return title, f"约 {self.wait} 秒 · 点击重计"
        return title, self.source or "孵化时点此校时"


@dataclass(frozen=True)
class Reading:
    p: int
    meters: tuple[Meter, Meter]
    abathur: bool = False
    near_cap: bool = False

    def alarm(self):
        if self.p == 3:
            drop = self.meters[1]
            if drop.wait is not None and 0 < drop.wait <= 5:
                return "感染空投快好了"
        if self.near_cap:
            return "接近满人口 · 留孵化位"
        return ""

    def before_wave(self, sec):
        """两枚时钟用相同游戏秒。波次不确定、技能已用或未知就不点亮。"""
        if self.p != 3 or sec is None:
            return False
        meter = self.meters[1]
        wait = meter.ready_in if meter.ready_in is not None else meter.wait
        return wait is not None and 0 < wait <= sec <= 60

    def explain(self):
        a, b = self.meters
        summary = f"{a.title} {a.desc}　{b.title} {b.desc}"
        if self.p == 3:
            return summary + "\n2 级解锁空投。横线表示待确认，施放后可点图标校时。"
        if self.p == 2:
            if not a.tech:
                return summary + "\n等待本人科技记录。"
            missing = [name for (_, name), ok in zip(TECH, a.tech + b.tech) if not ok]
            return (
                summary
                + "\n"
                + ("未完成　" + "、".join(missing) if missing else "四项关联科技已完成")
            )
        notes = [
            m.title
            + " "
            + (f"约 {m.wait} 秒" if m.wait is not None else m.source or "待校时")
            for m in self.meters
            if m.key in ACTIONS[self.p]
        ]
        return (
            summary
            + "\n"
            + "　".join(notes)
            + "\n免费孵化后点图标。30 秒一轮估算，卡人口后请重计。"
        )


def _skill(key, now, cast_at, sample, at, demo):
    """只有具体施放时刻或有效的剩余时间才能推算下一次就绪，不按整局固定循环。"""
    period = PERIOD[key]
    if sample and not sample.hero and (cast_at is None or cast_at <= at):
        return Meter(key, source="本体待确认")
    if key == "drop" and now < FIRST_DROP:
        return Meter(
            key, wait=ceil(FIRST_DROP - now), source="首轮", ready_in=FIRST_DROP - now
        )
    due = None
    source = ""
    if cast_at is not None:
        due, source = cast_at + period, "手计"
    elif demo:
        # 第一次用于预览亮环与就绪。随后演示施放，避免接敌时底栏一直为横线。
        start = 1378
        if key == "drop":
            due = start + 7 if now < start + 11 else start + 11 + period
        else:
            due = start + 9 if now < start + 13 else start + 13 + period
        source = "演示"
    elif sample:
        remaining = sample.cds[0 if key == "tunnel" else 1]
        if remaining is not None and 0 <= remaining <= period:
            due, source = at + remaining, "同步"
    if due is None or now >= due + 4:
        return Meter(key)
    return Meter(
        key, wait=max(0, ceil(due - now)), source=source, ready_in=max(0, due - now)
    )


def _unit(key, index, p, now, mark, sample, demo):
    value = sample.pair[index] if sample else None
    if p == 2:
        tech = ()
        if sample:
            tech = sample.tech[:3] if index == 0 else sample.tech[3:]
        return Meter(key, value, tech=tech)
    if key not in ACTIONS[p]:
        return Meter(key, value)
    if sample and sample.nests[index] != 1:
        issue = "多个巢穴 · 请核对" if sample.nests[index] else "未发现巢穴"
        return Meter(key, value, source=issue)
    if sample and sample.capped:
        return Meter(key, value, source="接近满人口 · 暂停估计")
    if demo and mark is None:
        mark = 1378 - (7 if index == 0 else 21)
    # 手动校时才引入相位。没有后续有效快照时，超过三轮停止外推。
    if mark is None or (not sample and now - mark >= 3 * HATCH):
        return Meter(key, value)
    wait = ceil(HATCH - (now - mark) % HATCH)
    return Meter(key, value, wait)


class Tracker:
    """每局一份。observe 只收新快照，mark 只记本局手动操作，read 可重复调用。"""

    def __init__(self):
        self.sample = None
        self.ally = ""
        self.at = None
        self.marks = {}
        self.cap_since = None
        self.last_valid = None
        self.hero_missing = False

    def observe(self, t, sample, ally):
        if self.at is not None and t <= self.at:
            return
        self.sample, self.at, self.ally = sample, t, ally if sample else ""
        if not sample or not sample.capped:
            self.cap_since = None
        elif self.cap_since is None:
            self.cap_since = t
        if not sample:
            return
        prev_p, prev_t = self.last_valid or (sample.p, 0)
        if prev_p != sample.p:
            # 新威望只清除更早的旧威望手记，不能清掉用户已在新威望下做的校时。
            self.marks = {
                k: v for k, v in self.marks.items() if k[0] == sample.p or v > t
            }
            self.hero_missing = False
            prev_t = 0
        self.last_valid = sample.p, t
        for i, key in enumerate(("bane", "scourge")):
            mark = self.marks.get((sample.p, key))
            # 三轮无有效观测后相位已丢失，不能在重连时复活旧倒数。
            if (
                mark is not None
                and mark <= t
                and (
                    sample.nests[i] != 1
                    or sample.capped
                    or t - max(mark, prev_t) >= 3 * HATCH
                )
            ):
                self.marks.pop((sample.p, key), None)
        # 同步优先于更早的手计，不能用旧快照覆盖之后的点击。
        if sample.p == 3:
            self.hero_missing = not sample.hero
            for i, key in enumerate(("tunnel", "drop")):
                mark = self.marks.get((3, key))
                if mark is not None and (
                    (not sample.hero and mark <= t)
                    or (sample.cds[i] is not None and mark < t)
                ):
                    self.marks.pop((3, key), None)

    def mark(self, p, key, now):
        if key == "undo":
            self.marks = {k: v for k, v in self.marks.items() if k[0] != p}
        elif key == "drop" and now < FIRST_DROP:
            return
        elif key in ACTIONS.get(p, {}):
            s = self.sample
            if s and s.p == p and 0 <= now - self.at <= STALE:
                if key in ("bane", "scourge") and (
                    s.capped or s.nests[SLOTS[p].index(key)] != 1
                ):
                    return
                if key in PERIOD and not s.hero and now == self.at:
                    return
            self.marks[p, key] = now

    def read(self, p, now, demo=False):
        s = self.sample
        if s and (s.p != p or not 0 <= now - self.at <= STALE):
            s = None
        if demo:
            s = Sample(
                p,
                (8, 5) if p == 2 else (24, 16),
                (1, 1),
                (True, False, True, True),
                105,
                True,
                (None, None),
            )
        near = bool(
            s
            and s.capped
            and self.cap_since is not None
            and 0 <= now - self.cap_since < 4
        )
        meters = []
        for i, key in enumerate(SLOTS[p]):
            mark = self.marks.get((p, key))
            if mark is not None and not 0 <= mark <= now:
                mark = None
            if key in PERIOD:
                if self.hero_missing and not s and mark is None:
                    meters.append(Meter(key, source="本体待确认"))
                else:
                    meters.append(_skill(key, now, mark, s, self.at, demo))
            else:
                meters.append(_unit(key, i, p, now, mark, s, demo))
        return Reading(
            p, tuple(meters), bool(s and (demo or self.ally == "Abathur")), near
        )


def visible(app):
    if not app.in_game:
        return None
    return app._brood.read(app._current_prestige_index(), app.game_time, app.demo)
