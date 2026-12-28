"""聚铁成兵、黑暗杀星。只读已抽出的首波和当前任务阶段，不把随机波外推成固定交替。"""

from dataclasses import dataclass
from math import isfinite

import route_script
from route_sync import Selection

PARTS = "聚铁成兵"
SCYTHE = "黑暗杀星"
MAPS = (PARTS, SCYTHE)
_TIMES = {
    PARTS: (225, 390, 600, 846, 1032, 1200, 1440, 1620, 1800),
    SCYTHE: (168, 420, 540, 750, 960, 1140, 1320, 1440, 1560),
}
# 低难黑暗杀星不执行常规首波。按原触发器编号重排，保留原表的 base 供校时和去重。
# 8 分钟的首次进攻固定走左，18、22、24 分钟分别临场抽取来向。
_SCYTHE_LOW = {
    420: (480, "左"), 540: (600, "左"), 750: (780, "上"),
    960: (1080, "上或左"), 1320: (1320, "上或左"), 1440: (1440, "上或左"),
}
# 录像中运输机和伴飞单位在触发后 1.5 至 1.8125 秒生成。
_SPAWN = 2
_FRESH = 45
_FLAG = b"gv_attackWave02_AttackP1"
_PARTS_TAG = b"gt_AttackWave03ExpansionAttack1_Func"
_SCYTHE_TAG = b"gt_AttackWave04BaseAttack_Func"


@dataclass(frozen=True)
class Reading:
    name: str
    t: float
    second_p1: int
    direction: int = 0
    bosses: int = 0


def _valid(s):
    if (not isinstance(s, Reading) or s.name not in MAPS
            or type(s.t) not in (int, float)
            or type(s.second_p1) is not int or s.second_p1 not in (0, 1)):
        return False
    times = _TIMES[s.name]
    # 首波前默认 false 没有来向含义。
    if not times[0] + _SPAWN <= s.t < times[-1] + _SPAWN:
        return False
    if s.name == SCYTHE:
        return s.t < times[1] + _SPAWN
    if type(s.direction) is not int or type(s.bosses) is not int:
        return False
    # 前两次任务分别将方向锁为右、左，击退后恢复随机。拒绝跨阶段拼接。
    return s.bosses in (0, 1, 2) and s.direction in (0, (2, 1, 0)[s.bosses])


def sample(blob, t):
    if not blob or blob.find(_FLAG) < 0:
        return
    parts = _PARTS_TAG in blob
    if parts == (_SCYTHE_TAG in blob):
        return
    if parts:
        section = route_script.locate(blob, _PARTS_TAG, b"gt_AttackWave05ExpansionAttack2_Func")
    else:
        section = route_script.locate(blob, _SCYTHE_TAG, b"gt_AttackWave03ExpoAttack_Func")
    if not section:
        return
    # bool 后紧跟目标 ID 或战绩数组。不能把下一项的前三个字节拼进标志。
    flag = section.offset(_FLAG)
    after = section.offset(b"gv_objectiveGatherArchangelParts" if parts else
                           b"gv_victoryStat_UnitsLostToSliver")
    if not flag or not after or after - flag not in (1, 4) or after + 4 > section.size:
        return
    if after == flag + 4 and any(section.u8(_FLAG, i) for i in (1, 2, 3)):
        return
    second = section.u8(_FLAG)
    if parts:
        bosses = section.offset(b"gv_bossesSlain")
        if (section.offset(b"gv_attackWaveDirection") != flag - 4 or not bosses
                or not (bosses + 4 <= flag - 4 or bosses >= after + 4)):
            return
        reading = Reading(PARTS, t, second, section.u32(b"gv_attackWaveDirection"),
                          section.u32(b"gv_bossesSlain"))
    else:
        reading = Reading(SCYTHE, t, second)
    if _valid(reading):
        return reading


class Tracker:
    def __init__(self):
        self._clear()

    def _clear(self):
        self.last = None
        self.first = Selection()
        self.predicted = {}

    def observe(self, mapname, reading):
        if self.last and self.last.name != mapname:
            self._clear()
        if (not _valid(reading) or mapname != reading.name
                or (self.last and reading.t <= self.last.t)):
            return
        self.last = reading
        # 聚铁第 4 波会复用首波标记。仅在原始第 2 波前记录其值。
        if reading.t < _TIMES[mapname][1] + _SPAWN:
            self.first.accept(reading.second_p1, reading.t)

    def _predict(self, name, base, due, now):
        s = self.last
        if not s or s.name != name or not 0 <= now - s.t <= _FRESH:
            return
        if base == _TIMES[name][1]:
            if self.first.candidate is not None or self.first.t != s.t:
                return
            if name == SCYTHE:
                return ("上" if s.second_p1 else "左"), False
            # 聚铁首波来自上方时，第二波必右。反之仍须看出兵当时的任务锁。
            if not s.second_p1:
                return "右", False
            if due - s.t <= _FRESH:
                return ("上" if not s.direction else "右"), True
        elif name == PARTS and s.direction and due - s.t <= _FRESH:
            # 分矿与主基地使用不同的两组出生点。随机阶段始终保留候选。
            lanes = ("左", "下") if base in (600, 1032) else ("上", "右")
            return lanes[s.direction-1], True

    def align(self, mapname, schedule, now, manual=False, low=False):
        if mapname not in MAPS:
            return schedule
        if self.last and self.last.name != mapname:
            self._clear()
        use_live = not manual and type(now) in (int, float) and isfinite(now)
        rows = []
        for e in schedule.get("events", ()):
            base = e.get("base", e["t"])
            if not e.get("wave") or base not in _TIMES[mapname]:
                rows.append(e)
                continue
            due = e["t"] + _SPAWN
            row = dict(e, t=due, base=base)
            if low is True:
                # 两图的第 1 波都跳过。此时第 2 波用默认分支，不能把布尔位当成首波证据。
                if mapname == SCYTHE:
                    if base in _SCYTHE_LOW:
                        timer, lane = _SCYTHE_LOW[base]
                        row.update(t=due + timer - base, label="红点-" + lane)
                        # 低难的额外混合体数量不同，不能套用常规表的固定数量。
                        row["meta"] = "|".join(k for k in e.get("meta", "").split("|")
                                              if not k.lower().startswith("hybrid"))
                        rows.append(row)
                    continue
                if base == 225:
                    continue
                if base == 390:
                    row["label"] = "红点-右"
                    rows.append(row)
                    continue
            if use_live:
                if now < due:
                    guess = self._predict(mapname, base, due, now)
                    if guess:
                        self.predicted[base] = due, self.last.t + _FRESH, guess
                    else:
                        self.predicted.pop(base, None)
                # 到点后只保留预警时仍有效的结论，不用新阶段回填过去的红点。
                saved = self.predicted.get(base)
                if saved and saved[0] == due and min(now, due) <= saved[1]:
                    lane, estimated = saved[2]
                    # 只有来向待核，不给科技等级添加 estimated 标记。
                    row["label"] = "红点-" + lane + ("（估）" if estimated else "")
            rows.append(row)
        return dict(schedule, events=sorted(rows, key=lambda e: e["t"]))
