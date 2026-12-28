"""湮灭快车。列车是任务目标，不能塞进红点预测、血盾、清场或战损判定。"""
from dataclasses import dataclass
from math import ceil, isfinite
from struct import Struct, pack, unpack_from

from lock_stop import PERIOD, STEP, stop_sample
from route_script import game_time_matches, locate

MAP = "湮灭快车"
LEAD = 15
_RECENT = 4
RAILS = {
    "upper": ("上轨", "上路列车", "上轨拦截"),
    "middle": ("中轨", "中路列车", "中轨拦截"),
    "pair": ("上中", "上中双列车", "上轨、中轨各一列"),
    "bonus": ("下轨", "奖励列车", "最下轨 · 快车"),
    "extra": ("待定", "可能加开列车", "留意上轨和中轨"),
}
_MAIN = (300, 480, 660, 840, 1020, 1200, 1380, 1500)
_TIMER = Struct("<6I")
_SCALE = 4096
_FINAL = pack("<I", _MAIN[-1] * _SCALE)


@dataclass(frozen=True)
class Sample:
    t: float
    elapsed: float


def sample(blob, t):
    """同一局的八个列车 AI 计时器共用进度。红点用任务时间，不随它们顺延。"""
    if type(t) not in (int, float) or not 0 < t < 86400 or t % STEP:
        return
    section = locate(blob, b"gt_TrainEvent01TrainTopLane5min_Func",
                     b"gt_TrainEvent08TrainDoubleSingle25min_Func")
    if not section:
        return
    offset = section.offset(b"gv_launchTrainTimers")
    if not offset or offset + 44 > section.size:
        return
    refs = unpack_from("<11I", blob, section.start + offset)
    if not refs[0] or any(n != refs[0] + i for i, n in enumerate(refs)):
        return
    # 单独核实未受时停影响的游戏秒，避免把旧帧拿来计算累计延时。
    tick = int(t * _SCALE)
    if not game_time_matches(blob, t):
        return
    result = None
    at = 0
    while (hit := blob.find(_FINAL, at)) >= 0:
        at = hit + 1
        start = hit - 12 - 7 * _TIMER.size
        if start < 0 or hit + 12 > len(blob):
            continue
        kind, flags, elapsed, _, _, _ = _TIMER.unpack_from(blob, hit - 12)
        if (kind, flags) != (0x140002, 2) or not 0 < elapsed < min(tick, _MAIN[-1] * _SCALE):
            continue
        if elapsed % 256:
            continue
        for i, seconds in enumerate(_MAIN):
            kind, flags, e, duration, wall, tail = _TIMER.unpack_from(blob, start + i * _TIMER.size)
            active = elapsed < duration
            if (kind >> 16 != 20 or (active and kind != 0x140002) or tail != 1
                    or flags != (2 if active else 65538) or duration != seconds * _SCALE
                    or e != wall or e != min(duration, elapsed)):
                break
        else:
            if result is not None:
                return
            result = Sample(t, elapsed / _SCALE)
    return result


@dataclass(frozen=True)
class Departure:
    route: str
    base: int
    seconds: int

    @property
    def clip(self):
        return "train_" + self.route

    @property
    def title(self):
        return RAILS[self.route][1]

    @property
    def bubble(self):
        _, title, location = RAILS[self.route]
        remaining = f"{self.seconds}秒" if self.seconds > 0 else "现在"
        return "gold", f"{title} · {remaining}", "预计 · " + location


def upcoming(events, now):
    for e in events:
        route = e.get("train")
        if not e.get("wave") and route in RAILS and -_RECENT < e["t"] - now <= LEAD:
            return Departure(route, e.get("base", e["t"]), max(0, ceil(e["t"] - now)))


class Timetable:
    def __init__(self):
        self.previous = None
        self.last_cast = None
        self.last = None
        self.latest = None
        self.delays = {}
        self.reported = set()

    def observe(self, frame, owner, tables, now):
        """优先用本局列车钟，缺失时沿用相邻本人时停读数。保留已播车次和手动校时。"""
        if (type(frame.t) not in (int, float) or not isfinite(frame.t) or frame.t < 0
                or type(now) not in (int, float) or not isfinite(now)
                or self.latest is not None and frame.t <= self.latest):
            return
        self.latest = frame.t
        old = self.previous
        self.previous = current = stop_sample(frame, owner)
        if MAP in tables.shifts:
            return
        cast = None
        if old and current:
            identity, t, left = current
            at = t + left - PERIOD
            if (old[0] == identity and t - old[1] <= 35 and left > 0
                    and at >= max(PERIOD, old[1] + old[2]) - STEP
                    and (self.last_cast is None or at >= self.last_cast + PERIOD - STEP)):
                self.last_cast = cast = at
        s = getattr(frame, "train_signal", None)
        delay = None
        if (isinstance(s, Sample) and s.t == frame.t
                and type(s.elapsed) in (int, float) and 0 < s.elapsed < min(s.t, _MAIN[-1])
                and not s.elapsed % STEP
                and (not self.last or 0 <= s.elapsed - self.last.elapsed <= s.t - self.last.t)):
            self.last = s
            # 直接读数已包含以往的时停。只补本次已确认施放中尚未走完的部分。
            remaining = max(0, cast + 20 - s.t) if cast is not None else 0
            delay = ceil(s.t - s.elapsed + remaining)
        if delay is None and cast is None:
            return
        current_time = max(now, frame.t)
        limit = current_time + LEAD
        for e in tables.schedules[MAP]["events"]:
            base = e["base"]
            if e.get("train") in RAILS and base not in self.reported:
                old_delay = self.delays.get(base, 0)
                due = base + old_delay
                if delay is not None:
                    # 晚加入时旧表的提示窗口可能已经关闭。任务钟证实车还没开，
                    # 而且没有报过这一班，允许补进当前 15 秒窗口。
                    corrected = base + delay
                    late = due + _RECENT <= current_time < corrected
                    if base > s.elapsed and (corrected > limit or late):
                        self.delays[base] = delay
                elif due > limit:
                    self.delays[base] = old_delay + 20

    def align(self, schedule):
        if not self.delays:
            return schedule
        rows = [
            dict(e, t=e["t"] + self.delays[e["base"]], estimated=True)
            if e.get("train") and e["base"] in self.delays else e
            for e in schedule["events"]
        ]
        return dict(schedule, events=sorted(rows, key=lambda e: e["t"]))

    def report(self, departure, play):
        """每一班只播一遍。设备正忙可以等，已过发车时间不重播预告。"""
        if not departure or departure.base in self.reported:
            return
        if departure.seconds > 0 and play(departure.clip) is False:
            return
        self.reported.add(departure.base)
