"""湮灭快车。列车是任务目标，不能塞进红点预测、血盾、清场或战损判定。"""
from dataclasses import dataclass
from math import ceil

from lock_stop import PERIOD, STEP, stop_sample

MAP = "湮灭快车"
LEAD = 15
RAILS = {
    "upper": ("上轨", "上路列车", "上轨拦截"),
    "middle": ("中轨", "中路列车", "中轨拦截"),
    "pair": ("上中", "上中双列车", "上轨、中轨各一列"),
    "bonus": ("下轨", "奖励列车", "最下轨 · 快车"),
    "extra": ("待定", "可能加开列车", "留意上轨和中轨"),
}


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
        if not e.get("wave") and route in RAILS and -4 < e["t"] - now <= LEAD:
            return Departure(route, e.get("base", e["t"]), max(0, ceil(e["t"] - now)))


class Timetable:
    def __init__(self):
        self.previous = None
        self.last_cast = None
        self.delays = {}
        self.reported = set()

    def observe(self, frame, owner, tables, now):
        """相邻本人的有效时停读数确认一次施放。保留已播车次与手动校时。"""
        old = self.previous
        if old and frame.t <= old[1]:
            return
        self.previous = current = stop_sample(frame, owner)
        if not old or not current or MAP in tables.shifts:
            return
        identity, t, left = current
        if old[0] != identity or t - old[1] > 35 or left <= 0:
            return
        cast = t + left - PERIOD
        if cast < max(PERIOD, old[1] + old[2]) - STEP:
            return
        if self.last_cast is not None and cast < self.last_cast + PERIOD - STEP:
            return
        self.last_cast = cast
        for e in tables.schedules[MAP]["events"]:
            base = e["base"]
            if e.get("train") in RAILS and base not in self.reported:
                due = base + self.delays.get(base, 0)
                if due > max(now, t) + LEAD:
                    self.delays[base] = self.delays.get(base, 0) + 20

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
