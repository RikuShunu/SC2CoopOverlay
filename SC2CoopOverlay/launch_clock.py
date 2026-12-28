"""虚空降临。普通进攻共享穿梭机的调度钟，奖励进攻另等研究船落地。"""

from ai_clock import Sample, Timeline

__all__ = ("MAP", "Sample", "Tracker")

MAP = "虚空降临"

# 左列是旧表的稳定标识，右列是调度到进攻触发器的 AI 秒。
# 每轮穿梭机发令后另有 30 秒间隔，不等待穿梭机抵达或被消灭。
_ATTACK = {
    180: 180,
    300: 300,
    450: 450,
    600: 600,
    660: 660,
    840: 840,
    1008: 1005,
    1158: 1155,
    1308: 1305,
    1458: 1455,
}
_BONUS = {980: "右", 1300: "左"}
_SCHEDULE = _ATTACK | {base: base for base in _BONUS}
_HINT = {
    450: "按两侧分矿建筑选择来向，集结后出击",
    600: "奖励研究船落地后，右侧还可能增援",
    840: "按两侧建筑分布选择来向，集结后出击",
}


class Tracker(Timeline):
    triggers = _SCHEDULE

    def pending(self, base):
        return base in _ATTACK and super().pending(base)

    def align(self, schedule, now):
        rows = []
        result = dict(schedule)
        for event in schedule.get("events", ()):
            base = event.get("base", event["t"])
            if not event.get("wave") or base not in _SCHEDULE:
                rows.append(event)
                continue
            at = self.when(event)
            if base in _BONUS:
                # 研究船可以被击毁或延迟降落。保留参考时刻，不计入红点和反隐。
                side = _BONUS[base]
                rows.append(
                    dict(
                        event,
                        t=at,
                        wave=False,
                        kind="event",
                        estimated=True,
                        meta="",
                        label=f"奖励护送 · 落地后可能从{side}侧增援",
                    )
                )
                if abs(now - at) <= 15:
                    result["advisory"] = ("奖励护送", f"研究船落地后留意{side}侧增援")
                continue
            rows.append(
                dict(
                    event,
                    t=at,
                    estimated=True,
                    estimate_only=True,
                    ping_slack=7,
                    estimate_hint=_HINT.get(base, "集结后出击，以小地图红点为准"),
                )
            )
        result["events"] = sorted(rows, key=lambda e: e["t"])
        return result
