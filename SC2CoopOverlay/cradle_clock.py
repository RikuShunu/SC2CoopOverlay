"""死亡摇篮。下一处设施决定当前来向，任务阶段推进会改变下一波。"""

from dataclasses import dataclass
from struct import unpack_from

import route_script
from route_sync import Selection

MAP = "死亡摇篮"
_ORIGIN = {2: "左上", 3: "右上", 4: "左下", 5: "右下"}
_FRESH = 40
_WAVES = (240, 360, 540, 720, 900, 1080, 1260, 1500, 1740, 1980)
_SPAWN = 2  # 本地 435 次双敌槽出兵均在发令后 1.5 秒，按整秒显示。
_LOW_SKIP = (240, 540, 900)
# 两名玩家的贡献相加。键是引爆秒数，值依次为初始限时与每座设施增加的秒数。
_LIMITS = {24: (450, 450), 26: (480, 510), 27: (540, 540),
           28: (510, 570), 29: (570, 600), 30: (630, 630)}


@dataclass(frozen=True)
class Sample:
    t: float
    order: tuple
    active: int
    delivered: int | None = None
    fuse: int | None = None


def _progress(section, order, active, stage):
    """交车时计数先增加，引爆后才推进目标。附加字段缺失不影响顺序识别。"""
    fuse = section.offset(b"gv_explosionFuseTime")
    if (not fuse or fuse < active + 12
            or section.offset(b"gv_explosionFuse") != fuse - 4
            or section.offset(b"gv_facilitiesDestroyed") != fuse + 4
            or section.offset(b"gv_payloadTrucks") != fuse + 8):
        return None, None
    duration, count = unpack_from("<II", section.blob, section.start + fuse)
    if count not in (stage - 1, stage):
        return None, None
    initial = section.offset(b"gv_initialTimerLength")
    if (not initial or initial + 8 > order - 8
            or section.offset(b"gv_timeAddedByObjectiveProgress") != initial - 4
            or section.offset(b"gv_enemyGroup") != initial + 4):
        return count, None
    extra, limit = unpack_from("<II", section.blob, section.start + initial - 4)
    if (duration | limit | extra) % 4096:
        return count, None
    seconds = duration // 4096
    if _LIMITS.get(seconds) == (limit // 4096, extra // 4096):
        return count, seconds
    return count, None


def sample(blob, t):
    if not blob or blob.find(b"gv_missionObjectiveOrder") < 0:
        return
    section = route_script.locate(blob, b"gt_Init05bTargetLocations_Func",
                                  b"gt_AIAttackWaveSequence_Func")
    if not section or not route_script.game_time_matches(blob, t):
        return
    order = section.offset(b"gv_missionObjectiveOrder")
    active = section.offset(b"gv_objectiveActive")
    if (not order or not active or order < 8 or active + 8 > section.size
            or order + 28 > active
            or section.offset(b"gv_missionObjectiveOrder_BranchThird") != order - 8
            or section.offset(b"gv_missionObjectiveOrder_BranchFirst") != order - 4
            or section.offset(b"gv_primaryObjectiveTarget") != order + 24
            or section.offset(b"gv_objectiveActiveCounter") != active + 4):
        return
    third, first, zero, *path = unpack_from("<8I", blob, section.start + order - 8)
    stage, count = unpack_from("<II", blob, section.start + active)
    if zero or stage != count or not 1 <= stage <= 4 or first not in (1, 2) or third not in (1, 2):
        return
    # 两次独立抽签要与完整任务序列一致。每一对都是原序或对调。
    expected = (1, 1 + first, 4 - first, 3 + third, 6 - third)
    if tuple(path) == expected:
        return Sample(t, expected, stage, *_progress(section, order, active, stage))


def _origin(s, timer):
    # 游戏用“当前目标 + 1”取出生点。order 去掉第 0 项后正好取 active。
    current = _ORIGIN[s.order[s.active]]
    if s.active == 4 or s.delivered is None or timer == s.t:
        return current
    following = _ORIGIN[s.order[s.active + 1]]
    ahead = timer - s.t
    # 第一处引爆后另等 3 秒才切换目标，其余立即切换。
    wait = 3 if s.active == 1 else 0
    if s.delivered == s.active:
        if ahead > (s.fuse or 30) + wait:
            return following
    elif ahead < (s.fuse or 24) + wait:
        return current
    # 看不到交车的精确时间，或上一帧之后仍来得及交车并引爆。
    return current + "或" + following


class Tracker:
    def __init__(self):
        self.selection = Selection()
        self.last = None
        self.retry = None
        self.predicted = {}
        self.skipped = {}
        self.low = False

    def observe(self, s):
        if (not isinstance(s, Sample) or type(s.t) not in (int, float) or not 0 < s.t < 86400
                or type(s.active) is not int or not 1 <= s.active <= 4
                or type(s.order) is not tuple or len(s.order) != 5 or s.order[0] != 1
                or any(type(k) is not int for k in s.order)
                or set(s.order[1:3]) != {2, 3} or set(s.order[3:]) != {4, 5}
                or (s.fuse is not None and (type(s.fuse) is not int or s.fuse not in _LIMITS))
                or (s.delivered is not None and (type(s.delivered) is not int
                    or s.delivered not in (s.active - 1, s.active)))):
            return
        old = self.last
        if s.t <= self.selection.t or (self.retry and s.t <= self.retry.t):
            return
        # 旧帧可直接忽略。若时间向前、任务倒退，先撤下预测，再等第二帧确认。
        # 否则一帧误读成终局，就会一直挡住本局其余三段的正确读数。
        if old and (s.active < old.active or (
                s.active == old.active and s.delivered is not None
                and old.delivered is not None and s.delivered < old.delivered)):
            prior = self.retry
            if (not prior or s.t - prior.t > _FRESH or prior.order != s.order
                    or prior.active != s.active):
                self.retry = s
                return
            old = prior
            self.selection = Selection()
        self.retry = None
        if self.selection.accept(s.order, s.t):
            # 低难还须两份独立、连续且一致的计时组合，不能仅凭某一位跳波。
            self.low = bool(old and old.order == s.order and s.t - old.t <= _FRESH
                            and old.fuse == s.fuse and s.fuse in (27, 29, 30)
                            and old.delivered is not None and s.delivered is not None)
            self.last = s

    def align(self, schedule, now):
        """按最新任务进度更新临近一波。过期即撤回，绝不用刚打完的目标回填历史。"""
        s = self.last
        fresh = (s and not self.retry and not self.selection.candidate and type(now) in (int, float)
                 and 0 <= now - s.t <= _FRESH)
        rows = []
        for e in schedule.get("events", ()):
            base = e.get("base", e["t"])
            if not e.get("wave") or base not in _WAVES:
                rows.append(e)
                continue
            timer, due = e["t"], e["t"] + _SPAWN
            row = dict(e, base=base, t=due)
            if type(now) in (int, float) and 0 <= now < 86400:
                can_update = now <= timer or (now < due and fresh and s.t == timer)
                if can_update and base in _LOW_SKIP:
                    if fresh and self.low and 0 <= timer - s.t <= _FRESH:
                        self.skipped[base] = due
                    else:
                        self.skipped.pop(base, None)
                    if fresh and self.low:
                        continue
                if self.skipped.get(base) == due:
                    continue
                # 发令到生成之间目标可能改变。只认发令当时及之前的证据。
                if can_update:
                    if fresh and 0 <= timer - s.t <= _FRESH:
                        self.predicted[base] = (due, _origin(s, timer))
                    else:
                        self.predicted.pop(base, None)
                saved = self.predicted.get(base)
                if saved and saved[0] == due:
                    row.update(label="红点-" + saved[1] + "（估）", route_estimate=True)
            rows.append(row)
        return dict(schedule, events=sorted(rows, key=lambda row: row["t"]))
