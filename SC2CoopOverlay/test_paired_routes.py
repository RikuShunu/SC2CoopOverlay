"""两张空投图的时间、证据范围和失效保护。结构均为人工合成，不加载个人文件。"""

from copy import deepcopy
from pathlib import Path
import json
import struct

from paired_routes import PARTS, SCYTHE, Tracker, sample
from wave_radar import bearings
from waveclock import lane

INIT = (b"gt_Init01LoadData_Func", b"gt_Init02Players_Func", b"gt_Init03LoadingComplete_Func")
P = (b"gt_AttackWave03ExpansionAttack1_Func", b"gt_AttackWave05ExpansionAttack2_Func")
S = (b"gt_AttackWave04BaseAttack_Func", b"gt_AttackWave03ExpoAttack_Func")
FLAG = b"gv_attackWave02_AttackP1"


def variable(key, offset):
    return struct.pack("<BH", 1, len(key)) + key + struct.pack("<II", offset, 2)


def fake(tags, flag=0, direction=0, bosses=0, *, fields=True, overlap=False, width=1):
    section = bytearray(48)
    struct.pack_into("<IB", section, 12, direction, flag)
    struct.pack_into("<I", section, 16 + width, 0x123456)
    struct.pack_into("<I", section, 28, bosses)
    for tag in INIT + tags:
        at = len(section)
        section += tag + b"\0" + struct.pack("<II", at, 1)
    table = variable(FLAG, 16)
    if fields:
        if P[0] in tags:
            table += variable(b"gv_attackWaveDirection", 16 if overlap else 12)
            table += variable(b"gv_bossesSlain", 28)
            table += variable(b"gv_objectiveGatherArchangelParts", 16 + width)
        else:
            table += variable(b"gv_victoryStat_UnitsLostToSliver", 16 + width)
    return table + struct.pack("<I", len(section)) + section


def read_checks():
    for tags, first in ((P, 227), (S, 170)):
        good = fake(tags, 1)
        assert sample(good, first).second_p1 == 1
        assert sample(fake(tags, 0), first).second_p1 == 0
        padded = fake(tags, 1, width=4)
        assert sample(padded, first).second_p1 == 1
        padding = padded.index(struct.pack("<I", 0x123456)) - 1
        dirty = padded[:padding] + b"\x01" + padded[padding + 1:]
        for t in (first-0.01, -1, float("nan"), float("inf"), None, True):
            assert sample(good, t) is None
        for invalid in (good[:-1], good+good, good+variable(FLAG, 16), fake(tags, 2),
                        dirty, fake(tags, width=2), fake(tags, fields=False),
                        fake(tags[:1]), fake(tags[1:]), fake(P+S),
                        good.replace(INIT[0], b"?"*len(INIT[0]))):
            assert sample(invalid, first) is None
    assert sample(fake(P, 1, 2, 0), 360).direction == 2
    assert sample(fake(P, 1, 1, 1), 590).direction == 1
    for invalid in (fake(P, fields=False), fake(P, overlap=True), fake(P, 0, 1, 0),
                    fake(P, 0, 2, 1), fake(P, 1, 1, 2), fake(P, 1, 0, 3)):
        assert sample(invalid, 330) is None
    # 机会渺茫同名触发器不够定位，净网的 point 也不能当作 bool。
    assert sample(fake(S[1:]), 300) is None
    assert sample(fake((b"gt_AttackWave03MainBaseAttack_Func",)), 300) is None
    assert sample(fake(S), 422) is None


def timing(schedules):
    tr = Tracker()
    for name, raw in ((PARTS, (225,390,600,846,1032,1200,1440,1620,1800)),
                      (SCYTHE, (168,420,540,750,960,1140,1320,1440,1560))):
        for shift in (0, -12, 25):
            table = deepcopy(schedules[name])
            for e in table["events"]:
                e["base"] = e["t"]
                e["t"] += shift
            reminder = dict(wave=False, base=raw[0], t=raw[0]+shift+1)
            table["events"].append(reminder)
            old = deepcopy(table)
            for manual in (False, True):
                out = tr.align(name, table, 120, manual=manual)["events"]
                assert out[0] == reminder
                assert [e["base"] for e in out[1:]] == list(raw)
                assert [e["t"] for e in out[1:]] == [t+shift+2 for t in raw]
                assert table == old
    for name, table in schedules.items():
        if name not in (PARTS, SCYTHE):
            assert tr.align(name, table, 205) is table
    # 净网前两处相反，但目前无法从已核实信号中读取 point 指向的出生点。
    first,second,third = schedules["净网行动"]["events"]
    for e in (first, second):
        assert set(bearings(lane(e))) == {("左上",True,False),("右",True,False)}
    assert second["window"][0]<=586 and second["window"][1]>=638
    assert third["window"][0]<=963 and third["window"][1]>=1092


def route_checks(schedules):
    def wave(n, t, manual=False):
        return tr.align(name, schedules[name], t, manual=manual)["events"][n-1]

    def see(t, flag, direction=0, bosses=0):
        tr.observe(name, sample(fake(P if name==PARTS else S,flag,direction,bosses), t))

    for name, sides in ((SCYTHE, ("左", "上")), (PARTS, ("右", "上（估）"))):
        t = 410 if name == SCYTHE else 380
        for flag in (0, 1):
            tr = Tracker()
            see(145, flag)
            assert "或" in lane(wave(1,145)) and "或" in lane(wave(2,145))
            see(t, flag)
            assert "或" in lane(wave(2,t,True))
            assert lane(wave(2,t)) == sides[flag]
            assert bearings(lane(wave(2,t)))[0][0] == sides[flag][0]
            assert "estimated" not in wave(2,t)
            assert "或" in lane(wave(1,t))
            later = wave(2,t+12)
            see(t+30, 1-flag)
            assert wave(2,t+30) == later
        tr = Tracker()
        see(300,0)
        assert "或" in lane(wave(2,346))
        other = PARTS if name == SCYTHE else SCYTHE
        tr.observe(name, sample(fake(S if other==SCYTHE else P,1), t))
        assert "或" in lane(wave(2,t))
        see(t,0)
        assert lane(wave(2,t)) == sides[0]
        see(t-1,1)
        assert lane(wave(2,t)) == sides[0]
        see(t+1,1)
        assert "或" in lane(wave(2,t+1))
        see(t+2,1)
        assert lane(wave(2,t+2)) == sides[1]
        tr.observe(other,None)
        assert "或" in lane(wave(2,t+3))

    name, tr = PARTS, Tracker()
    see(360,1)
    assert lane(wave(2,360)) == "上（估）"
    see(390,1,2,0)
    assert lane(wave(2,390)) == "右（估）"
    see(570,1,2,0)
    assert lane(wave(3,570)) == "下（估）"
    assert "或" in lane(wave(4,570))
    see(600,1)
    assert "或" in lane(wave(3,600))
    see(609,1,1,1)
    assert "或" in lane(wave(3,609))
    see(830,1,1,1)
    assert lane(wave(4,830)) == "上（估）"
    see(1000,0,1,1)
    assert lane(wave(5,1000)) == "左（估）"
    see(1190,0,0,2)
    assert "或" in lane(wave(6,1190))
    # 两图均有 24:00 的原始触发时刻。切换时即使尚无新图关键帧也不能串线。
    name,tr = PARTS,Tracker()
    see(1430,0,1,1)
    assert lane(wave(7,1430)) == "上（估）"
    name = SCYTHE
    assert "或" in lane(wave(8,1444))
    name, tr = SCYTHE, Tracker()
    see(391,1)
    assert [lane(wave(i,391)) for i in (3,4)] == ["左","上"]
    assert all("或" in lane(wave(i,391)) for i in range(5,10))


def low_checks(schedules):
    # 时间以触发器为准，显示时再加运输机生成延迟。跳波不移动原有事件的标识。
    scythe = ((420, 540, 750, 960, 1320, 1440), (480, 600, 780, 1080, 1320, 1440))
    parts = (390, 600, 846, 1032, 1200, 1440, 1620, 1800)
    for name, (bases, times) in ((SCYTHE, scythe), (PARTS, (parts, parts))):
        for shift in (-30, 0, 21):
            table = deepcopy(schedules[name])
            for e in table["events"]:
                e.update(base=e["t"], t=e["t"]+shift)
            note = dict(wave=False, base=bases[0], t=472)
            table["events"].append(note)
            original = deepcopy(table)
            for manual in (True, False):
                for flag in (None, 0, 1):
                    tr = Tracker()
                    if flag is not None:
                        tr.observe(name, sample(fake(S if name == SCYTHE else P, flag), 370))
                        tr.align(name, table, 370)  # 旧版的第二波预测不得串到低难
                    out = tr.align(name, table, 370, manual=manual, low=True)["events"]
                    assert note in out and out == sorted(out, key=lambda row:row["t"])
                    waves = [row for row in out if row["wave"]]
                    assert [row["base"] for row in waves] == list(bases)
                    assert [row["t"] for row in waves] == [t + shift + 2 for t in times]
                    directions = [lane(row) for row in waves]
                    if name == SCYTHE:
                        assert directions == ["左", "左", "上", "上或左", "上或左", "上或左"]
                        assert [row["meta"] for row in waves] == ["T2","T3","T4","T5","T5","T6"]
                        assert all(len(bearings(label)) == 2 for label in directions[3:])
                    else:
                        assert directions[0] == "右" and all("或" in x for x in directions[1:])
                    assert table == original
            for unknown in (False, None, "低", 1):
                out = Tracker().align(name, table, 370, low=unknown)["events"]
                assert len(out) == len(table["events"]) and "或" in lane(out[0])

    # 聚铁低难仍保留后续任务锁。无锁或过期时不能把右侧首波外推下去。
    tr = Tracker()
    tr.observe(PARTS, sample(fake(P, 1, 2, 0), 570))
    for now, manual, expected in ((570, False, "下（估）"), (571, True, "左或下")):
        out = tr.align(PARTS, schedules[PARTS], now, manual=manual, low=True)["events"]
        assert lane(out[1]) == expected
    tr.observe(PARTS, sample(fake(P, 0), 590))
    assert lane(tr.align(PARTS, schedules[PARTS], 590, low=True)["events"][1]) == "左或下"


if __name__ == "__main__":
    tables = Path(__file__).resolve().parent / "data" / "schedules.json"
    schedules = json.loads(tables.read_text(encoding="utf8"))["maps"]
    read_checks()
    timing(schedules)
    route_checks(schedules)
    low_checks(schedules)
    print("双图常规 18 波与低难 14 波、双向证据、任务锁、校时与过期回退通过")
