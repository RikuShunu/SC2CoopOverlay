"""天界封锁的时停校时。只改本局尚未预警的主波，不回写原时间表。"""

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


def stop_sample(frame, owner):
    """天锁和列车共用本人时停证据。校时量分别由各自的地图决定。"""
    s = frame.eclipse
    if (
        frame.cid != "Vorazun"
        or frame.slot not in (0, 1)
        or owner != (frame.cid, frame.slot)
        or frame.lines is None
        or frame.prestige not in (1, 3)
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
    sample = stop_sample(frame, owner)
    if not sample:
        return
    # 只用 probe.enemy 校验过的当前帧完整标题，不能用下拉框或上一帧的值。
    matches = [c["id"] for c in comps if c["zh"] == frame.comp]
    if len(matches) == 1 and matches[0] in ENTRY:
        identity, t, stop = sample
        return (*identity, matches[0]), t, stop


class Tracker:
    def __init__(self):
        self.previous = self.identity = self.last_cast = None
        self.extra = {}

    def observe(self, frame, owner, data, now, lead, alerted, clearance):
        if MAP in data.shifts:
            return
        old = self.previous
        if old and frame.t <= old[1]:
            return
        self.previous = current = _reading(frame, owner, data.comps)
        if not current or not old:
            return
        identity, t, left = current
        if (
            identity != old[0]
            or self.identity not in (None, identity)
            or t - old[1] > 35
            or not left
        ):
            return
        cast = t + left - PERIOD
        # 新冷却必须发生于两次采样之间，且技能已可用。开场冷却
        # 及同一次施放的递减余时不能重复入账。
        if cast < max(PERIOD, old[1] + old[2]) - STEP:
            return
        if self.last_cast is not None and cast - self.last_cast < PERIOD - STEP:
            return
        self.identity, self.last_cast = identity, cast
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
            entry = ENTRY[identity[2]]
            offset = round(1.4375 + entry * max(1, 2 * i) - i * STEP)
            self.extra[base] = self.extra.get(base, offset) + 20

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
