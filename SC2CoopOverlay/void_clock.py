"""虚空撕裂。用本局分支和整组任务计时器互证，不读取上一局的选线。"""

import math
from dataclasses import dataclass, field
from struct import Struct, pack, unpack_from

import ai_clock
from probe import script_offset
from route_script import game_time_matches
from route_sync import Selection

MAP = "虚空撕裂"
RIGHT, LEFT = MAP + "-右", MAP + "-左"
BRANCHES = (RIGHT, LEFT)  # 任务脚本的枚举顺序是 A 右、B 左。
STARTS = {
    RIGHT: (180, 360, 540, 720, 900, 1080, 1260, 1440),
    LEFT: (240, 480, 600, 840, 960, 1200, 1320, 1560),
}
_SCALE = 4096
_ROW = Struct("<6I")
_HEAD = pack("<II", 0x140003, 2)
_AUTO = object()
_PERIOD = 180
_ANCHORS = (b"VoidThrasherAIThink\0", b"gt_StartAI_Func\0", b"gt_AIGiveResources_Func\0")


@dataclass(frozen=True)
class Sample:
    t: float
    branch: str
    elapsed: float
    wall: float
    repeat: float | None = None


def _layout(blob):
    # 其他地图也有 attackWavePattern。先核对地图自己的字符串表和变量相对位置。
    hit = blob.find(_ANCHORS[0])
    if hit < 0 or hit + len(_ANCHORS[0]) + 8 > len(blob):
        return
    start = hit - unpack_from("<I", blob, hit + len(_ANCHORS[0]))[0]
    if start < 4 or start >= hit:
        return
    size = unpack_from("<I", blob, start - 4)[0]
    end = start + size
    if end > len(blob):
        return
    for key in _ANCHORS:
        at = hit + len(key)
        if at + 8 > end or not blob.startswith(key, hit):
            return
        if start + unpack_from("<I", blob, at)[0] != hit:
            return
        hit = at + 8
    root = script_offset(blob, b"gv_attackWavePattern")
    if not root or root + 220 > size or any(
        script_offset(blob, key) != root + delta
        for delta, key in (
            (-44, b"gv_thrasherEarlySpawn"),
            (4, b"gv_attackWaveTimers"),
            (40, b"gv_thrasherUnit"),
            (216, b"gv_objectiveHammersFortressMustSurvive"),
        )
    ):
        return
    choice, *handles = unpack_from("<10I", blob, start + root)
    if (choice >= len(BRANCHES) or not handles[0]
            or any(handle != handles[0] + i for i, handle in enumerate(handles))):
        return
    return BRANCHES[choice], end


def _late(blob, offset, branch, clock):
    """最后一只和后续循环必须同时核对独立 AI 钟与完整八只记录。"""
    starts = STARTS[branch]
    tick = int(clock.elapsed * _SCALE)
    # 前六只从不复用。最后一波发出前，第七只也保持结束状态。
    looping = clock.elapsed >= starts[-1]
    prefix = b"".join(
        _ROW.pack(0x140003, 65538, s * _SCALE, s * _SCALE, s * _SCALE, 1)
        for s in starts[:6 if looping else 7]
    )
    pos = blob.find(prefix, offset)
    if (pos < 0 or pos + 8 * _ROW.size > len(blob)
            or blob.find(prefix, pos + 1) >= 0):
        return
    last = pos + 7 * _ROW.size
    if not looping:
        row = _ROW.pack(0x140003, 2, tick, starts[-1] * _SCALE, tick, 1)
        if blob.startswith(row, last) and blob.count(row, offset) == 1:
            return Sample(clock.t, branch, clock.elapsed, clock.t)
        return
    # 第八波集结、发送完才会同时重启第七和第八只。不能简单叠加 180 秒。
    age = _ROW.unpack_from(blob, last)[2]
    duration = _PERIOD * _SCALE
    if (age >= duration or age % 256 or tick - age < starts[-1] * _SCALE):
        return
    row = _ROW.pack(0x140003, 2, age, duration, tick, 1)
    if blob.startswith(row * 2, last - _ROW.size) and blob.count(row, offset) == 2:
        target = (tick - age + duration) / _SCALE
        return Sample(clock.t, branch, clock.elapsed, clock.t, target)


def sample(blob, t, clock=_AUTO):
    """普通阶段核对运行中的计时器后缀。末段仅用完整记录及独立时钟。"""
    layout = _layout(blob)
    if not layout or not game_time_matches(blob, t):
        return
    branch, offset = layout
    starts = STARTS[branch]
    if clock is _AUTO:
        clock = ai_clock.sample(blob, t)
    if clock is not None:
        if (not isinstance(clock, ai_clock.Sample) or clock.t != t
                or type(clock.elapsed) not in (int, float)
                or not 0 < clock.elapsed < t or clock.elapsed % (1 / 16)
                or t - clock.elapsed > 600):
            return
        if clock.elapsed >= starts[-2]:
            return _late(blob, offset, branch, clock)
    match = None
    while (i := blob.find(_HEAD, offset)) >= 0:
        offset = i + len(_HEAD)
        if i + _ROW.size > len(blob):
            break
        _, _, elapsed, duration, wall, tail = _ROW.unpack_from(blob, i)
        if (tail != 1 or not 0 < elapsed <= wall <= t * _SCALE
                or elapsed % 256 or wall % 256 or t - elapsed / _SCALE > 600
                or clock is not None and elapsed != clock.elapsed * _SCALE):
            continue
        # 已触发的计时器可能被任务重用，只检查剩余的连续后缀。
        remaining = [s * _SCALE for s in starts if s * _SCALE > elapsed]
        if len(remaining) < 2 or duration != remaining[0]:
            continue
        if i + len(remaining) * _ROW.size > len(blob) or any(
            _ROW.unpack_from(blob, i + j * _ROW.size) != (0x140003, 2, elapsed, limit, wall, 1)
            for j, limit in enumerate(remaining)
        ):
            continue
        if match is not None:
            return
        match = Sample(t, branch, elapsed / _SCALE, t)
    return match


@dataclass
class Tracker:
    last: Sample | None = None
    selection: Selection = field(default_factory=Selection)
    challenge: Sample | None = None
    fixed: dict = field(default_factory=dict)
    offset: int = 0
    repeats: dict = field(default_factory=dict)

    @property
    def branch(self):
        return self.last.branch if self.last else None

    @property
    def checking(self):
        return self.selection.candidate is not None

    def observe(self, s):
        if not isinstance(s, Sample) or s.t <= self.selection.t or s.branch not in BRANCHES:
            return
        # 另一条路线必须用它自己的两帧校验。旧路线一度多算的停表不能否决新证据。
        prev = self.last if s.branch == self.branch else self.challenge
        if prev and s.branch != self.branch and s.t - prev.t > 65:
            prev = None
        if (not 0 < s.elapsed <= s.wall <= s.t
                or s.t - s.wall > 8 or (prev and (
                    s.t <= prev.t or s.wall < prev.wall
                    or s.elapsed < prev.elapsed
                    or s.elapsed - prev.elapsed > s.wall - prev.wall + 0.125
                    or abs((s.wall - prev.wall) - (s.t - prev.t)) > 0.25
                ))):
            return
        starts = STARTS[s.branch]
        if s.repeat is not None:
            if (not 0 < s.repeat - s.elapsed <= _PERIOD or s.repeat % (1 / 16)
                    or s.repeat - _PERIOD < starts[-1]):
                return
            if (prev and prev.repeat is not None and s.repeat != prev.repeat
                    and s.repeat - _PERIOD < prev.repeat):
                return
        elif s.elapsed >= starts[-1]:
            return
        if not self.selection.accept(s.branch, s.t):
            self.challenge = s
            return
        self.challenge = None
        if self.last and self.branch != s.branch:
            self.fixed.clear()
            self.repeats.clear()
        if s.repeat is not None:
            # 原表的延长波仅作稳定标识，倒计时取自本轮成对计时器。
            base = starts[-1] + _PERIOD * int((s.repeat - starts[-1]) // _PERIOD)
            self.repeats[base] = s.repeat
        delay = math.ceil(s.t - s.elapsed)
        for base in (*starts, *self.repeats):
            due = self.repeats.get(base, base)
            if due <= s.elapsed and base not in self.fixed:
                # 不把已过的波次重新推到未来。两次采样间的停表只计到本帧时刻。
                self.fixed[base] = min(math.floor(s.t), math.ceil(due + s.t - s.elapsed))
        self.offset = delay
        self.last = s

    def pending(self, base):
        return bool(self.last and not self.checking
                    and (base in STARTS[self.branch] or base in self.repeats)
                    and self.last.elapsed < self.repeats.get(base, base))

    def align(self, name, schedule, manual=False):
        if name not in STARTS or not manual and name != self.branch:
            return schedule
        events = []
        starts = STARTS[name]
        repeat_template = None
        for e in schedule.get("events", ()):
            if e.get("wave"):
                base = e["base"]
                shift = e["t"] - base
                if base > starts[-1]:
                    repeat_template = e
                    continue
                at = base if manual else self.fixed.get(base, base + self.offset)
                e = _warning(e, at + shift)
            events.append(e)
        if not manual and self.last and repeat_template:
            shift = repeat_template["t"] - repeat_template["base"]
            for base, due in self.repeats.items():
                at = self.fixed.get(base, math.ceil(due + self.last.t - self.last.elapsed))
                events.append(_warning(dict(repeat_template, base=base), at + shift))
        return dict(schedule, events=sorted(events, key=lambda e: e["t"]),
                    advisory=("后续两路进攻", "集结后约每三分钟一轮，留意小地图"))


def _warning(e, at):
    # 计时归零只是创建部队。完成集结后才发送进攻，随后按 AI 周期刷新小地图。
    return dict(e, t=at, estimated=True, estimate_only=True, ping_slack=7,
                estimate_hint="集结后出击，以小地图红点为准")
