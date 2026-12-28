"""神庙 A/B 辨认。优先核验关卡标记，缺字段时退回早期混合体变化。"""

from route_sync import Selection

GROUND = ("HybridDestroyer", "HybridReaver", "HybridBehemoth", "HybridDominatorVoid")
FLYING = ("HybridNemesis",)


def sample(units):
    def total(group):
        return sum(sum(units.get(n, (0, 0, 0, 0))[2:4]) for n in group)

    return total(GROUND), total(FLYING)


class Temple:
    def __init__(self):
        self.auto = False
        self.previous = None
        self.branch = None
        self.selection = Selection()

        self.signal = None
        self.confirmed = {}
        self.race = ""
        self.past_at_identification = set()

    @property
    def checking(self):
        return self.selection.candidate is not None

    def observe(self, t, counts, signal=None):
        # 路线、九分钟和十八分钟岔路共同复核。集结命令随每波更新，不参与投票。
        if signal is not None and self.selection.accept(
                (signal.branch, signal.at_nine, signal.at_eighteen), t):
            if self.signal and (self.signal.branch != signal.branch
                    or self.signal.at_nine != signal.at_nine
                    or self.signal.at_eighteen != signal.at_eighteen):
                self.confirmed.clear()
            self.branch = signal.branch
            self.signal = signal
        if self.branch or counts is None:
            return self.branch
        if self.previous and 0 < t - self.previous[0] <= 35:
            last, before = self.previous
            if any(last <= s and s + 1 < t <= s + 35 for s in (360, 600, 750)):
                ground, air = (a - b for a, b in zip(counts, before))
                if ground > 0 and air == 0:
                    self.branch = "往日神庙-A"
                elif air > 0 and ground == 0:
                    self.branch = "往日神庙-B"
        self.previous = t, counts
        return self.branch


# 只提供手动局部校时。记录的是固定出兵秒数，不能从指挥官推断施法。
SEGMENTS = ((542, (602, 662)), (1097, (1157,)), (1352, (1412, 1422, 1482)))


def segment(t, events=(), offset=0):
    """按游戏时钟选择校时段，已推迟的段可在最后一个预计红点前撤销。"""
    for start, group in reversed(SEGMENTS):
        if t - offset < start:
            continue
        # events 已含全局偏移、本段时停及集结时间，不能再叠加一次。
        end = group[-1] + 20 + offset
        for e in events:
            if e.get("wave") and e.get("base") in group:
                end = max(end, e["t"])
        return group if t < end else None
