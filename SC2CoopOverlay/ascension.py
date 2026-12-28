"""升格之链。读取该局进攻计时器，保留地图表中的原始波次 ID。"""

import math
import re
from dataclasses import dataclass, field
from struct import pack, unpack_from

from probe import script_offset
from route_script import game_time_matches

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
    first_left: bool | None = None
    clock_checked: bool = False


def _state(blob):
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
    first_left = None
    route = script_offset(blob, b"gv_attackWave_Player01First")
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
            # 编队首攻方向紧随已核实的玩家组。方向缺失时仍能使用独立的进攻钟。
            if route == clock + 20 and route < delays and blob[start + route] in (0, 1):
                first_left = bool(blob[start + route])
    if match is not None:
        return match, first_left


def sample(blob, t):
    """地图、脚本区、计时器结构和游戏时间必须同时吻合，歧义时沿用上次校时。"""
    if type(t) not in (int, float) or not 0 <= t <= 86408 or b"gv_attackWaveTime" not in blob:
        return
    state = _state(blob)
    if state is None:
        return
    duration, first_left = state
    result = None
    for hit in re.finditer(re.escape(LENGTH), blob):
        i = hit.start()
        if i < 12 or i + 12 > len(blob):
            continue
        kind, flags, elapsed, _, wall, tail = unpack_from("<6I", blob, i - 12)
        if kind != 0x140001 or flags not in (2, 258) or tail != 1:
            continue
        if not 0 <= elapsed <= wall <= t * SCALE or wall > 86400 * SCALE:
            continue
        stalled = t - wall / SCALE > 8
        # AI 钟也会停走，只有第二个不受 AI 停表影响的时钟确认当前秒才放宽相差范围。
        if stalled and not game_time_matches(blob, t):
            continue
        if result is not None or (flags == 258 and not duration):
            return
        result = Sample(t, elapsed / SCALE, wall / SCALE, flags == 258, duration, first_left, stalled)
    return result


@dataclass
class Tracker:
    last: Sample | None = None
    fixed: dict = field(default_factory=dict)
    offset: int = 0
    first_left: bool | None = None
    uncertain: int | None = None

    def observe(self, s):
        if (not isinstance(s, Sample)
                or any(type(v) not in (int, float) for v in (s.t, s.wall, s.elapsed))
                or not 0 <= s.elapsed <= s.wall <= s.t <= 86400
                or (s.t - s.wall > 8 and s.clock_checked is not True)
                or type(s.paused) is not bool or s.duration not in (0, 60, 90, 120, 150, 180)
                or (s.paused and not s.duration)):
            return
        prev = self.last
        if prev and (
            s.t <= prev.t
            or s.elapsed < prev.elapsed
            or s.wall < prev.wall
            or s.wall - prev.wall > s.t - prev.t + 0.125
            or s.elapsed - prev.elapsed > s.wall - prev.wall + 0.125
        ):
            return
        # 已过的波不因后续暂停被挪回未来。若中途进入，过去时间仅供定位。
        for base, target in THRESHOLDS.items():
            if target <= s.elapsed and base not in self.fixed:
                # 上帧只有部分停表量时，没有宣称出兵。用实测跨过阈值的这帧
                # 定位该波，其余已报时刻不改，亦不推到本帧之后。
                delay = self.offset if prev and base != self.uncertain else math.ceil(s.t - s.elapsed)
                self.fixed[base] = min(math.floor(s.t), target + delay)
        self.uncertain = None
        if prev and not s.paused and s.t - prev.t <= 45:
            # AI 钟在相邻样本间少走了不足一次时停，下一帧前它可能仍未恢复。
            # 只降级即将到达的那一波，不把混合体任务钟暂停算成额外时停。
            lost = (s.t - prev.t) - (s.wall - prev.wall)
            if 0.125 < lost < 20:
                self.uncertain = next((k for k, v in THRESHOLDS.items()
                                       if 0 < v - s.elapsed <= 35), None)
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
        self.first_left = (s.first_left if prev and type(s.first_left) is bool
                           and s.first_left is prev.first_left else None)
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
                if base == self.uncertain:
                    e.update(estimated=True, estimate_only=True,
                             estimate_hint="进攻计时曾停顿，出兵时间以小地图为准")
                if self.first_left is not None:
                    # 前四波交替，之后两路。各路目标区建筑已清空时会改从右下进场。
                    if base >= 1320:
                        route = "左或右下＋右或右下"
                    else:
                        left = self.first_left == (base in (210, 780))
                        route = "左或右下" if left else "右或右下"
                    e["label"] = ("卫队＋" if "卫队" in e.get("label", "") else "") + route
            events.append(e)
        return dict(schedule, events=sorted(events, key=lambda e: e["t"]))

    def status(self, now):
        if not self.last or now - self.last.t > 45 or self.uncertain is not None:
            return " · 波次估算"
        return (
            " · 波次暂停"
            if self.last.paused and now < self.last.elapsed + self.offset
            else " · 波次已同步"
        )
