"""离线双人关键帧和真实 Tk 挂件回归。不访问网络、游戏或个人账户。"""

from dataclasses import replace
from struct import pack, pack_into
from types import SimpleNamespace as Event
import ctypes
import engine
import hierarch
import live
import main
import petview
import recall
import vorazun as v
from tests071 import row
from test_spear import cd, obj
from test_zhcn import choose
from test_hierarch import labels, tick


def individual(index, slot, typ, wait, broken=False):
    owner = slot + 1
    unit = bytearray(920)
    tag = ((index + 1) << 18) | 1
    link = (index + 51) << 18 | 2
    pack_into("<I", unit, 0, tag)
    unit[8:14] = pack("<HB", typ, owner) * 2
    unit[63:65] = bytes((owner, owner))
    if not wait:
        return bytes(unit)
    status = bytearray(159)
    pack_into("<I", status, 0, link)
    if not broken:
        pack_into("<I", unit, 649, link)
    status[8:10] = status[45:47] = pack("<H", 3312)
    status[47] = status[56] = owner
    status[76] = 1
    pack_into("<I", status, 68, 240 << 16)
    pack_into("<I", status, 77, tag)
    pack_into("<I", status, 85, int(wait * 65536))
    status[105:107] = bytes((owner, owner))
    return bytes(status + unit)


def frame(tables, slot, p, t=720, broken=False, missing=False, dupe=False):
    def own(a, b=0):
        return (a, b, 0, 0) if not slot else (b, a, 0, 0)

    u = {
        "SoACasterVorazun": 1,
        "Nexus": 1,
        "Probe": 32,
        "DarkPylon": 2,
        "CorsairMP": 10,
        "DarkTemplarShakuras": 6,
        "VorazunShadowGuard": 4,
        # 两个连续表的交界行会被 probe 隔离。让被测卫队落在完整单位区。
        "Pylon": 1,
    }
    e = {
        "PlayerCommander": own(1, 1),
        "VorazunCommander": own(1),
        "FenixCommander": own(0, 1),
        "MasteryVorazunStartingAndMaxSoAEnergy": own(30),
        "MasteryVorazunShadowGuardDuration": own(30),
        "ShadowGuardSpawnCount": own(1),
        "CorsairPermanentCloak": own(1),
        "SOARecallonDeath": own(1),
        "SOATimeFreeze": own(1),
        "SOATimeFreezeUpgrade": own(1),
    }
    if p:
        e["CommanderPrestigeVorazun" + live.PRESTIGE["Vorazun"][p - 1]] = own(1)
    blob = b"5-S2-1-9\0Vorazun\0" + bytes(28) + b"5-S2-1-6\0Fenix\0" + bytes(48)
    blob += b"".join(row(k, own(n), unit=True) for k, n in u.items())
    blob += b"".join(row(k, values) for k, values in e.items())
    blob += (
        obj(slot, 21, 10)
        + obj(1 - slot, 140, 105)
        + cd(1 - slot, 110, v.CLOCKS["guard"], 1, 180)
    )
    if dupe:
        blob += obj(slot, 50, 40)
    if not missing:
        blob += cd(slot, 11, v.CLOCKS["guard"], 115, 180)
        blob += cd(slot, 12, v.CLOCKS["target" if p == 3 else "main"], 31, 240)
        blob += cd(slot, 13, v.CLOCKS["pylon"], 8, 30 if p == 1 else 60)
    waits = {0: 18, 1: 17.5, 2: 107, 10: 56}
    for i in range(16):
        blob += individual(
            i, slot, 2797 if i < 10 else 2909, waits.get(i), broken and i == 1
        )
    blob += individual(19, 1 - slot, 2797, 35)
    return live.read_frame(blob, {"5-S2-1-9"}, tables, t)


def records(d):
    for slot in (0, 1):
        for p in range(4):
            f = frame(d, slot, p)
            s = f.eclipse
            assert f.prestige == p and s.p == p and s.maximum == 290 and s.energy == 21
            assert (s.ships, s.guard, s.stop, s.pylon) == (10, 115, 31, 8)
            assert s.strength == 4 and s.lifetime == (75 if p == 3 else 123)
            assert s.guard_known and s.on_map == 4
            assert (s.recall is not None) == (p == 1)
            tr = v.Tracker()
            tr.observe(f.t, s)
            a = tr.read(p, f.t, 34)
            assert a.skills[0].seconds == (8 if p == 1 else 15)
            assert (a.skills[1].seconds, a.skills[2].seconds) == (15, 115)
            assert a.skills[1].reason == "能" and a.skills[2].reason == "冷"
            assert (
                tr.read(p, f.t + 45).energy == 33
                and tr.read(p, f.t + 45.01).energy is None
            )
            assert tr.read((p + 1) % 4, f.t).energy is None
            assert tr.read(p, f.t - 1).recall is None
        for opt in ("missing", "dupe"):
            s = frame(d, slot, 1, **{opt: True}).eclipse
            assert s.energy is None and s.guard is None
        assert frame(d, slot, 1, broken=True).eclipse.recall.units is None
    print(
        "two players, 4 prestiges, energy gating, stale, wrong owner, duplicate, unknown OK"
    )


def clocks(d):
    s = frame(d, 0, 1).eclipse
    tr = v.Tracker()
    tr.observe(700, s)
    r = tr.read(1, 700, 34).recall
    assert (r.fraction, r.next_in, r.batch, r.by_wave) == ("12/16", 18, 2, 14), r
    assert r.split() == ["海盗船 7/10", "隐刀 5/6"]
    assert tr.read(1, 718).recall.fraction == "14/16"
    assert tr.read(1, 718).recall.by_wave is None
    blank = replace(
        s,
        recall=replace(
            s.recall, marker=None, units=tuple((k, i, 0) for k, i, x in s.recall.units)
        ),
    )
    tr.observe(730, blank)
    assert tr.read(1, 730).recall.ready is None
    tr = v.Tracker()
    tr.observe(300, blank)
    assert tr.read(1, 300).recall.fraction == "—/16"
    for cid, p in [("Artanis", 0), ("Karax", 3)]:
        assert "队友" in recall.sample(b"", 1, (0, 0, 0), True, True, cid, p).reason
    assert recall.sample(b"", 1, (0, 0, 0), False, True, "Nova", 1).units is None
    assert recall.sample(b"", 1, (0, 0, 0), True, False, "Raynor", 0).units is None
    assert v.air_risk(["Carrier"], "T4") and not v.air_risk(["Carrier"], "")
    assert v.air_risk(["Mutalisk", "Scourge"], "T3") and not v.air_risk(
        ["Zergling"], "T1"
    )
    print(
        "per-unit duration, early disappearance, simultaneous expirations, first confirmation, ally ambiguity OK"
    )


def batches(d):
    s = frame(d, 0, 3).eclipse
    tr = v.Tracker()
    for t in (60, 120, 180):
        tr.observe(t, replace(s, guard=180 - t, on_map=0))
    assert tr.read(3, 180).batches == 0
    tr.observe(210, replace(s, guard=155, on_map=4))
    tr.observe(240, replace(s, guard=125, on_map=2))
    assert tr.read(3, 240).reserve == 2
    tr.observe(270, replace(s, guard=95, on_map=8))
    assert tr.read(3, 270).reserve == 4
    tr.observe(300, replace(s, guard=65, on_map=12))
    assert tr.read(3, 300).batches == 1 and tr.read(3, 300).reserve == 4
    tr.observe(235, replace(s, guard=20))
    assert tr.at == 300
    tr.mark(3, "main", 306)
    assert tr.read(3, 306).ready == "04:00"
    tr.mark(3, "guard", 374)
    tr.mark(3, "guard", 377)
    assert tr.read(3, 380).batches == 2
    tr.mark(3, "undo", 381)
    assert tr.read(3, 381).batches == 1
    tr.observe(680, s)
    assert tr.read(3, 680).lower_bound
    # 断线时已核实的基础周期不变。实测重对齐时暂记的部署也须一起校正。
    tr = v.Tracker()
    base = replace(s, stop_period=300, stop=0, guard=0, on_map=0)
    tr.observe(300, base)
    tr.mark(3, "guard", 301)
    tr.observe(330, base)
    assert not tr.manual and tr.read(3, 380).batches == 0
    tr.mark(3, "main", 331)
    assert tr.read(3, 359).stop == 272
    tr.observe(360, None)
    assert tr.read(3, 360).stop == 271
    tr.observe(390, base)
    assert tr.read(3, 390).stop == 0
    tr.mark(3, "guard", 391)
    tr.observe(420, replace(base, guard=176, on_map=4))
    assert tr.casts == [(416, 4, 75, False)]
    tr.observe(450, None)
    tr.observe(480, replace(base, p=0))
    assert not tr.casts
    print(
        "guard casts de-duplicated, no repeated returns, manual correction, gaps and undo OK"
    )


def switch_session(a):
    """同一窗口内换人、切回原威望、重连校时，再验证新局隔离。"""
    import alarak
    import karax
    import kerrigan
    import spear
    import test_karax
    import test_spear

    choose(a, "Vorazun", 3)
    a._start_game(engine.GameSnapshot(500, "往日神庙-A"))
    try:
        a.manual_player("commander")
        f = frame(a.data, 0, 3, 500)
        f.eclipse = replace(f.eclipse, energy=200, guard=0, stop=0)
        a.apply_live(a._sync_token, f)
        a.cast("main")
        a.cast("guard")
        assert v.visible(a).energy == 150 and v.visible(a).batches == 1
        choose(a, "Karax", 1)
        assert karax.visible(a).energy is None
        choose(a, "Artanis", 3)
        assert spear.visible(a).energy is None
        choose(a, "Kerrigan", 2)
        a.cast("wave")
        choose(a, "Alarak", 2)
        assert alarak.visible(a, 2).wait is None
        a.cast("main")
        choose(a, "Alarak", 3)
        assert alarak.visible(a, 3).wait is None
        a.game_time = 510
        choose(a, "Vorazun", 0)
        assert v.visible(a).stop is None and not v.visible(a).guard_marked
        a.cast("guard")
        a.cast("main")
        assert v.visible(a).guard_marked and v.visible(a).stop == 240
        choose(a, "Vorazun", 3)
        assert v.visible(a).stop == 230 and v.visible(a).guard_marked
        choose(a, "Alarak", 2)
        assert alarak.visible(a, 2).wait == 110
        choose(a, "Kerrigan", 2)
        assert kerrigan.visible(a).wave.hi == 170
        # 当前看凯瑞甘，后台收到沃拉尊的校正帧。
        a.game_time = 530
        a.apply_live(a._sync_token, replace(f, t=530))
        choose(a, "Vorazun", 3)
        assert v.visible(a).stop == 0 and not v.visible(a).batches
        choose(a, "Artanis", 2)
        a.game_time = 560
        # 手选界面不改变本人。错槽快照只能在下一局重新确认身份后生效。
        other = replace(test_spear.snapshot(a.data, 1, 2), t=560)
        a.apply_live(a._sync_token, other)
        assert a._live_owner == ("Vorazun", 0) and a._live_time == 530
        assert spear.visible(a).energy is None
        a._start_game(engine.GameSnapshot(560, "往日神庙-A"))
        a.apply_live(a._sync_token, other)
        assert spear.visible(a).energy == 22
        choose(a, "Artanis", 3)
        assert spear.visible(a).energy is None
        choose(a, "Karax", 0)
        a._start_game(engine.GameSnapshot(590, "往日神庙-A"))
        a.apply_live(a._sync_token, test_karax.snapshot(a.data, 0, 0, t=590))
        assert karax.visible(a).energy == 270
        choose(a, "Artanis", 2)
        assert spear.visible(a).energy is None
        choose(a, "Karax", 0)
        assert karax.visible(a).energy == 270
    finally:
        a._end_game()
    a._start_game(engine.GameSnapshot(10, "克哈裂痕"))
    try:
        choose(a, "Vorazun", 3)
        assert not a._eclipse.manual and not v.visible(a).batches
        choose(a, "Kerrigan", 2)
        assert not a._kerrigan.cast_at
        choose(a, "Alarak", 2)
        assert not a.skills and alarak.visible(a, 2).wait is None
    finally:
        a._end_game()
    print("Single window: five commanders, prestige round trips, new snapshots and next match OK")


def switch_reactions(a):
    """不退出演示直接换人。台词、金牌、墨镜和升格表情都要随当前人切换。"""
    import dialogue

    choose(a, "Artanis", 3)
    a.enter_demo()
    try:
        order = ("Artanis", "Alarak", "Karax", "Vorazun", "Kerrigan", "Artanis")
        for t in (1382, 1388, 1412):
            a.game_time = t
            for i, cid in enumerate(order):
                choose(a, cid, i % 4)
                speech = tick(a, t)
                assert labels(a, "speech_text") == speech[1:], (cid, t, speech)
                assert bool(a.pet.find_withtag("cameo")) == (cid == "Alarak" and t == 1382)
                assert bool(labels(a)) == (cid == "Artanis")
                if t == 1382:
                    assert (a._face == "shades") == (cid == "Alarak")
                elif t == 1388:
                    assert a._face == ("scout" if cid == "Artanis" else "regroup")
                    assert speech[1:] == dialogue.alert(cid, "loss")[1:]
                else:
                    assert a._face == ("ascended" if cid == "Kerrigan" else "wave")
                    assert speech[0] == "red" and "左上" in speech[1] and "右下" in speech[1]
    finally:
        a.toggle_demo()
    print("Five commanders: live canvas medals, cameo, regroup dialogue and wave priority OK")


def check(a):
    for p in range(4):
        choose(a, "Vorazun", p)
        a.enter_demo()
        try:
            for sizes in [
                (100,) * 4,
                (145,) * 4,
                (50,) * 4,
                (200,) * 4,
                (125, 170, 60, 150),
                (150, 50, 175, 125),
            ]:
                for k, n in zip(petview.SIZES, sizes):
                    a.zoom_vars[k].set(n)
                a.resize_pet()
                for t, face in [
                    (1378, "normal"),
                    (1386, "regroup"),
                    (1390.3, "idle"),
                    (1397, "wave"),
                    (1412, "wave"),
                ]:
                    tick(a, t)
                    assert a._face == face, (p, t, a._face)
                    l = a.pet_layout()
                    for tag in (
                        "avatar",
                        "dial",
                        "eclipse",
                        "speech",
                        "time",
                        "stop",
                        "power",
                    ):
                        x, y, w, h = a.pet.bbox(tag)
                        assert x >= -1 and y >= -1 and w <= l.w + 1 and h <= l.h + 1, (
                            sizes,
                            tag,
                            a.pet.bbox(tag),
                            l,
                        )
                    assert labels(a, "speech_text") == a._speech[1:], (
                        sizes,
                        a._speech,
                        labels(a, "speech_text"),
                    )
                tick(a, 1378)
                x, y = hierarch.rail_origin(l)

                def move(i, j):
                    e = Event(x=x + i * l.g, y=y + j * l.g)
                    a.on_pointer(e)
                    return a._speech

                assert ("13" if p == 1 else "25") in move(110, 13)[1]
                assert "黑洞" in move(189, 13)[1]
                assert "卫队" in move(261, 13)[1]
                assert "时间停止" in move(44, 35)[1]
                if p == 1:
                    assert "7/10" in move(136, 35)[1]
                    assert "14/16" in move(259, 35)[2]
                    assert labels(a, "recall") == ("12/16",)
                if p == 3:
                    assert "4 批" in move(252, 35)[1]
                    assert labels(a, "echoes") == ("12",)
                if p == 2:
                    assert labels(a, "reserve") == ("25",)
                assert "延长战" in tick(a, 1386)[2]
                assert "反隐" in tick(a, 1397)[2]
                a.hover_pet(False)
        finally:
            a.toggle_demo()
    choose(a, "Vorazun", 1)
    a._start_game(engine.GameSnapshot(720, "往日神庙-A"))
    a.apply_live(a._sync_token, frame(a.data, 1, 1))
    assert a._eclipse.read(1, 720).recall.fraction == "12/16"
    a.apply_live(a._sync_token + 1, frame(a.data, 1, 1, 725, broken=True))
    assert a._eclipse.read(1, 725).recall.next_in == 13
    a._end_game()
    assert a._eclipse.sample is None and not a._eclipse.recall.checked
    print(
        "Tk: hover/priority, 4 poses, 4 prestiges, 6 scales, wrong token and reset OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False)
    try:
        records(app.data)
        clocks(app.data)
        batches(app.data)
        switch_session(app)
        switch_reactions(app)
        check(app)
    finally:
        app.shutdown()
