"""神庙关键帧里的分支与集结参数。只解析本地存档，缺字段就交还原判定。"""

from dataclasses import dataclass
from struct import unpack_from

from probe import script_offset as _field


@dataclass(frozen=True)
class Pattern:
    branch: str
    at_nine: int
    at_eighteen: int
    vector: int
    gather: int


def pattern(blob):
    # 当前地图自身的字符串表保存相对位置。取两个相邻的同名项来定位，
    # 再将分支变量与本局 A / B 字符串的引用相互核对，不写死某局的 ID。
    anchor = b"ShakurasTempleLife\0"
    i = blob.find(anchor)
    if i < 0 or i + 110 > len(blob) or not blob.startswith(anchor, i + 27):
        return
    origin = i - unpack_from("<I", blob, i + 19)[0]
    if origin < 4 or not origin < i:
        return
    size = unpack_from("<I", blob, origin - 4)[0]
    if not i + 110 <= origin + size <= len(blob):
        return
    for at, back in ((46, 27), (55, 54), (65, 63), (75, 73)):
        if origin + unpack_from("<I", blob, i + at)[0] != i + back:
            return
    if (blob[i + 63 : i + 65], blob[i + 73 : i + 75]) != (
        b"A\0",
        b"B\0",
    ) or not blob.startswith(b"gt_Init08Difficulties_Func\0", i + 83):
        return
    pa, pb = (unpack_from("<I", blob, i + idx)[0] for idx in (59, 69))
    root = _field(blob, b"gv_attackPatternSet")
    if (
        not root
        or root + 18 > size
        or any(
            _field(blob, key) != root + delta
            for delta, key in (
                (1, b"gv_attackWavePattern"),
                (5, b"gv_waveB_09mins_Branch"),
                (9, b"gv_waveB_18mins_Branch"),
                (13, b"gv_persistentAttackLevel"),
                (17, b"gv_firstAttackWave"),
            )
        )
    ):
        return
    enabled, ref, nine, eighteen, level, first = unpack_from(
        "<B4IB", blob, origin + root
    )
    if (
        enabled != 1
        or not ref
        or (pa == ref) == (pb == ref)
        or nine not in (1, 2)
        or eighteen not in (1, 2)
        or level > 5
        or first > 1
    ):
        return
    row = _field(blob, b"auto_gf_SendAttackgatherfor_lp_attackVector")
    if (
        not row
        or row + 16 > size
        or _field(blob, b"auto_gf_SendAttackgatherfor_lp_gatherFor") != row + 4
    ):
        return
    direction, wait, strength, tier = unpack_from("<4I", blob, origin + row)
    if (
        direction > 4
        or wait not in {x * 4096 for x in (0, 3, 5, 10, 15, 20, 30)}
        or bool(direction) != bool(wait)
        or max(strength, tier) > 6
    ):
        return
    return Pattern(
        "往日神庙-A" if pa == ref else "往日神庙-B",
        nine,
        eighteen,
        direction,
        wait // 4096,
    )


# 键为游戏生成部队的秒数，值为各路口的集结秒数。B 线同向双批取首批。
# 普通空投直接触发警示。右上空运也走集结流程，但不能拿它校准地面波。
_COMMON = {
    362: 20,
    407: 15,
    452: 15,
    602: 20,
    722: 20,
    752: 20,
    1082: 20,
    1097: 30,
    1352: 15,
    1412: 15,
    1422: 15,
    1482: 15,
}
GATHER = {
    "往日神庙-A": {
        **_COMMON,
        182: 15,
        257: 30,
        542: 15,
        662: 20,
        797: 20,
        1202: 15,
        1325: 15,
    },
    "往日神庙-B": {**_COMMON, 182: 10, 252: 30, 542: 10, 662: 15, 817: 20, 1202: 20},
}
AIR_GATHER = {
    "往日神庙-A": {902: 3, 922: 5, 1157: 20},
    "往日神庙-B": {997: 3, 1017: 5, 1157: 20, 1222: 15, 1242: 10},
}

# 同一条记录的分路科技级。保留主级和单条 base，血盾、预警均只计算一次。
ROUTES = {
    602: "左上T4＋右下T2",
    1352: "左上T4＋右下T6",
    1482: "左上T5＋左下T7＋右下T6",
}

# 地面单位完成折跃或空投后才启动集结计时。人类和异虫取混编的常见等待，
# 纯空军可能更早。老帧缺少敌方种族时沿用最早估计，保留额外等待范围。
ENTRY = {"星灵": 2, "人类": 4, "异虫": 4}


def aliases(name, base, state):
    """只共享同一批进攻的播报。同为 902 秒的右上进攻和上方空投是两件事。"""
    if base in (252, 257):
        return {(branch, second, state) for branch in GATHER for second in (252, 257)}
    if base in _COMMON or base in (182, 542, 662, 1157, 1202):
        return {(branch, base, state) for branch in GATHER}
    return {(name, base, state)}


def alerted(history, key):
    return not history.isdisjoint(aliases(*key))


def _lane(pattern, base):
    if pattern.branch != "往日神庙-B":
        return
    if base in (542, 662) and pattern.at_nine:
        top = (pattern.at_nine == 1) == (base == 542)
        return "左上" if top else "右下"
    if base in (1082, 1097) and pattern.at_eighteen:
        if pattern.at_eighteen == 2:
            return "左下"
        return "左上" if base == 1082 else "右下"


def undecided(schedule, other, *, race="", past=()):
    """共同波按较早的集结结束时刻预警。路线有歧义时不宣称红点已出。"""
    peer = {(e["base"], e["wave"]): e for e in other.get("events", ())}
    out = []
    for event in schedule.get("events", ()):
        base = event["base"]
        b_base = 252 if base == 257 else base
        alt = peer.get((b_base, event["wave"]))
        if not alt:
            continue
        if event["wave"]:
            times = []
            for name, target in (("往日神庙-A", base), ("往日神庙-B", b_base)):
                wait = GATHER[name].get(target, AIR_GATHER[name].get(target))
                entry = ENTRY.get(race, 0) if base not in past else 0
                start = event["t"] + target - base
                times.append((start if wait is None else start + wait + 2 + entry,
                              start, wait or 0))
            due, spawn, wait = min(times)
            spread = max(times)[0] - due
            event = dict(event, t=due, spawn=spawn, ping_slack=spread + 10)
            if wait:
                event["gather"] = wait
            if spread:
                event.update(estimate_only=True, estimate_hint="路线待确认，按较早的红点预警")
            if base in (542, 662, 1082, 1097):
                event = dict(event, label=alt["label"])
            elif base == 902:
                event = dict(event, label="红点-右上或空投上方", meta="")
            elif base == 1202:
                event = dict(event, meta="")
        out.append(event)
    return dict(schedule, events=sorted(out, key=lambda e: e["t"]))


def last_gather(events, signal, t):
    """只确认最近一条地面命令。空运、同向双批和过期命令都不能校正别波。"""
    if not 1 <= signal.vector <= 3:
        return
    order = max(
        (
            e
            for e in events
            if e.get("wave") and e["t"] <= t and "空投" not in e["label"]
        ),
        key=lambda e: e["t"],
        default=None,
    )
    if not order or t - order["t"] >= 32:
        return
    base = order["base"]
    if base not in GATHER[signal.branch]:
        return
    if signal.branch == "往日神庙-B" and base in (542, 662):
        return
    lane = _lane(signal, base) or order["label"]
    if ("", "左下", "左上", "右下")[signal.vector] not in lane:
        return
    if signal.gather in (10, 15, 20, 30):
        return base, signal.gather


def align(schedule, signal, confirmed=None, *, race="", past=()):
    """局内时间表只改显示目标。保留 base 供血盾、语音去重及手动校时使用。"""
    events = []
    for event in schedule.get("events", ()):
        base = event["base"]
        wait = GATHER[signal.branch].get(base, AIR_GATHER[signal.branch].get(base))
        if event["wave"] and wait is not None:
            start = event["t"]
            if confirmed and base in GATHER[signal.branch]:
                wait = confirmed.get(base, wait)
            # 迟来编队不能把已过零的本波挪回未来。召集结束后，若集结地
            # 尚不足两人，地图脚本还会等至多 4 个 AI 秒，再等 2 秒发起攻击。
            nominal = start + wait + 2
            entry = ENTRY.get(race, 0) if base not in past else 0
            slack = (6 if race == "异虫" else 5) if entry else 10
            event = dict(event, spawn=start, t=nominal + entry, gather=wait,
                         entry=entry, ping_slack=slack)
            lane = ROUTES.get(base) or _lane(signal, base)
            if lane:
                event["label"] = "红点-" + lane
        events.append(event)
    return dict(schedule, events=sorted(events, key=lambda e: e["t"]))
