"""只调整地图明确有难度条件的波次。识别档位不等于能换算该波血盾。"""

import paired_routes

# 这些任务按两个 AI 各自的档位或较低档决定是否发令。
_LOW = {
    "虚空撕裂-左": (240,),
    "虚空撕裂-右": (180,),
    "克哈裂痕": (120,),
    "湮灭快车": (240,),
    "虚空降临": (180,),
    "死亡摇篮": (240, 540, 900),
    "营救矿工": (390,),
    "熔火危机": (210,),
    "亡者之夜": (840,),
}
# 另一些触发器检查双方平均后取整的任务难度。只在任务档为 1 时跳过的批次单列。
_MISSION_LOW = {"净网行动": (228,), "机会渺茫": (180,), "往日神庙-A": (1279,)}
_CASUAL = {
    "虚空撕裂-右": (540, 900),
    "虚空撕裂-左": (600, 960),
    "湮灭快车": (420, 780, 1140, 1440),
}


def alternate(name, pair):
    """黑暗杀星取较低档，聚铁成兵检查任务整体难度。"""
    if not pair:
        return False
    if name == paired_routes.SCYTHE:
        return min(pair) <= 2
    return name == paired_routes.PARTS and sum(pair) <= 4


def apply(name, schedule, pair):
    """读取已确认的档位。仅按原始 base 过滤，保留手调、事件和分支专属计算。"""
    if not pair or min(pair) >= 3:
        return schedule
    omit = set(_LOW.get(name, ()))
    if sum(pair) <= 4:
        omit.update(_MISSION_LOW.get(name, ()))
    if max(pair) == 1:
        omit.update(_CASUAL.get(name, ()))
    if not omit and name != "升格之链":
        return schedule
    rows = []
    for event in schedule.get("events", ()):
        if event.get("wave"):
            base = event["base"]
            if base in omit:
                continue
            if name == "往日神庙-A" and base == 1217 and sum(pair) <= 4:
                event = dict(event, meta=event.get("meta", "").replace("T3", "T2"))
            if name == "升格之链" and base == 210:
                # 护卫队与攻基地是两条指令。低难只跳护卫队。
                label = event["label"].removeprefix("卫队＋").removeprefix("卫队+")
                event = dict(event, label=label)
        rows.append(event)
    return dict(schedule, events=rows)
