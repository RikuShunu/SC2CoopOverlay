"""天界封锁的集结和时停校时。只改本局尚未预警的主波，不回写原时间表。"""

from math import isfinite

MAP = "天界封锁"
# 同图录像首波兵种能唯一确定且后续两路出生已核对的编队。
# 两个标题都可能匹配的首波、异虫、纯空军和新编队不推断。
ENTRY = {
    "Masters and Machines": 2,
    "Towering Walkers": 2,
    "Disruptive Artillery": 2,
    "Siege of Storms": 2,
    "Shadow Disruption": 2,
    "Vanguard of Aiur": 2,
    "Raiding Party": 4,
    "Machines of War": 4,
    "Shadow Tech": 4,
    "Classic Mech": 4,
}
STEP = 1 / 16
PERIOD = 240
OPENING = 1.4375


def stop_sample(frame, owner):
    """天锁和列车共用本人时停证据。校时量分别由各自的地图决定。"""
    s = getattr(frame, "eclipse", None)
    if (
        frame.cid != "Vorazun"
        or type(frame.t) not in (int, float) or not 0 <= frame.t <= 86400
        or type(frame.slot) is not int
        or frame.slot not in (0, 1)
        or owner != (frame.cid, frame.slot)
        or frame.lines is None
        or type(frame.prestige) is not int or frame.prestige not in (1, 3)
        or not s
        or s.p != frame.prestige
        # 只有升级后周期已核实。P3 由 vorazun.measure 读取目标技能。
        or s.stop_period != PERIOD
        or type(s.stop) not in (int, float)
        or not 0 <= s.stop <= PERIOD
        or s.stop % STEP
    ):
        return
    return (owner, s.p), frame.t, s.stop


def _reading(frame, owner, comps):
    if (not frame.cid or type(frame.slot) is not int or frame.slot not in (0, 1)
            or owner != (frame.cid, frame.slot) or frame.lines is None
            or type(frame.prestige) is not int or not 0 <= frame.prestige <= 3):
        return
    # 只用 probe.enemy 校验过的当前帧完整标题，不能用下拉框或上一帧的值。
    matches = [c["id"] for c in comps if c["zh"] == frame.comp]
    if len(matches) == 1 and matches[0] in ENTRY:
        sample = stop_sample(frame, owner)
        return (owner, frame.prestige, matches[0]), frame.t, sample[2] if sample else None


class Tracker:
    def __init__(self):
        self.previous = self.identity = self.last_cast = None
        self.latest = None
        self.streak = 0
        self.ai = None
        self.pause = 0
        self.extra = {}

    def _sync_clock(self, frame):
        """读取整局 AI 钟的净停顿，和谁施放时停无关。"""
        s = getattr(frame, "ai_clock", None)
        elapsed = getattr(s, "elapsed", None)
        if (getattr(s, "t", None) != frame.t or type(elapsed) not in (int, float)
                or not 0 < elapsed <= frame.t or elapsed % STEP):
            return False
        if self.ai and not 0 <= elapsed - self.ai.elapsed <= frame.t - self.ai.t:
            return False
        self.ai = s
        self.pause = max(0, frame.t - elapsed - OPENING)
        return True

    def observe(self, frame, owner, data, now, lead, alerted, clearance):
        if (MAP in data.shifts or type(frame.t) not in (int, float) or not 0 <= frame.t <= 86400
                or type(now) not in (int, float) or not isfinite(now)
                or self.latest is not None and frame.t <= self.latest):
            return
        self.latest = frame.t
        old = self.previous
        self.previous = current = _reading(frame, owner, data.comps)
        same = current and old and current[0] == old[0] and frame.t - old[1] <= 35
        self.streak = self.streak + 1 if same else int(bool(current))
        if (owner is not None and frame.slot is not None and owner != (frame.cid, frame.slot)
                or self.identity and current and self.identity != current[0]):
            return
        t = frame.t
        previous = self.identity, self.pause
        direct = self._sync_clock(frame)
        # 编队进场与时停是两项独立证据。连续三次核实本人、威望与编队，
        # 即使本人没有时停也要计入每次召集的耗时。队友的冷却不参与推算。
        if not self.identity and self.streak >= 3:
            self.identity = current[0]
        # 新冷却必须发生于两次采样之间，且技能已可用。开场冷却
        # 及同一次施放的递减余时不能重复入账。
        if same and current[2] and old[2] is not None:
            cast = t + current[2] - PERIOD
            if (cast >= max(PERIOD, old[1] + old[2]) - STEP
                    and (self.last_cast is None or cast - self.last_cast >= PERIOD - STEP)):
                self.last_cast = cast
                self.identity = current[0]
                if not direct:
                    self.pause += 20
        if previous == (self.identity, self.pause):
            return
        events = data.schedules[MAP]["events"]
        bases = sorted({e["base"] for e in events if e.get("wave")})
        frozen = {base for name, base, _ in alerted if name == MAP}
        for e in events:
            if not e.get("wave"):
                continue
            base = e["base"]
            due = base + self.extra.get(base, 0)
            if due <= max(t, now) + max(15, lead) or clearance.is_closed(
                MAP, dict(e, t=due)
            ):
                frozen.add(base)
        # 已锁定的最后一波之前也不重排。同秒双路用相同 base，只补一次。
        boundary = max(frozen, default=0)
        for i, base in enumerate(bases):
            if base <= boundary:
                continue
            # 脚本首波仅一路，后续两路依次进场，再开始计下一段 AI 等待。
            # 开场和每段一帧的差值来自同图出生簇对照，进场项只计一次。
            # 未确认进场耗时的编队只加实测净停顿。完整 AI 读数会覆盖此前
            # 技能估计，不叠加本人或队友同一次施放，也不重复计开场时间。
            offset = self.pause
            if self.identity:
                offset += OPENING + ENTRY[self.identity[2]] * max(1, 2 * i) - i * STEP
            if round(offset):
                self.extra[base] = round(offset)
            else:
                self.extra.pop(base, None)

    def align(self, schedule):
        if not self.extra:
            return schedule
        # 手调基于用户看到的时间，原表已包含手调差值，不再追加新的时停。
        events = [
            dict(e, t=e["t"] + self.extra[e["base"]], estimated=True)
            if e.get("wave") and e["base"] in self.extra
            else e
            for e in schedule["events"]
        ]
        return dict(schedule, events=sorted(events, key=lambda e: e["t"]))
