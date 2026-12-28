"""死亡摇篮的四种任务顺序、交车边界、难度和时钟。只用合成帧。"""

from copy import deepcopy
import json
from pathlib import Path
import struct

from cradle_clock import MAP, Sample, Tracker, sample
from waveclock import lane
from wave_radar import bearings

_INIT = (b"gt_Init01LoadData_Func", b"gt_Init02Players_Func", b"gt_Init03LoadingComplete_Func")
_TAGS = (b"gt_Init05bTargetLocations_Func", b"gt_AIAttackWaveSequence_Func")
_REQUIRED = (
    (b"gv_missionObjectiveOrder_BranchThird", 56), (b"gv_missionObjectiveOrder_BranchFirst", 60),
    (b"gv_missionObjectiveOrder", 64), (b"gv_primaryObjectiveTarget", 88),
    (b"gv_objectiveActive", 712), (b"gv_objectiveActiveCounter", 716),
)
_PROGRESS = (
    (b"gv_explosionFuse", 768), (b"gv_explosionFuseTime", 772),
    (b"gv_facilitiesDestroyed", 776), (b"gv_payloadTrucks", 780),
)
_LIMITS = (
    (b"gv_timeAddedByObjectiveProgress", 8), (b"gv_initialTimerLength", 12),
    (b"gv_enemyGroup", 16),
)
_ALL = _REQUIRED + _PROGRESS + _LIMITS
_NORMAL = (1, 2, 3, 4, 5)
_OTHER = (1, 3, 2, 5, 4)
_BASES = (240, 360, 540, 720, 900, 1080, 1260, 1500, 1740, 1980)


def fake(t=210, order=_NORMAL, active=1, *, fields=_ALL, tags=_TAGS, counter=None,
         delivered=None, profile=(24, 450, 450), branch=None, zero=0, extra_ticks=0):
    tick = int(4096*t)
    clock = struct.pack("<6I", 0x140001, 0, tick, 86400*4096, tick, 1)
    table = b"".join(struct.pack("<BH", 1, len(k)) + k + struct.pack("<II", n, 2)
                     for k, n in fields)
    area = bytearray(816)
    first, third = branch or (order[1]-1, order[3]-3)
    struct.pack_into("<8I", area, 56, third, first, zero, *order)
    struct.pack_into("<II", area, 712, active, active if counter is None else counter)
    fuse, initial, addition = profile
    struct.pack_into("<II", area, 8, addition*4096, initial*4096 + extra_ticks)
    struct.pack_into("<II", area, 772, fuse*4096, max(0, active-1) if delivered is None else delivered)
    for tag in _INIT + tags:
        area += tag + b"\0" + struct.pack("<II", len(area), 1)
    return clock + table + struct.pack("<I", len(area)) + area


def events(tr, now, raw):
    return {e["base"]: e for e in tr.align(raw, now)["events"] if e.get("wave")}


def layouts(raw):
    # 所有顺序及阶段。脚本中的 active 是任务序号，不能拿它直接当四角设施 ID。
    for order, path in ((_NORMAL, ("左上", "右上", "左下", "右下")),
                        ((1, 2, 3, 5, 4), ("左上", "右上", "右下", "左下")),
                        ((1, 3, 2, 4, 5), ("右上", "左上", "左下", "右下")),
                        (_OTHER, ("右上", "左上", "右下", "左下"))):
        for active, direction in enumerate(path, start=1):
            tr = Tracker()
            reading = sample(fake(230, order, active), 230)
            assert reading == Sample(230, order, active, active-1, 24)
            tr.observe(reading)
            e = events(tr, 231, raw)[240]
            assert lane(e) == direction+"（估）" and e["route_estimate"]
            assert e["t"] == 242 and e["meta"] == "T1"
    good = fake()
    assert sample(fake(fields=_REQUIRED), 210) == Sample(210, _NORMAL, 1)
    for bad in (good[:-1], good + good, good[24:], good[:24] + good, fake(tags=_TAGS[:1]),
                fake(tags=_TAGS[1:]), fake(active=0), fake(active=5), fake(counter=2),
                fake(zero=1), fake(branch=(1, 2)), fake(order=(1, 2, 2, 4, 5)),
                fake(fields=_ALL + _REQUIRED)):
        assert sample(bad, 210) is None
    for i, (k, off) in enumerate(_REQUIRED):
        fields = _ALL[:i] + ((k, off+1),) + _ALL[i+1:]
        assert sample(fake(fields=fields), 210) is None
    for t in (None, True, 0, -1, 209.9375, 210.0625, 210.03, float("nan"), float("inf")):
        assert sample(good, t) is None


def advance(raw):
    def guess(t, active, delivered, fuse=24):
        tr = Tracker()
        tr.observe(Sample(t, _NORMAL, active, delivered, fuse))
        return lane(events(tr, t, raw)[240])

    # 首座额外 3 秒，临界同秒不能假设送达事件和进攻定时器的执行顺序。
    assert guess(210, 1, 1) == "右上（估）"
    assert guess(213, 1, 1) == "左上或右上（估）"
    assert guess(214, 1, 0) == "左上（估）"
    assert guess(210, 1, 0) == "左上或右上（估）"
    assert guess(210, 1, 1, 28) == "左上或右上（估）"
    assert guess(210, 1, 1, None) == "左上或右上（估）"
    assert guess(210, 2, 2) == "左下（估）"
    assert guess(210, 3, 3) == "右下（估）"
    assert guess(240, 3, 3) == "左下（估）"
    assert guess(210, 4, 4) == "右下（估）"
    assert bearings(guess(229, 2, 2)) == (("右上", True, False), ("左下", True, False))

    tr = Tracker()
    tr.observe(Sample(205, _NORMAL, 1))
    assert lane(events(tr, 210, raw)[240]) == "左上（估）"
    tr.observe(Sample(224, _NORMAL, 2))
    assert lane(events(tr, 225, raw)[240]) == "右上（估）"
    tr.observe(Sample(241, _NORMAL, 3))
    # 目标在决定来向后切换，不能回填到本波。
    assert lane(events(tr, 241, raw)[240]) == "右上（估）"
    assert lane(events(tr, 244, raw)[240]) == "右上（估）"
    tr.observe(Sample(330, _NORMAL, 3))
    assert lane(events(tr, 330, raw)[360]) == "左下（估）"


def difficulty(raw):
    for profile in ((24,450,450), (26,480,510), (27,540,540), (28,510,570),
                    (29,570,600), (30,630,630)):
        tr = Tracker()
        for t in (180, 210):
            s = sample(fake(t, profile=profile), t)
            assert s.fuse == profile[0]
            tr.observe(s)
            skip = t == 210 and profile[0] in (27,29,30)
            assert set(events(tr, t, raw)) == set(_BASES) - ({240, 540, 900} if skip else set())
        assert (240 not in events(tr, 242, raw)) == skip
        # 过期后不删除尚未到来的波次。被识别为跳过的历史波不复活。
        assert 540 in events(tr, 270, raw)
        assert (240 not in events(tr, 270, raw)) == skip
    low = (29, 570, 600)
    tr = Tracker()
    for t, profile in ((180, low), (210, (30,630,630)), (225, (24,450,450))):
        tr.observe(sample(fake(t, profile=profile), t))
        assert set(events(tr, t, raw)) == set(_BASES)
    # 单一数值、缺失字段、半个定点数和阶段不符均不足以跳过一波。
    cases = [dict(profile=(29, 450, 450)), dict(profile=low, extra_ticks=1),
             dict(profile=low, delivered=3), dict(profile=low, fields=_REQUIRED)]
    for i in range(len(_REQUIRED), len(_ALL)):
        k, off = _ALL[i]
        cases.append(dict(profile=low, fields=_ALL[:i] + ((k, off+1),) + _ALL[i+1:]))
    for kw in cases:
        tr = Tracker()
        for t in (180, 210):
            s = sample(fake(t, **kw), t)
            assert s is not None and s.fuse is None
            tr.observe(s)
        assert set(events(tr, 210, raw)) == set(_BASES)


def guards(raw):
    tr = Tracker()
    for invalid in (None, Sample(220, (1,), 2), Sample(220, _NORMAL, 0),
                    Sample(220, _NORMAL, True), Sample(220, _NORMAL, 2, 3),
                    Sample(220, _NORMAL, 2, 1, 99), Sample(float("nan"), _NORMAL, 2)):
        tr.observe(invalid)
    assert lane(events(tr, 220, raw)[240]) == "红点"
    tr.observe(Sample(199, _NORMAL, 1))
    assert lane(events(tr, 226, raw)[240]) == "红点"
    tr.observe(Sample(201, _NORMAL, 1))
    assert lane(events(tr, 200, raw)[240]) == "红点"
    assert lane(events(tr, 226, raw)[240]) == "左上（估）"
    tr.observe(Sample(200, _OTHER, 2))
    assert lane(events(tr, 226, raw)[240]) == "左上（估）"
    tr.observe(Sample(227, _OTHER, 1))
    assert lane(events(tr, 227, raw)[240]) == "红点"
    tr.observe(Sample(228, _OTHER, 1))
    assert lane(events(tr, 228, raw)[240]) == "右上（估）"
    for now in (None, True, -1, float("nan"), float("inf")):
        assert lane(events(tr, now, raw)[240]) == "红点"

    # 向前走的时间与倒退的任务序号有冲突，不能沿用错误终局，也不能一帧翻向。
    tr = Tracker()
    tr.observe(Sample(205, _NORMAL, 4))
    assert lane(events(tr, 205, raw)[240]) == "右下（估）"
    tr.observe(Sample(212, _NORMAL, 1))
    tr.observe(Sample(211, _NORMAL, 4))
    assert lane(events(tr, 214, raw)[240]) == "红点"
    tr.observe(Sample(222, _NORMAL, 1))
    assert lane(events(tr, 225, raw)[240]) == "左上（估）"
    tr.observe(Sample(227, _NORMAL, 1, 1, 24))
    tr.observe(Sample(228, _NORMAL, 1, 0, 24))
    assert lane(events(tr, 228, raw)[240]) == "红点"
    tr.observe(Sample(229, _NORMAL, 1, 1, 24))
    assert "或" in lane(events(tr, 229, raw)[240])

    # 无同步、手选、手调均保留校时。非主力波、其他事件及输入表不变。
    for shift in (-20, 0, 15):
        table = deepcopy(raw)
        for row in table["events"]:
            row.update(base=row["t"], t=row["t"]+shift)
        table["events"].extend([dict(wave=False, t=240, base=240), dict(wave=True, t=337, base=337)])
        old = deepcopy(table)
        result = Tracker().align(table, 220)["events"]
        assert [e["t"] for e in result if e["wave"] and e["base"] in _BASES] == [
            base+shift+2 for base in _BASES]
        assert table == old and table["events"][-1] in result and table["events"][-2] in result


if __name__ == "__main__":
    path = Path(__file__).resolve().parent / "data" / "schedules.json"
    table = json.loads(path.read_text(encoding="utf8"))["maps"][MAP]
    layouts(table)
    advance(table)
    difficulty(table)
    guards(table)
    print("死亡摇篮四序十波、点火与候选、难度复核、时钟与乱序保护通过")
