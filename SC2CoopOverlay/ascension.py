"""升格之链。读取该局进攻计时器，保留地图表中的原始波次 ID。"""

import math
import re
from dataclasses import dataclass, field
from struct import pack, unpack_from

from probe import script_offset

MAP = "升格之链"
# 旧表出兵时刻 → 独立任务时钟阈值。混合体推进会暂停这个时钟。
THRESHOLDS = {
    210: 210,
    420: 420,
    780: 660,
    1080: 840,
    1320: 1080,
    1650: 1290,
    2010: 1530,
}
SCALE = 4096
LENGTH = pack("<I", 86400 * SCALE)


@dataclass(frozen=True)
class Sample:
    t: float
    elapsed: float
    wall: float
    paused: bool
    duration: int


def _duration(blob):
    clock = script_offset(blob, b"gv_attackWaveTime")
    if (
        not clock
        or script_offset(blob, b"gv_c_AttackWavePreTime") != clock + 12
        or script_offset(blob, b"gv_attackWavePlayers") != clock + 16
    ):
        return
    delays = script_offset(blob, b"gv_hybridPush_DelayAttacks")
    arg = script_offset(blob, b"auto_gf_DelayAttackandEscortWaves_lp_delayTime")
    if not delays or not arg or not clock + 20 <= delays < arg - 15:
        return
    match = None
    for seconds in ((120, 90, 60, 60), (180, 150, 120, 120)):
        key = pack("<4I", *(k * SCALE for k in seconds))
        for hit in re.finditer(re.escape(key), blob):
            start = hit.start() - delays
            if start < 4:
                continue
            size = unpack_from("<I", blob, start - 4)[0]
            if not arg + 4 <= size <= len(blob) - start:
                continue
            ref, zero, near, pre, group = unpack_from("<5I", blob, start + clock)
            if not ref or (zero, near, pre, group) != (
                0,
                ref + 1,
                180 * SCALE,
                ref + 2,
            ):
                continue
            value = unpack_from("<I", blob, start + arg)[0]
            if match is not None or value not in {x * SCALE for x in (0, *seconds)}:
                return
            match = value // SCALE
    return match


def sample(blob, t):
    """地图、脚本区、计时器结构和游戏时间必须同时吻合，歧义时沿用上次校时。"""
    if not math.isfinite(t) or b"gv_attackWaveTime" not in blob:
        return
    duration = _duration(blob)
    if duration is None:
        return
    result = None
    for hit in re.finditer(re.escape(LENGTH), blob):
        i = hit.start()
        if i < 12 or i + 12 > len(blob):
            continue
        kind, flags, elapsed, _, wall, tail = unpack_from("<6I", blob, i - 12)
        if kind != 0x140001 or flags not in (2, 258) or tail != 1:
            continue
        if not 0 <= elapsed <= wall <= 86400 * SCALE or not 0 <= t - wall / SCALE <= 8:
            continue
        if result is not None or (flags == 258 and not duration):
            return
        result = Sample(t, elapsed / SCALE, wall / SCALE, flags == 258, duration)
    return result


@dataclass
class Tracker:
    last: Sample | None = None
    fixed: dict = field(default_factory=dict)
    offset: int = 0

    def observe(self, s):
        prev = self.last
        if prev and (
            s.t <= prev.t
            or s.elapsed < prev.elapsed
            or s.wall < prev.wall
            or s.elapsed - prev.elapsed > s.wall - prev.wall + 0.125
        ):
            return
        # 已过的波不因后续暂停被挪回未来。若中途进入，过去时间仅供定位。
        for base, target in THRESHOLDS.items():
            if target <= s.elapsed and base not in self.fixed:
                delay = self.offset if prev else math.ceil(s.t - s.elapsed)
                self.fixed[base] = min(math.floor(s.t), target + delay)
        delay = s.t - s.elapsed
        if s.paused:
            # 暂停时，以本次实际延时参数和上次运行时的累计停表量还原恢复时刻。
            # 中途接入尚无基线时按同档完整暂停估算，恢复帧自动纠正。
            paused = s.wall - s.elapsed
            before = paused - paused % s.duration
            if prev:
                old = (
                    self.offset - math.ceil(prev.t - prev.wall)
                    if prev.paused
                    else prev.wall - prev.elapsed
                )
                if prev.paused and prev.elapsed == s.elapsed:
                    before = self.offset - math.ceil(prev.t - prev.wall) - s.duration
                elif 0 <= paused - old < s.duration:
                    before = old
            delay = s.t - s.wall + max(paused, before + s.duration)
        self.offset = math.ceil(delay)
        self.last = s

    def align(self, schedule):
        if not self.last:
            return schedule
        events = []
        for e in schedule.get("events", ()):
            base = e["base"]
            if e.get("wave") and base in THRESHOLDS:
                due = self.fixed.get(base, THRESHOLDS[base] + self.offset)
                e = dict(e, t=due + e["t"] - base)
            events.append(e)
        return dict(schedule, events=sorted(events, key=lambda e: e["t"]))

    def status(self, now):
        if not self.last or now - self.last.t > 45:
            return " · 波次估算"
        return (
            " · 波次暂停"
            if self.last.paused and now < self.last.elapsed + self.offset
            else " · 波次已同步"
        )
