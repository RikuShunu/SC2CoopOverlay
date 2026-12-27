"""单分钟爆发。局内、录像、旧缓存和示例共用同一组时间边界。"""

from collections import deque
from dataclasses import replace


class MinutePeak:
    """每 30 游戏秒推进一次。首个完整窗口前无值，断档只丢弃未完成的窗口。"""
    def __init__(self):
        self.best = (None, None)
        self.recent = deque(maxlen=2)
        self.last_t = -1
        self.high = (0, 0)

    def push(self, t, kills):
        # 开局计分事件通常在第 1 个游戏帧，只允许真实的双零起点。
        if t == 1/16 and kills == (0, 0):
            t = 0
        if t < 0 or t <= self.last_t:
            return self.best
        self.last_t = t
        if any(n < old for n, old in zip(kills, self.high)):
            self.recent.clear()
            return self.best
        self.high = kills
        # 录像还含 10 秒细帧，不拿它们与局内的 30 秒采样混合比较。
        if t % 30:
            return self.best
        if self.recent and t - self.recent[-1][0] != 30:
            self.recent.clear()
        if len(self.recent) == 2:
            start = self.recent[0][1]
            self.best = tuple(max(old or 0, end - begin)
                              for old, end, begin in zip(self.best, kills, start))
        self.recent.append((t, kills))
        return self.best


def series(points):
    """按时间顺序计算，回看时不提前显示未来一分钟的成绩。"""
    peak = MinutePeak()
    for point in points:
        values = peak.push(point.t, tuple(s.killed for s in point.pair))
        yield replace(point, pair=tuple(replace(s, burst=v) for s,v in zip(point.pair, values)))


def peak_index(points, side):
    """跳到首次取得本局最高值的窗口末端。没有击杀时没有可跳转的爆发。"""
    best = points[-1].pair[side].burst if points else None
    if best:
        return next(i for i,p in enumerate(points) if p.pair[side].burst == best)
