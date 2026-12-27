"""泰凯斯纯离线回归。故意让队友的进度、冷却和本人不同。"""

from dataclasses import replace
from struct import pack, pack_into

import probe
import tychus as ty
from test_primal_pack import zone


def record(left, period, flags=0, key=ty.ODIN):
    return (
        pack("<BH", 1, len(key))
        + key
        + pack("<iII", round(left * 65536), round(period * 65536), flags)
    )


def pair(slot, payload):
    me = zone(payload)
    ally = zone(record(0, 600))
    return ally + me if slot else me + ally


def table(slot, p, mastery=30):
    def row(n, other=0):
        return [
            (n if i == slot else other if i == 1 - slot else 0, 0, 0) for i in range(4)
        ]

    entries = {
        "PlayerCommander": row(1, 1),
        "TychusCommander": row(1),
        "TychusHeroCount": row(3),
        ty.BUTTON: row(0, 1),
        ty.MASTERY: row(mastery),
    }
    if p:
        entries[ty.PRESTIGES[p - 1]] = row(1)
    if p == 3:
        entries[ty.P3_MASTERY] = row(mastery)
    return {
        "entry": entries,
        "unit": {
            "CoopCasterTychus": row(1),
            "TychusCoop": row(1),
            "TychusHERC": row(1),
            "TychusMedic": row(0, 1),
            "TychusWarhound": row(1),
            "TychusWarhoundAutoTurret": row(5),
            "TychusOdin": row(0),
            ty.PLATFORM: row(3),
        },
    }


def binary(d):
    result = b""
    for table, stride in (("unit", 1433), ("entry", 313)):
        result += bytes(72)
        for name, rows in d[table].items():
            raw = bytearray(stride - 4)
            raw[-309] = 1
            raw[-113:-105] = pack("<4H", *(x[0] for x in rows))
            raw[-3:] = pack("<BH", 1, len(name))
            result += bytes(raw) + name.encode() + b"hB00"
    return result


def matrix():
    for slot in (0, 1):
        for p in range(4):
            d = table(slot, p)
            b = binary(d) + pair(slot, record(1.4375, 600))
            invalid = set()
            data = probe.records(b, invalid=invalid)
            sample = ty.measure(b, data, slot, p, invalid)
            assert sample.p == p and sample.odin == 1.4375
            assert sample.platforms == 3 and sample.ready is sample.transport is None
            assert sample.heroes == ("泰凯斯", "天狼星", "弹头哥")
            assert sample.button is (None if p == 3 else False)
            assert sample.active == (0 if p == 3 else None)
            assert ty.measure(b, data, 1 - slot, p) is None
            assert ty.measure(b, data, slot, (p + 1) % 4) is None
            assert ty.read(sample, p, 0, 1.4374).catch is False
            assert ty.read(sample, p, 0, 1.4375).catch is True
            assert ty.read(sample, p, 1.4375).odin == 0
            assert ty.read(sample, p, 45).odin == 0
            assert ty.read(sample, p, 45.01) == ty.View(p)
            assert ty.read(sample, (p + 1) % 4, 0) == ty.View((p + 1) % 4)
            assert ty.read(None, p, 0) == ty.View(p)
            for bad in (-1, float("inf"), float("nan"), False, "0", None):
                assert ty.read(sample, p, bad) == ty.View(p)
                assert ty.read(sample, p, 0, bad).catch is None
            assert ty.demo(p).p == p and ty.demo(p).ready == 2
            assert ty.read(ty.demo(p), p, 0).recruits == (5 if p == 2 else None)
            for points in range(31):
                # 1.6 的实际精度为 1/4096，不按整数秒四舍五入。
                period = (
                    216 - 4 * points + round(1.6 * 4096) * points / 4096
                    if p == 3
                    else 360 - 4 * points
                )
                d = table(slot, p, points)
                d["unit"]["TychusOdin"][slot] = (1, 0, 0)
                b = pair(slot, record(period - 12.25, period))
                s = ty.measure(b, d, slot, p)
                assert s.odin == period - 12.25
                assert s.active == (107.75 if p == 3 else None)
                view = ty.read(s, p, 11.25)
                assert view.active == (97 if p == 3 else None)
                d["unit"]["TychusOdin"][slot] = (0, 0, 0)
                s = ty.measure(b, d, slot, p)
                assert s.active == (0 if p == 3 else None)
                assert s.odin == period - 12.25


def conflict():
    for slot in (0, 1):
        d = table(slot, 3)
        period = 144.0029296875
        exact = record(9.5, period)
        b = pair(slot, exact)
        for bad in (None, True, False, -1, 0.0, 1.0, 4, "3"):
            assert ty.measure(b, d, bad, 3) is None
            assert ty.measure(b, d, slot, bad) is None
        for value in (None, {}, {"entry": {}, "unit": False}):
            assert ty.measure(b, value, slot, 3) is None
        for payload in (
            b"",
            exact * 2,
            record(1, 180),
            record(0, 0),
            record(9, period, 1),
            record(-1 / 16, period),
            record(-1, period),
            record(period + 0.1, period),
            record(1, 240),
            record(1, 144),
            record(-0.03, 600),
            record(1, 600, key=b"Abil/TychusCalldownOdin"),
        ):
            assert ty.measure(pair(slot, payload), d, slot, 3).odin is None
        assert (
            ty.measure(pair(slot, record(-0.0595703125, period)), d, slot, 3).odin == 0
        )
        assert ty.measure(b, d, slot, 3, {("entry", ty.MASTERY)}).odin is None
        assert ty.measure(b, d, slot, 3, {("entry", ty.PRESTIGES[0])}) is None
        assert ty.measure(b, d, slot, 3, {("entry", "TychusCommander")}) is None
        assert ty.measure(b, d, slot, 3, {("unit", "CoopCasterTychus")}) is None
        assert ty.measure(b, d, slot, 3, {("unit", "TychusOdin")}).odin is None
        assert ty.measure(b, d, slot, 3, {("unit", "TychusGhost")}).heroes is None
        assert ty.measure(b, d, slot, 3, {("unit", ty.PLATFORM)}).platforms is None
        d["entry"][ty.P3_MASTERY][slot] = (29, 0, 0)
        assert ty.measure(b, d, slot, 3).odin is None
        d["entry"][ty.PRESTIGES[0]] = d["entry"][ty.PRESTIGES[2]]
        assert ty.measure(b, d, slot, 3) is None
        d = table(slot, 2)
        d["entry"][ty.BUTTON][slot] = (0, 1, 10.5)
        assert ty.measure(b, d, slot, 2).button is False
        d["entry"][ty.BUTTON][slot] = (1, 0, 0)
        assert ty.measure(b, d, slot, 2).button is True
        assert ty.measure(b, d, slot, 2, {("entry", ty.BUTTON)}).button is None
        d["entry"].pop(ty.BUTTON)
        assert ty.measure(b, d, slot, 2).button is None
        d["unit"]["TychusHERC"][slot] = (0, 1, 12)
        d["entry"][ty.RECRUITMENT] = list(d["entry"]["TychusHeroCount"])
        dead = ty.measure(b, d, slot, 2)
        assert dead.heroes == ("泰凯斯", "天狼星") and dead.recruits == 3
        assert ty.read(dead, 2, 30).recruits == 3
        assert ty.read(dead, 2, 46).recruits is None
        for name in (ty.RECRUITMENT, "TychusHeroCount"):
            assert ty.measure(b, d, slot, 2, {("entry", name)}).recruits is None
        # 招募瞬间 HeroCount 可能早一个游戏帧，不以上次的独狼数字替代。
        d["entry"]["TychusHeroCount"][slot] = (4, 0, 0)
        assert ty.measure(b, d, slot, 2).recruits is None
        d["entry"][ty.RECRUITMENT][slot] = (4, 0, 0)
        assert ty.measure(b, d, slot, 2).recruits == 4
        for uid in ty.HEROES:
            d["unit"][uid] = d["unit"]["TychusCoop"]
        assert ty.measure(b, d, slot, 2).heroes is None
        d["unit"]["CoopCasterTychus"][1 - slot] = (1, 0, 0)
        assert ty.measure(b, d, slot, 2) is None


def panel(slot, charges=3, count=3, broken=False):
    # 合成脚本和具备双重归属的单位技能区。不是游戏文件摘录。
    fields = {
        b"libCOMI_gv_cM_Fenix_ChampionAvengingProtocolBuffStackMaxCount": 40,
        ty._PANEL + b"MedivacCurrentCharges": 512,
        **{ty._PANEL + k: 512 + v for k, v in ty._NEIGHBORS.items()},
    }
    declarations = b"".join(
        pack("<BH", 1, len(k)) + k + pack("<II", v, 2) for k, v in fields.items()
    )
    script = bytearray(620)
    script[40:68] = pack("<7I", *([20] * 7))
    pack_into("<6I", script, 512 - 208, 1, 2, 3, 0, 0, 0)
    pack_into("<12I", script, 512 - 148, 8, 15, 22, 29, 36, 0, 9, 16, 23, 30, 37, 0)
    pack_into("<IIB", script, 508, 3, charges, 0)
    if broken:
        script[512 - 124] = 0
    clocks = bytearray()
    for j in range(count):
        h = bytearray(36)
        h[0] = j + 1
        h[10] = h[21] = slot + 1
        clocks += h + record(0, 0, key=ty.TRANSPORT)
    return declarations + pack("<I", len(script)) + script + clocks


def medivac():
    for slot in (0, 1):
        d = table(slot, 2)
        b = pair(slot, record(300, 600))
        full = b + panel(slot)
        s = ty.measure(full, d, slot, 2)
        assert s.ready == s.platforms == 3 and s.transport is None
        # 合成一次消耗。次数仅取面板原值，个人精通必须吻合，恢复时间仍等实帧核验。
        d["entry"]["MasteryTychusMedivacBuff"] = list(d["entry"][ty.MASTERY])
        used = (
            b + panel(slot, charges=2)[:-12] + pack("<III", 30 * 65536, 75 * 65536, 0)
        )
        s = ty.measure(used, d, slot, 2)
        assert s.ready == 2 and s.transport is None
        d["entry"]["MasteryTychusMedivacBuff"][slot] = (29, 0, 0)
        assert ty.measure(used, d, slot, 2).ready is None
        for other in (
            panel(1 - slot),
            panel(slot, count=2),
            panel(slot, charges=4),
            panel(slot, charges=1),
            panel(slot, broken=True),
            panel(slot) * 2,
            b"",
        ):
            sample = ty.measure(b + other, d, slot, 2)
            assert sample.ready is None and sample.platforms == 3
        d["unit"][ty.PLATFORM][slot] = (0, 3, 1.3125)
        assert ty.measure(full, d, slot, 2).ready is None
        s = ty.measure(b + panel(slot, charges=0), d, slot, 2)
        assert s.ready == s.platforms == 0
        assert ty.read(s, 2, 46).ready is None
        assert ty.read(replace(s, odin=None), 2, 0, 1).catch is None


def recruitment():
    for slot in (0, 1):
        b = pair(slot, record(80, 240))
        d = table(slot, 2)
        d["entry"][ty.RECRUITMENT] = list(d["entry"]["TychusHeroCount"])
        for uid in ty.HEROES:
            d["unit"][uid] = [(0, 0, 0)] * 4
        for n, uid in enumerate(ty.HEROES, 1):
            if n > 5:
                break
            d["unit"][uid][slot] = (1, 0, 0)
            for key in (ty.RECRUITMENT, "TychusHeroCount"):
                d["entry"][key][slot] = (n, 0, 0)
            s = ty.measure(b, d, slot, 2)
            assert s.recruits == n == len(s.heroes)
            assert ty.read(s, 2, 0).recruits == n
        for key in (ty.RECRUITMENT, "TychusHeroCount"):
            d["entry"][key][slot] = (6, 0, 0)
        assert ty.measure(b, d, slot, 2).recruits is None


if __name__ == "__main__":
    matrix()
    conflict()
    medivac()
    recruitment()
    print("泰凯斯双槽、四威望、31 档精通、驻场和独立面板校验通过。")
