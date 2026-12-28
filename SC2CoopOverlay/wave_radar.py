"""来向预报。只接收已校时的出兵时间表和游戏时钟，不读屏，不推演敌军移动。"""
import math
import re
from dataclasses import dataclass
from functools import lru_cache

from waveclock import lane

MAX_LEAD = 15
# 坐标取自静态地图目标。原点在左下，x 向右，y 向上。方向点与地标分开。
# 每张图以地图矩形中点对准圆心，按同一比例缩放两轴。
LANDMARKS = {
    "天界封锁": (208, 216, "lock", ((40, 100), (104, 100), (97, 162), (163, 100), (128, 40))),
    "往日神庙": (192, 200, "temple", ((102, 101),)),
    "净网行动": (208, 192, "terminal", ((42, 53), (61, 104), (108, 63), (124, 126), (181, 58))),
    "虚空降临": (152, 192, "gate", ((18, 64), (72, 54), (132, 56))),
    "熔火危机": (200, 200, "station", ((57, 137),)),
    "虚空撕裂": (208, 200, "base", ((28, 24),)),
    "克哈裂痕": (216, 216, "base", ((38.5, 42.5), (54.5, 26.5))),
    "死亡摇篮": (256, 256, "terminal", ((132, 185), (49, 158), (215, 125), (72, 73), (210, 54))),
    "升格之链": (216, 184, "pit", ((173, 39),)),
    "黑暗杀星": (216, 192, "shard", ((159, 70), (106, 46), (48, 130), (117, 126), (47, 66))),
    "聚铁成兵": (216, 200, "chamber", ((166, 70), (86, 143), (167, 151))),
    "机会渺茫": (168, 184, "lab", ((94, 38),)),
    "营救矿工": (200, 184, "dock", ((54, 58), (74, 78), (51, 101), (53, 139),
                                    (115, 74), (131, 128), (92, 142), (112, 37), (175, 114))),
    "湮灭快车": (224, 160, "rail", ((25, 130), (19, 53), (76, 10))),
}
# 只接受明确的来向。诸如“奖励”“卫队”“右侧空投点”不一定是方位的前半句。
HEADINGS = {
    "左上": (-1, -1), "上": (0, -1), "右上": (1, -1),
    "左": (-1, 0), "中": (0, 0), "右": (1, 0),
    "左下": (-1, 1), "下": (0, 1), "右下": (1, 1),
}
DIRECTION = re.compile(r"(?:攻基地|奖励|空投)?(左上|左下|右上|右下|左|右|上|下|中)(?:侧|方|间)?(?:地面|空投点)?$")


@dataclass(frozen=True)
class Signal:
    bearing: str
    seconds: int
    candidate: bool = False
    drop: bool = False


@lru_cache(maxsize=64)
def bearings(label):
    """＋ 表示同时来袭，或 表示候选。随机、未知、无方位的标签不编坐标。"""
    clean = re.sub(r"[（(][^）)]*[）)]", "", label).replace("·", "").replace(" ", "")
    result = []
    for together in re.split(r"[+＋&和]", clean):
        options = together.split("或")
        for place in options:
            match = DIRECTION.fullmatch(place)
            if match:
                result.append((match[1], len(options) > 1, "空投" in place))
    return tuple(dict.fromkeys(result))


def forecast(events, now, lead, mapname, clearance):
    """每路单独算期限，首路刷出不遮挡后一路，只在 (0, 15] 秒内显示。"""
    window = min(MAX_LEAD, max(0, lead))
    if window <= 0 or not math.isfinite(now):
        return ()
    signals = {}
    for e in events:
        if not e.get("wave") or not 0 < e["t"] - now <= window:
            continue
        if clearance.is_closed(mapname, e):
            continue
        seconds = math.ceil(e["t"] - now)
        for bearing, guess, drop in bearings(lane(e)):
            # 同一方向的几批用最近一个时间。该批出现时再显示下一批。
            uncertain = guess or bool(e.get("route_estimate")) or "（估）" in e.get("label", "")
            s = Signal(bearing, seconds, uncertain, drop)
            prev = signals.get(bearing)
            if prev is None or (seconds, guess, not drop) < (prev.seconds, prev.candidate, not prev.drop):
                signals[bearing] = s
    return tuple(sorted(signals.values(), key=lambda x: (x.seconds, x.candidate, x.bearing)))


@lru_cache(maxsize=32)
def landmarks(mapname):
    """以地图中心为零，半径为一。屏幕 y 轴朝下，所有静态目标均无占领状态。"""
    info = LANDMARKS.get(mapname.partition("-")[0])
    if not info:
        return ()
    width, height, kind, points = info
    factor = 2 / max(width, height)
    return tuple((kind, (x - width / 2) * factor, (height / 2 - y) * factor)
                 for x, y in points)


def placement(rect, work, side, gap):
    """副屏可有负坐标。左侧贴边时换至同屏另一侧，不修改挂件坐标。"""
    x, y, w, h = rect
    left, top, right, bottom = work
    space = (x - left, right - x - w, bottom - y - h, y - top)
    for edge in range(4):
        if space[edge] >= side + gap:
            break
    else:
        edge = max(range(4), key=space.__getitem__)
    side = min(side, space[edge] - gap, right - left, bottom - top)
    if side < 100:
        return None
    xx, yy = x + (w - side) // 2, y + (h - side) // 2
    if edge == 0:
        xx = x - side - gap
    elif edge == 1:
        xx = x + w + gap
    elif edge == 2:
        yy = y + h + gap
    else:
        yy = y - side - gap
    return max(left, min(xx, right - side)), max(top, min(yy, bottom - side)), side
