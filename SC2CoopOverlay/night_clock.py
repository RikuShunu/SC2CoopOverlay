"""亡者之夜的昼夜周期。同步只提供时长和当前阶段，不把计时器引用当成剩余秒数。"""

from dataclasses import dataclass
from math import ceil, floor, isfinite
from struct import Struct, pack

import route_script

MAP = "亡者之夜"
FIRST_DAY = 210
NIGHT = 240
DAY_LENGTHS = (210, 240)
_TIMER = Struct("<6I")


@dataclass(frozen=True)
class Sample:
    day_seconds: int
    day_number: int
    night_number: int
    is_day: bool
    elapsed: float | None = None

    def valid(self):
        return (
            self.day_seconds in DAY_LENGTHS
            and type(self.is_day) is bool
            and type(self.day_number) is int
            and type(self.night_number) is int
            and 1 <= self.day_number <= 64
            and self.night_number == self.day_number - int(self.is_day)
            and (
                self.elapsed is None
                or (
                    type(self.elapsed) in (int, float)
                    and 0 <= self.elapsed < self.duration
                )
            )
        )

    @property
    def duration(self):
        if not self.is_day:
            return NIGHT
        return FIRST_DAY if self.day_number == 1 else self.day_seconds

    @property
    def end(self):
        return _dawn(self.day_number, self.day_seconds) - (NIGHT if self.is_day else 0)


def _elapsed(section, phase):
    # 主钟之外，脚本总会同时启动提前 40 秒的昼夜过渡钟。
    # 首日过渡按游戏钟计，其余过渡和主钟一样按 AI 钟计。
    base = (phase.end - phase.duration) * 4096
    first = phase.is_day and phase.day_number == 1
    timers = []
    for duration in (phase.duration, phase.duration - 40):
        rows = []
        offset = section.start + section.size
        size = duration * 4096
        needle = pack("<I", size)
        while (pos := section.blob.find(needle, offset)) >= 0:
            offset = pos + 4
            if pos < section.start + section.size + 12 or pos + 12 > len(section.blob):
                continue
            head, flags, elapsed, _, wall, tail = _TIMER.unpack_from(
                section.blob, pos - 12
            )
            if (
                head >> 16 != 20
                or tail != 1
                or not 0 < elapsed <= size
                or flags not in (0, 2, 65536, 65538)
            ):
                continue
            if (flags >= 65536) != (elapsed == size):
                continue
            original = first and bool(timers)
            if flags % 65536 != (0 if original else 2):
                continue
            if wall - elapsed == (6144 if original else base):
                rows.append(elapsed)
        if len(rows) != 1:
            return
        timers.append(rows[0])
    elapsed, transition = timers
    expected = min((phase.duration - 40) * 4096, elapsed - (256 if first else 0))
    if transition == expected and elapsed < phase.duration * 4096:
        return elapsed / 4096


def night_sample(blob):
    section = route_script.locate(
        blob,
        b"gt_AIAttackWavesNightTriggersClassic_Func",
        b"gt_AINormalInfestedAttacksNight2NEBarricade_Func",
    )
    if not section:
        return
    first = section.u32(b"gv_day_Duration_First")
    day = section.u32(b"gv_day_Duration")
    night = section.u32(b"gv_night_Duration")
    phase = section.u32(b"gv_dayORNight")
    if (
        first != FIRST_DAY * 4096
        or day not in (210 * 4096, 240 * 4096)
        or night != NIGHT * 4096
        or phase not in (0, 1)
    ):
        return
    sample = Sample(
        day // 4096,
        section.u32(b"gv_dayNumber"),
        section.u32(b"gv_nightNumber"),
        phase == 0,
    )
    if sample.valid():
        return Sample(
            sample.day_seconds,
            sample.day_number,
            sample.night_number,
            sample.is_day,
            _elapsed(section, sample),
        )


def _dawn(n, day):
    return FIRST_DAY + NIGHT + (n - 1) * (day + NIGHT)


class Tracker:
    def __init__(self):
        self.day_seconds = FIRST_DAY
        self.delay = 0
        self.stamp = -1
        self.last = None

    def observe(self, t, sample):
        if (
            not isinstance(sample, Sample)
            or not sample.valid()
            or type(t) not in (int, float)
            or not isfinite(t)
            or t < 0
            or t <= self.stamp
        ):
            return False
        if self.last and (
            sample.day_seconds != self.day_seconds
            or sample.day_number < self.last.day_number
            or sample.night_number < self.last.night_number
        ):
            return False
        end = sample.end
        start = end - sample.duration
        if t < start or t >= end + self.delay + NIGHT:
            return False
        # AI 钟暂停或开局稍迟时，关键帧可证明当秒还没有切换。
        # 只延至与该帧相容的最早整秒，不把 30 秒的采样间隔整个加上去。
        if sample.elapsed is not None:
            delay = t - start - sample.elapsed
            if (
                delay < 0
                or (self.last and delay - self.delay > t - self.stamp + 0.125)
                or (
                    self.last
                    and self.last.elapsed is not None
                    and delay < self.delay - 0.125
                )
            ):
                return False
        else:
            if t < start + self.delay:
                return False
            delay = max(self.delay, floor(t - end) + 1)
        changed = (delay, sample.day_seconds) != (self.delay, self.day_seconds)
        self.stamp, self.last = t, sample
        self.day_seconds, self.delay = sample.day_seconds, delay
        return changed


def _clock(day_seconds):
    if isinstance(day_seconds, Tracker):
        return day_seconds.day_seconds, day_seconds.delay
    return (day_seconds if day_seconds in DAY_LENGTHS else FIRST_DAY), 0


def night_phase(now, day_seconds=FIRST_DAY):
    day, delay = _clock(day_seconds)
    elapsed = max(0, now - delay)
    if elapsed < FIRST_DAY:
        return 1, True, FIRST_DAY + delay
    index, within = divmod(elapsed - FIRST_DAY, day + NIGHT)
    n = int(index) + 1
    dawn = _dawn(n, day) + delay
    return (n, False, dawn) if within < NIGHT else (n + 1, True, dawn + day)


def night_events(now, day_seconds=FIRST_DAY):
    day, delay = _clock(day_seconds)
    delay = ceil(delay)
    n = night_phase(now, day_seconds)[0]
    events = []
    for i in range(n, n + 3):
        dawn = _dawn(i, day) + delay
        events.append(
            {
                "t": dawn - NIGHT,
                "label": f"第 {i} 夜  ·  回防",
                "meta": "",
                "kind": "phase",
                "wave": False,
            }
        )
        if i >= 2:
            lead = 60 if i < 6 else 45
            # 只在第二夜起存在常规空投。脚本在倒计时达标后才组织运输和出发。
            events.append(
                {
                    "t": dawn - lead,
                    "base": _dawn(i, FIRST_DAY) - lead,
                    "label": "空投红点（估计）",
                    "meta": "",
                    "kind": "wave",
                    "wave": True,
                    "estimated": True,
                    "estimate_only": True,
                    "ping_slack": 4,
                    "estimate_hint": "按夜间倒计时预告，集结后空投",
                }
            )
        events.append(
            {
                "t": dawn,
                "label": f"第 {i + 1} 天  ·  出击",
                "meta": "",
                "kind": "phase",
                "wave": False,
            }
        )
    return events
