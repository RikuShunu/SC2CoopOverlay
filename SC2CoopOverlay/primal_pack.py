"""德哈卡 P2 三位首领。只读玩家技能区。没有可靠记录时允许按游戏秒手计。"""

from dataclasses import dataclass
from math import ceil, isfinite

import probe

NAMES = ("格里维格", "穆尔瓦", "达克伦")
UNITS = ("DehakaGlevig", "DehakaMurvar", "DehakaDakrun")
LINKS = tuple(("Abil/" + name + "TopBar").encode("ascii") for name in UNITS)
# LibCOMI 的首次完工冷却，和 P2 的 360 - 120 秒复用冷却分别核验。
FIRST = (120, 60, 60)
PERIOD = 240
STALE = 45
PRESTIGE = "CommanderPrestigeDehakaPackLeaders"
EMPTY = (None, None, None)


@dataclass(frozen=True)
class Sample:
    left: tuple = EMPTY
    active: int | None = None
    mastery: int | None = None
    conflict: bool = False
    unavailable: tuple = ()


@dataclass(frozen=True)
class Row:
    name: str
    seconds: int | None
    text: str
    manual: bool
    blocked: bool
    ready: bool
    catch: bool | None


def measure(blob, data, me, p, invalid=()):
    """游戏链接可从本机数据确认。玩家区布局尚无本人 P2 实帧，拒绝猜测缺项。"""
    if (
        type(me) is not int or me not in (0, 1) or type(p) is not int or p != 2
        or not isinstance(blob, (bytes, bytearray))
        or not isinstance(data, dict)
        or not isinstance(data.get("entry"), dict)
        or not isinstance(data.get("unit"), dict)
    ):
        return None

    def count(key, table="unit"):
        rows = data.get(table, {}).get(key)
        if (
            not isinstance(rows, (list, tuple)) or len(rows) != 4
            or (table, key) in invalid
            or any(not isinstance(r, (list, tuple)) or not r or type(r[0]) is not int
                   for r in rows)
        ):
            return None
        if table == "entry" and (len(rows[me]) != 3 or any(rows[me][1:])):
            return None
        return rows[me][0]

    if (
        count("DehakaCommander", "entry") != 1
        or count(PRESTIGE, "entry") != 1
        or count("CoopCasterDehaka") != 1
        or any(
            row[0] for rows in (
                data["entry"]["DehakaCommander"], data["entry"][PRESTIGE],
                data["unit"]["CoopCasterDehaka"],
            )
            for i, row in enumerate(rows) if i != me
        )
        or any(
            ("entry", name) in invalid or (
                name in data["entry"] and count(name, "entry") != 0
            )
            for name in ("CommanderPrestigeDehakaClone", "CommanderPrestigeDehakaDevour")
        )
    ):
        return None
    alive = tuple(count(name) for name in UNITS)
    if any(n not in (0, 1) for n in alive) or sum(alive) > 1:
        return Sample(conflict=True)
    active = alive.index(1) if 1 in alive else None
    points = count("MasteryDehakaBossTimedLife", "entry")
    if points is not None and not 0 <= points <= 30:
        points = None
    left = []
    unavailable = []
    zone = probe.player_zone(blob, me)
    for i, name in enumerate(UNITS):
        # 单位计数不证明巢穴已竣工。还需同一玩家区的有效初冷或复用记录。
        link, periods = LINKS[i], (FIRST[i], PERIOD)
        timer = probe.player_timers(blob, me, ((link, periods),))
        value = None
        den = name + "Structure"
        if timer and count(den) == 1:
            seconds, period = timer[0]
            other = probe.cooldowns(blob, me + 1, None, link, periods)
            if other in ((), (seconds,)) and (
                i != active or (period == PERIOD and seconds >= PERIOD - _lock(points))
            ):
                value = seconds
        if value is None and (
            ("unit", den) in invalid or den in data["unit"] and count(den) != 1
            or zone and link in zone[1]
        ):
            unavailable.append(i)
        left.append(value)
    return Sample(tuple(left), active, points, unavailable=tuple(unavailable))


def _lock(points):
    # 1 秒出场、60 秒存续、每点精通 0.6 秒、1 秒退场，额外留 1 秒给结算。
    # 提前退场时，由后续可核验的在场记录解除互斥。
    return ceil(63 + 0.6 * (30 if points is None else points))


class Tracker:
    def __init__(self):
        self.at = -1
        self.sample = None
        self.manual = {}
        self.busy_until = -1

    def observe(self, t, sample):
        if not _time(t) or t <= self.at:
            return
        self.at, self.sample = t, sample
        if sample is None:
            return
        # 在收到新证据时淘汰旧手计，否则样本过期或断线后会再次提前报好。
        # 标记后迟到的旧帧不作废标记。空缺读数也不能当成冷却为零。
        for i, (marked, duration) in tuple(self.manual.items()):
            if t <= marked:
                continue
            left = sample.left[i]
            due = marked + PERIOD
            if (
                sample.conflict
                or i in sample.unavailable
                or (left is not None and (t + left > due or t >= due))
                or (sample.active == i and t >= marked + duration)
            ):
                del self.manual[i]
        if sample.conflict:
            self.busy_until = t + _lock(None)
        elif sample.active is not None:
            left = sample.left[sample.active]
            age = PERIOD - left if left is not None else 0
            self.busy_until = t + max(2, _lock(sample.mastery) - age)
        else:
            # 较新的完整在场读数能够确认提前退场，但仍须保留退场动画。
            if t < self.busy_until:
                self.busy_until = min(self.busy_until, t + 2)
            for i, (marked, duration) in self.manual.items():
                if (
                    marked + 1 < t < marked + duration
                    and sample.left[i] is not None
                    and abs(t + sample.left[i] - marked - PERIOD) <= 2
                ):
                    self.manual[i] = marked, min(duration, t + 2 - marked)

    def mark(self, index, now, undo=False):
        if type(index) is not int or index not in (0, 1, 2) or not _time(now):
            return False
        if undo:
            return self.manual.pop(index, None) is not None
        if index in self.manual and now < self.manual[index][0] + PERIOD:
            return False
        s = self.sample if 0 <= now - self.at <= STALE else None
        self.manual[index] = now, _lock(s.mastery if s else None)
        return True

    def read(self, now, wave_at=None):
        """wave_at 为下一波的绝对游戏秒。只比较技能和互斥，不判断落点或视野。"""
        if not _time(now):
            return tuple(Row(n, None, "—", False, False, False, None) for n in NAMES)
        age = now - self.at
        s = self.sample if 0 <= age <= STALE else None
        lock = self.busy_until if age >= 0 else -1
        for t, duration in self.manual.values():
            if t <= now:
                lock = max(lock, t + duration)
        blocked = now < lock
        future = _time(wave_at) and wave_at >= now
        out = []
        for i, name in enumerate(NAMES):
            mark = self.manual.get(i)
            manual = bool(mark and 0 <= now - mark[0] <= PERIOD + STALE)
            due = None
            if manual:
                due = mark[0] + PERIOD
            if s and not s.conflict and s.left[i] is not None:
                observed = self.at + s.left[i]
                # 手计即将结束时可能已观测到下一次召唤，不能以手计零值盖掉新冷却。
                if due is None or (self.at > mark[0] and observed > due):
                    due, manual = observed, False
            if s and (s.conflict or i in s.unavailable) and due is not None and due <= now:
                due = None
            seconds = ceil(max(0, due - now)) if due is not None else None
            ready = seconds == 0 and not blocked
            catch = None
            if future and due is not None:
                if due > wave_at:
                    catch = False
                elif wave_at >= lock and not (s and (s.conflict or i in s.unavailable)):
                    catch = True
            if seconds is None:
                text = "—"
            elif seconds:
                text = ("手" if manual else "") + str(seconds)
            elif blocked:
                text = "互斥"
            else:
                text = "手好" if manual else "可用"
            out.append(Row(name, seconds, text, manual, blocked, ready, catch))
        return tuple(out)


def _time(t):
    return type(t) in (int, float) and isfinite(t) and t >= 0
