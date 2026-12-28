"""同步帧的 AI 计时。只有明确按 AI 时间调度的任务才用此读数。"""

from dataclasses import dataclass, field
from math import ceil, floor
from struct import Struct, pack
from typing import ClassVar

from route_script import clock_status


@dataclass(frozen=True)
class Sample:
    t: float
    elapsed: float


@dataclass
class Timeline:
    """只对已确认使用 AI 秒的事件校时。各图分别提供原表标识到触发秒的映射。"""

    triggers: ClassVar[dict[int, int]] = {}
    last: Sample | None = None
    offset: int = 0
    fixed: dict = field(default_factory=dict)

    def observe(self, sample):
        if not isinstance(sample, Sample):
            return
        t, elapsed = sample.t, sample.elapsed
        if (
            type(t) not in (int, float)
            or type(elapsed) not in (int, float)
            or not 0 < elapsed < t < 86400
            or t % (1 / 16)
            or elapsed % (1 / 16)
        ):
            return
        prev = self.last
        if prev and (t <= prev.t or not 0 <= elapsed - prev.elapsed <= t - prev.t):
            return
        self.last = sample
        self.offset = ceil(t - elapsed)
        # 后续的停表不能把先前已触发的事件推回将来。
        for base, trigger in self.triggers.items():
            if trigger <= elapsed and base not in self.fixed:
                self.fixed[base] = min(floor(t), trigger + self.offset)

    def pending(self, base):
        return bool(
            self.last
            and base in self.triggers
            and self.last.elapsed < self.triggers[base]
        )

    def when(self, event):
        """表项 base 不变。保留调用方已经施加在 t 上的手调量。"""
        base = event.get("base", event["t"])
        if base not in self.triggers:
            return event["t"]
        return (
            self.fixed.get(base, self.triggers[base] + self.offset) + event["t"] - base
        )


_ROW = Struct("<6I")
_TAG = pack("<II", 0x01140001, 0x01000002)
# 以第一只计时器为起点，校验六只公共周期计时器的相对位置和周期。
# 周期以 1/4096 秒存储，实际每 1/16 秒走一次，2.8 秒向上取整为 45 帧。
_GROUP = (
    (0, 4096),
    (15705, 102400),
    (17557, 122880),
    (19099, 1792),
    (19228, 11469),
    (19309, 2304),
)
_UNIQUE = frozenset(period for _, period in _GROUP[1:])
_PHASES = ((2, 4, 7, 1, 9, 1), (0, 0, 0, 0, 0, 0))


def sample(blob, t):
    """同时核对独立游戏钟、六只计时器的轮内相位和本帧其余同类记录。"""
    if not isinstance(blob, (bytes, bytearray)) or clock_status(blob, t) is not True:
        return
    ai = None
    phases = []
    pos = 0
    while (pos := blob.find(_TAG, pos)) >= 0:
        if pos + _ROW.size > len(blob):
            return
        _, _, part, period, tick, tail = _ROW.unpack_from(blob, pos)
        if (
            tail != 1
            or part >= period
            or part % 256
            or tick % 256
            or not 0 < tick < t * 4096
            or ai not in (None, tick)
        ):
            return
        if ai is None:
            start = pos
            ai = tick
        index = len(phases)
        if index < len(_GROUP):
            if (pos - start, period) != _GROUP[index]:
                return
            phases.append(((part - tick) // 256) % ((period + 255) // 256))
        # 其它任务可增减。重复的公共组或其中特征周期不取。
        elif period in _UNIQUE:
            return
        pos += len(_TAG)
    if tuple(phases) in _PHASES:
        return Sample(t, ai / 4096)
