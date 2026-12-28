"""熔火、采集和矿工的任务时间表。表定发令、生成、集结和出发分别处理。"""

from typing import ClassVar

from ai_clock import Timeline

MOLTEN = "熔火危机"
ESCORT = "机会渺茫"
MINERS = "营救矿工"
MAPS = frozenset((MOLTEN, ESCORT, MINERS))
_RANDOM = (540, 720, 900, 1080, 1260, 1440)
_ESCORT_CYCLES = (
    (300, 325),
    (495, 515, 535, 555),
    (745, 765, 785, 805, 825, 845),
    (1118, 1148, 1178, 1208, 1238),
    (1508, 1523, 1538, 1553, 1583, 1613, 1643, 1673, 1703),
)
_ESCORT_PHASES = {
    base: (number, base == cycle[0])
    for number, cycle in enumerate(_ESCORT_CYCLES, 1)
    for base in cycle
}
_MINER_ATTACKS = (390, 780, 1050, 1380, 1590, 1680, 1920)
_MINER_EVENTS = (
    225,
    480,
    540,
    720,
    900,
    912,
    990,
    1158,
    1164,
    1410,
    1560,
    1620,
    1740,
    1770,
)


class Tracker(Timeline):
    """营救矿工的七次攻基地发令与发船、奖励提示共用任务 AI 计时器。"""

    triggers: ClassVar[dict[int, int]] = {t: t for t in _MINER_ATTACKS + _MINER_EVENTS}

    def pending(self, base):
        return base in _MINER_ATTACKS and super().pending(base)


def _warning(event, label, slack, hint):
    # 保留原预警入口。缺少集结完成的实况信号时不按归零秒播出发。
    return dict(
        event,
        label="红点-" + label,
        estimate_only=True,
        estimated=True,
        ping_slack=slack,
        estimate_hint=hint,
    )


def _clock(t):
    return f"{t // 60:02}:{t % 60:02}"


def _molten(schedule, now):
    out = []
    windows = []
    repeat = None
    for e in schedule.get("events", ()):
        base = e.get("base", e["t"])
        if not e.get("wave"):
            out.append(e)
            continue
        if base == 210:
            out.append(_warning(e, "地面进攻", 7, "集结后进攻，来向随据点变化"))
        elif base == 360:
            out.append(
                _warning(e, "地面或空投", 10, "按难度选择地面或空投，来向不固定")
            )
        elif base in _RANDOM:
            # 第三批随机浮动，之后根据累计偏差限制随机方向，仍在各自 ±90 秒内。
            # 窗口用当前局的绝对时刻，含手动偏移。只作任务提示，不交给红点和雷达。
            lo, hi = e["t"] - 90, e["t"] + 90
            windows.append((lo, hi))
            out.append(
                dict(
                    e,
                    wave=False,
                    kind="event",
                    estimated=True,
                    window=(lo, hi),
                    meta="",
                    label=f"随机进攻 · {_clock(lo)}～{_clock(hi)}",
                )
            )
        elif base == 1620:
            # 第八批结束后至少等到 25:00，再每 120 个 AI 秒触发一次第七型。
            # 第八批可晚至 25:30，AI 钟也可能暂停，不把旧表的三分钟间隔当红点。
            repeat = e["t"]
            out.append(
                dict(
                    e,
                    wave=False,
                    kind="event",
                    estimated=True,
                    meta="",
                    label="后续进攻 · 约每两分钟",
                )
            )
        elif base < 1620:
            out.append(e)
    result = dict(schedule, events=out)
    next_window = next(((lo, hi) for lo, hi in windows if now <= hi), None)
    if next_window:
        lo, hi = next_window
        result["advisory"] = ("随机进攻时段", f"{_clock(lo)}～{_clock(hi)} · 看小地图")
    elif repeat is not None:
        result["advisory"] = (
            "后续进攻" if now < repeat else "持续进攻",
            f"约 {_clock(repeat)} 起 · 每两分钟左右"
            if now < repeat
            else "约每两分钟 · 看小地图",
        )
    return result


def _escort(e):
    base = e.get("base", e["t"])
    if base in _ESCORT_PHASES:
        number, first = _ESCORT_PHASES[base]
        if first:
            return _warning(
                e,
                f"采集点·第{number}轮",
                10,
                "护送机器人，后续批次随前一批集结进度变化",
            )
        # 后续等待从上一批生成完毕算起。不能用固定间隔倒推出兵秒或方向。
        return dict(
            e,
            wave=False,
            kind="event",
            estimated=True,
            meta="",
            label=f"第{number}轮采集点增援（约）",
        )
    if base in (600, 930):
        # 先随机选一处扩张点，再出击另一处。出生位置并非攻击目标。
        return _warning(e, "左或右", 10, "敌袭分矿，前后两次目标相反")
    if base == 180:
        return _warning(e, "左或右", 7, "随机选择进攻路线，留意基地入口")
    if base in (1275, 1686):
        return _warning(e, "进攻基地", 10, "左侧生成，集结后的行军路线看小地图")
    return e


def _miners(e, tracker):
    if (
        isinstance(tracker, Tracker)
        and tracker.last
        and e.get("base", e["t"]) in tracker.triggers
    ):
        e = dict(e, t=tracker.when(e))
    # 排队播报结束之后才创建运输机。发令表不能给出精确起飞时刻。
    if e.get("wave"):
        return dict(
            e,
            estimated=True,
            estimate_only=True,
            ping_slack=30,
            estimate_hint="先播报再集结，空投以小地图为准",
        )
    return e


def align(mapname, schedule, now, tracker=None):
    """只处理三张任务图，不修改共享表，手动偏移已包含在传入的 t 内。"""
    # 熔火和机会的出兵门槛比较游戏任务时间，只有轮询在等 AI 秒。
    # 一次时停可能推迟刚好撞上的事件，不能把后面的整张表顺延。
    if mapname == MOLTEN:
        return _molten(schedule, now)
    if mapname == ESCORT:
        return dict(schedule, events=[_escort(e) for e in schedule.get("events", ())])
    if mapname == MINERS:
        events = [_miners(e, tracker) for e in schedule.get("events", ())]
        return dict(schedule, events=sorted(events, key=lambda e: e["t"]))
    return schedule
