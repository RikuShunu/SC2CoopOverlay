"""复盘图表。曲线沿用观测值，断采位置留白。每页共用相同的游戏秒。"""

from bisect import bisect_left
from act_model import BURST, fmt_time
from act_strip import SELF, ALLY

LEFT, RIGHT, RAIL = 65, 792, 608
DIM, GRID, WHITE = "#a0b7ce", "#263e56", "#ecf4ff"


def crossings(points, row):
    result = []
    prev = None
    for i, point in enumerate(points):
        if i and point.t - points[i-1].t > 45:
            prev = None
        values = tuple(map(row.get, point.pair))
        if None in values:
            prev = None
        elif values[0] != values[1]:
            winner = int(values[0] < values[1])
            if prev is not None and winner != prev:
                result.append(i)
            prev = winner
    return result


def step(view, row, index):
    pts, end, sec = view.match.points, view.match.end, view.sec
    yr = 554
    top = 462
    maxval = max(1, max(row.get(score) or 0 for pt in pts for score in pt.pair))
    def px(t):
        return LEFT + (RIGHT-LEFT)*t/max(1, end)
    def py(v):
        return yr - (yr-top)*v/maxval
    if row == BURST and index in view.peak_indices:
        view.rect(px(max(0, sec-60)), top, px(sec), yr, "#1b3845")
    for fraction in (0, .5, 1):
        val = maxval*fraction
        label = f"{val/1000:.1f}k" if val >= 10000 else f"{val:.1f}" if row.key == "ratio" else f"{val:.0f}"
        view.text(54, py(val), label, DIM, 11, anchor="e", digit=True)
        view.line(LEFT, py(val), RIGHT, py(val), color=GRID, dash=(3, 4))
    for i, col in enumerate((SELF, ALLY)):
        last = None
        path = []
        for pt in pts:
            value = row.get(pt.pair[i])
            if value is None or (last and pt.t - last[0] > 45):
                if len(path) > 3:
                    view.line(*path, color=col, width=1.8)
                path, last = [], None
            if value is None:
                continue
            if last:
                path.extend((px(pt.t), py(last[1])))
            path.extend((px(pt.t), py(value)))
            last = pt.t, value
        if len(path) > 3:
            view.line(*path, color=col, width=1.8)
    x = px(sec)
    view.line(x, top-4, x, yr+5, color="#86a7c3", dash=(3, 3))
    for i, col in enumerate((SELF, ALLY)):
        v = row.get(pts[index].pair[i])
        if v is not None:
            view.dot(x, py(v), 4, col, "#101f32")


def timeline(view):
    points, sec, end = view.match.points, view.sec, view.match.end
    k = (RIGHT-LEFT)/max(end, 1)
    for i in range(5):
        t = end*i/4
        view.text(LEFT+t*k, 581, fmt_time(t), DIM, 12,
                  anchor="w" if i==0 else ("e" if i==4 else "center"), digit=True)
    tick = LEFT + k*sec
    view.line(LEFT, RAIL, RIGHT, RAIL, color="#34495e", width=6)
    view.line(LEFT, RAIL, tick, RAIL, color="#56d7da", width=6)
    view.dot(tick, RAIL, 7.5, "#61e5dd", "#9afff7")
    view.text(18, RAIL, "回看", DIM, 12)
    def jump(delta):
        view.seek_index(view.index+delta)
    if not view.section and view.metric() == BURST:
        view.text(24,644,"定位各自爆发最高的一分钟",DIM,13,anchor="w")
        for i, side in enumerate(("本人", "队友")):
            j = view.peak_indices[i]
            label, jump_to = "暂无峰值", None
            if j is not None:
                end = points[j].t
                label = fmt_time(end-60) + "–" + fmt_time(end)
                jump_to = lambda j=j: view.seek_index(j)
            left = 310 + i * 178
            view.button(left,628,left+171,659,side+"  "+label,jump_to,view.index==j)
    elif view.section == 0:
        row = view.metric()
        turns = crossings(points, row)
        before = [i for i in turns if i < view.index]
        after = [i for i in turns if i > view.index]
        view.text(24, 644, f"数值交叉 {len(turns)} 次" if turns else "拖动图表或时间轴回看",
                  DIM, 13, anchor="w")
        view.button(438, 628, 545, 659, "上次交叉",
                    (lambda: view.seek_index(before[-1])) if before else None)
        view.button(552, 628, 659, 659, "下次交叉",
                    (lambda: view.seek_index(after[0])) if after else None)
    else:
        view.text(24, 644, "按同一游戏时刻对比 · 每局算一次，结束较早的对局不补零",
                  DIM, 12, anchor="w")
        view.button(462, 628, 553, 659, "前一帧", (lambda: jump(-1)) if view.index else None)
        view.button(561, 628, 652, 659, "后一帧",
                    (lambda: jump(1)) if view.index+1 < len(points) else None)
    view.button(669, 628, 794, 659, "回到最后", lambda: view.seek_index(len(points)-1), True)


def closest(points, value):
    i = bisect_left(points, value, key=lambda p: p.t)
    if i >= len(points):
        return len(points)-1
    if i and points[i].t-value >= value-points[i-1].t:
        return i-1
    return i
