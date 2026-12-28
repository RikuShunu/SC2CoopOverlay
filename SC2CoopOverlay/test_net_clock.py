"""净网护送进度的人工帧与时间窗回归，不读取对局或账号文件。"""

from copy import deepcopy
import json
from pathlib import Path
import struct

import net_clock as nc

_INIT = (b"gt_Init01LoadData_Func", b"gt_Init02Players_Func", b"gt_Init03LoadingComplete_Func")
_TAGS = (b"gt_AttackWave03MainBaseAttack_Func", b"gt_EscortHoldoutLock2_Func")
_FIELDS = (
    (b"gv_purifierGuardianPing", 8), (b"gv_purifierLockIndex", 12),
    (b"gv_purifierLockPtArray", 16), (b"gv_purifierArrivedAtLock", 52),
    (b"gv_barrageHitTimer", 57), (b"auto_gf_SendPurifierGuardian_lp_destination", 76),
    (b"auto_gf_SendPurifierGuardian_lp_lockNumber", 80),
)


def fake(t=540, index=2, sent=1, flags=b"\0\1\0\0\0", *, fields=_FIELDS, tags=_TAGS):
    tick = int(4096 * t)
    timer = struct.pack("<6I", 0x140001, 0, tick, 86400 * 4096, tick, 1)
    table = b"".join(struct.pack("<BH", 1, len(k)) + k + struct.pack("<II", n, 2)
                     for k, n in fields)
    buf = bytearray(100)
    struct.pack_into("<I", buf, 12, index)
    struct.pack_into("<I", buf, 80, sent)
    struct.pack_into("<5sI", buf, 52, flags, 0x345678)
    for k in _INIT + tags:
        buf += k + b"\0" + struct.pack("<II", len(buf), 1)
    return timer + table + struct.pack("<I", len(buf)) + buf


def layouts():
    good = fake()
    assert nc.sample(good, 540) == nc.Sample(540, 2, 1, 1)
    assert nc.sample(fake(601, 2, 2), 601) == nc.Sample(601, 2, 2, 1)
    assert nc.sample(fake(1110, 3, 3, b"\0\1\1\1\0"), 1110).arrived == 3
    for bad in (good + good, good[:-1], good[24:], good[:24] + good,
                fake(index=3), fake(index=7), fake(sent=3), fake(sent=0),
                fake(flags=b"\1\0\0\0\0"), fake(flags=b"\0\0\1\0\0"),
                fake(flags=b"\0\2\0\0\0"), fake(flags=b"\0\1\1\0\0"),
                fake(tags=_TAGS[:1]), fake(tags=_TAGS[1:]), fake(fields=_FIELDS*2)):
        assert nc.sample(bad, 540) is None
    for n, (key, off) in enumerate(_FIELDS):
        fields = _FIELDS[:n] + ((key, off+1),) + _FIELDS[n+1:]
        assert nc.sample(fake(fields=fields), 540) is None
    for t in (None, True, 0, -1, 539.9375, 540.001, 541, float("nan"), float("inf")):
        assert nc.sample(good, t) is None
    assert nc.sample(fake(390), 390) is None


def event(out, base):
    return next((e for e in out["events"] if e.get("wave") and e.get("base", e["t"]) == base), None)


def bounds(e):
    return tuple(x + e["t"] - e["base"] for x in e["window"])


def playback(table):
    # 只用模拟时刻测试前后两个终端。保持第 1 波、非波次、手调和原始数据。
    for shift in (-23, 0, 35):
        raw = deepcopy(table)
        for e in raw["events"]:
            e["base"] = e["t"]
            e["t"] += shift
        note = {"t": 610, "base": 606, "wave": False}
        raw["events"].append(note)
        old = deepcopy(raw)
        tr = nc.Tracker()
        assert tr.align(raw, 500) is raw
        tr.observe(nc.sample(fake(480, 1, 1), 480))
        assert tr.align(raw, 480) is raw
        tr.observe(nc.sample(fake(510), 510))
        for now in (510, 515, 525):
            out = tr.align(raw, now)
            second = event(out, 606)
            assert second["base"] == 606 and second["t"] == 585+shift
            assert bounds(second) == (568+shift, 614+shift)
            assert second["estimate_only"] and second["estimated"]
            assert "或" in second["label"] and "T3" in second["meta"]
            assert event(out, 228) == raw["events"][0] and note in out["events"]
            assert raw == old
        tr.observe(nc.Sample(540, 2, 1, 1))
        tr.observe(nc.Sample(570, 2, 2, 1))
        out = tr.align(raw, 570)
        assert bounds(event(out, 606)) == (568+shift, 600+shift)
        tr.observe(nc.Sample(600, 2, 2, 1))
        tr.observe(nc.Sample(630, 2, 2, 2))
        assert event(tr.align(raw, 630), 606) is None
        assert event(tr.align(raw, 630), 1038) == raw["events"][2]
        tr.observe(nc.Sample(825, 2, 2, 2))
        assert tr.align(raw, 825) is raw
        tr.observe(nc.Sample(855, 3, 2, 2))
        out = tr.align(raw, 855)
        third = event(out, 1038)
        assert third["t"] == 975+shift
        assert bounds(third) == (954+shift, 1046+shift)
        assert third["estimate_only"] and "右上" in third["label"]
        assert event(out, 606) is None
        tr.observe(nc.Sample(885, 3, 2, 2))
        tr.observe(nc.Sample(915, 3, 3, 2))
        tr.observe(nc.Sample(945, 3, 3, 2))
        tr.observe(nc.Sample(975, 3, 3, 2))
        tr.observe(nc.Sample(1005, 3, 3, 3))
        assert event(tr.align(raw, 1005), 1038) is None
        assert raw == old


def guards(table):
    tr = nc.Tracker()
    tr.observe(nc.Sample(540, 1, 1, 1))
    tr.observe(nc.Sample(570, 1, 1, 1))
    for now in (570, 597, 606, 615):
        out = tr.align(table, now)
        assert event(out, 606) is None and event(out, 1038) is None
        assert "等待" in out["advisory"][0]
    for now in (569, 616, False, None, float("inf"), float("nan")):
        assert tr.align(table, now) is table
    tr.observe(nc.Sample(600, 2, 1, 1))
    assert event(tr.align(table, 600), 606)["t"] == 675
    tr.observe(nc.Sample(599, 1, 1, 1))
    assert event(tr.align(table, 600), 606)["t"] == 675
    tr.observe(None)
    assert tr.align(table, 600) is table
    # 迟加入可以判断是否已过本段，不能把一帧时间当作完成时刻。
    tr.observe(nc.Sample(615, 2, 2, 1))
    tr.observe(nc.Sample(645, 2, 2, 1))
    assert event(tr.align(table, 645), 606) == event(table, 606)
    tr.observe(nc.Sample(675, 2, 2, 2))
    assert not event(tr.align(table, 675), 606)
    tr.observe(nc.Sample(705, 2, 2, 1))
    assert tr.align(table, 705) is table
    for new in (nc.Sample(900, 3, 3, 2), nc.Sample(900, 4, 3, 3),
                nc.Sample(900, 3, 2, True), nc.Sample(900, 3, 2, 1)):
        tr = nc.Tracker()
        tr.observe(nc.Sample(870, 2, 2, 2))
        tr.observe(new)
        assert tr.align(table, 900) is table
    tr = nc.Tracker()
    tr.observe(nc.Sample(930, 2, 2, 2))
    tr.observe(nc.Sample(960, 2, 2, 2))
    assert "第 3 段" in tr.align(table, 960)["advisory"][1]
    tr.observe(nc.Sample(960, 3, 2, 2))
    assert tr.align(table, 960) is table
    # 观测到的最晚完成时刻已过 90 秒，却仍未下达移动指令。
    tr.observe(nc.Sample(990, 2, 2, 2))
    for t in (1020, 1050, 1080, 1110):
        tr.observe(nc.Sample(t, 3, 2, 2))
    assert tr.align(table, 1110) is table


if __name__ == "__main__":
    path = Path(__file__).resolve().parent / "data" / "schedules.json"
    table = json.loads(path.read_text(encoding="utf8"))["maps"][nc.MAP]
    layouts()
    playback(table)
    guards(table)
    print("净网护送阶段、任务切换、预计窗、过期与异常回退通过")
