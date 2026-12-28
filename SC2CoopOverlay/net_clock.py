"""净网行动。按护送阶段估计两次攻基地的时间窗，不把进度当成红点。"""

from dataclasses import dataclass
from math import ceil, floor

import route_script

MAP = "净网行动"
_FRESH = 45
_INDEX = b"gv_purifierLockIndex"
_SENT = b"auto_gf_SendPurifierGuardian_lp_lockNumber"
_FLAGS = b"gv_purifierArrivedAtLock"
# 前一终端完成后先等 5+50+20 秒再移动。经过触发区还要等 5 秒。
_WAIT = 75
# 从前一终端完成到攻基地的中位数和外扩区间。二波 91 局，三波 87 局。
# 前者实测 89.69～102.38 秒，后者 130.13～189.31 秒，均不是固定延迟。
_LEGS = {606: (2, 90, 88, 104), 1038: (3, 135, 129, 191)}


@dataclass(frozen=True)
class Sample:
    t: float
    index: int
    sent: int
    arrived: int


def _valid(s):
    if (not isinstance(s, Sample) or type(s.t) not in (int, float)
            or not 0 < s.t < 86400 or s.t % (1 / 16)
            or any(type(x) is not int for x in (s.index, s.sent, s.arrived))):
        return False
    if not 1 <= s.index <= 5 or not s.index - 1 <= s.arrived <= s.sent <= min(s.index, 4):
        return False
    # 不计走路和暂停，只核最小耗时。终端完成时序号已加一。
    return s.t >= 180 + 165 * (s.index - 1) + _WAIT * s.sent


def sample(blob, t):
    if not blob or blob.find(_INDEX) < 0:
        return
    area = route_script.locate(blob, b"gt_AttackWave03MainBaseAttack_Func",
                               b"gt_EscortHoldoutLock2_Func")
    if not area or not route_script.game_time_matches(blob, t):
        return
    index, sent, flags = (area.offset(k) for k in (_INDEX, _SENT, _FLAGS))
    if (not index or not sent or not flags or not index + 4 < flags < sent - 8
            or area.offset(b"gv_purifierGuardianPing") != index - 4
            or area.offset(b"gv_purifierLockPtArray") != index + 4
            or area.offset(b"gv_barrageHitTimer") != flags + 5
            or area.offset(b"auto_gf_SendPurifierGuardian_lp_destination") != sent - 4):
        return
    # bool[5] 从 1 开始依次点亮，不能跨项、不能把下一字段读进来。
    raw = blob[area.start + flags:area.start + flags + 5]
    arrived = raw.count(1)
    if raw != b"\0" + b"\1" * arrived + b"\0" * (4 - arrived):
        return
    reading = Sample(t, area.u32(_INDEX), area.u32(_SENT), arrived)
    if _valid(reading):
        return reading


class Tracker:
    def __init__(self):
        self._clear()

    def _clear(self):
        self.last = None
        self.confirmed = False
        self.start = None

    def observe(self, reading):
        """只在两份连续、相容的关键帧之间夹取完成时间，不把单帧当作切换瞬间。"""
        if not _valid(reading):
            self._clear()
            return
        old = self.last
        if old and reading.t <= old.t:
            if reading.t == old.t and reading != old:
                self._clear()
            return
        self.last = reading
        if not old or reading.t - old.t > _FRESH:
            self.confirmed = False
            self.start = None
            return
        # 45 秒内无法跳过一个 75 秒的准备期或一个 165 秒的净化期。
        if (not old.index <= reading.index <= old.arrived + 1
                or not old.sent <= reading.sent <= old.index
                or reading.arrived < old.arrived):
            self._clear()
            return
        self.confirmed = True
        if old.index != reading.index:
            self.start = (old.t, reading.t)
        elif old.sent != reading.sent:
            # 移动指令给出第二个独立区间。允许一秒的等待取整误差。
            lo, hi = old.t - _WAIT - 1, reading.t - _WAIT + 1
            if self.start:
                lo, hi = max(lo, self.start[0]), min(hi, self.start[1])
            if lo > hi:
                self._clear()
                return
            self.start = (lo, hi)
        elif (self.start and reading.sent < reading.index <= 4
              and reading.t > self.start[1] + _WAIT + 1):
            # 即使取最晚的切换时刻也早该移动了，不能继续倒计时。
            self._clear()

    def align(self, schedule, now):
        s = self.last
        if (not self.confirmed or not s or type(now) not in (int, float)
                or not 0 <= now - s.t <= _FRESH):
            return schedule
        rows = []
        waiting = None
        for e in schedule.get("events", ()):
            base = e.get("base", e["t"])
            if not e.get("wave") or base not in _LEGS:
                rows.append(e)
                continue
            leg, median, low, high = _LEGS[base]
            # 抵达终端意味着已经过了这段路上的触发区。不能再倒数一遍。
            if leg <= s.arrived:
                continue
            if leg > s.index:
                # 尚未完成前一终端。固定表已经不可能赶上时，等下一阶段。
                if waiting or e["t"] <= s.t + _WAIT + 5:
                    waiting = waiting or leg
                    continue
            elif self.start:
                left, right = self.start
                due = round((left + right) / 2 + median)
                shift = due - base
                # UI 用 t-base 还原绝对窗。先抵消本次估计的偏移，只保留手调。
                window = (floor(left + low) - shift, ceil(right + high) - shift)
                e = dict(e, base=base, t=e["t"] + shift, window=window,
                         estimated=True, estimate_only=True,
                         estimate_hint="按护送进度估计，留意小地图")
            elif s.sent < leg and e["t"] <= s.t + 5:
                waiting = leg
                continue
            rows.append(e)
        result = dict(schedule, events=sorted(rows, key=lambda row: row["t"]))
        if waiting:
            result["advisory"] = ("攻基地 · 等待护送", f"第 {waiting} 段途中触发")
        return result
