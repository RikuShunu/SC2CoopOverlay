"""仅合成双人快照和运行挂件，不启动游戏，不读玩家档案。"""

import ctypes
from struct import pack
from types import SimpleNamespace as NS

import alarak
import dialogue
import engine
import live
import main
import petview
from test_hierarch import labels, tick
from test_spear import cd
from test_zhcn import choose
from tests071 import row


def group(left=33.25, period=120):
    def skill(key, seconds, span):
        return (
            pack("<BH", 1, len(key))
            + key
            + pack("<III", int(seconds * 65536), span * 65536, 0)
        )

    return (
        skill(b"Abil/AlarakKnockback", 0, 5)
        + skill(b"Abil/AlarakEmpower", left, period)
        + skill(b"Abil/AlarakACDeadlyCharge", 0, 10)
    )


def sample(tables, p, slot, *, time=505, ally=False, extra=b"", clock=None):
    def pair(me, other=0):
        return (other, me, 0, 0) if slot else (me, other, 0, 0)

    blob = b"5-S2-1-7\0Alarak\0" + bytes(22) + b"5-S2-1-8\0Artanis\0"
    for name, num in {
        "Probe": 16,
        "Supplicant": 3,
        "AlarakSupplicantWarpTrainDummy": 12,
        "HighTemplarTaldarim": 2,
        "SOAMothershipv4": 1,
        "VoidRayTaldarim": 9,
        "AlarakCoop": 1,
    }.items():
        blob += row(
            name, pair(num, 0 if name == "AlarakCoop" else 8), pair(6), unit=True
        )
    fields = {
        "PlayerCommander": pair(1, 1),
        "AlarakCommander": pair(1),
        "ArtanisCommander": pair(0, 1),
        "ProtossGroundWeaponsLevel1": pair(1),
        "ProtossGroundArmorsLevel1": pair(1),
        "MasteryAlarakEmpowerMeSlavesDuration": pair(20, 5),
    }
    if p:
        fields[
            "CommanderPrestigeAlarak" + ("Mech", "EmpowerMe", "DeathFleet")[p - 1]
        ] = pair(1)
    blob += (
        bytes(64) + b"".join(row(k, v) for k, v in fields.items()) + extra + bytes(64)
    )
    blob += group() if clock is None else clock
    blob += cd(slot, 404, b"Abil/AlarakMothershipMassRecall", 37, 60)
    blob += cd(1 - slot, 506, b"Abil/AlarakMothershipMassRecall", 4, 60)
    return live.read_frame(blob, {"5-S2-1-8" if ally else "5-S2-1-7"}, tables, time)


def checks(a):
    data = a.data
    for slot in range(2):
        for p in range(4):
            frame = sample(data, p, slot)
            h = frame.highlord
            assert h and (h.p, h.s, h.a, h.ally) == (p, 3, 2, "Artanis"), frame
            assert not sample(data, p, slot, ally=True).highlord
            if p == 2:
                assert h.wait == 33.25 and h.duration == 40
            elif p == 3:
                assert (h.ships, h.mother, h.wait) == (9, 1, 37)
            else:
                assert h.wait is None and h.ships is None
    for clock in (b"", group() + group(), group(1, 240), group(121), group()[:-12]):
        assert sample(data, 2, 0, clock=clock).highlord.wait is None
    assert not sample(
        data, 2, 0, extra=row("CommanderPrestigeAlarakMech", (1, 0, 0, 0))
    ).highlord
    assert not alarak.measure(b"", {"unit": {}}, 0, 3, "Artanis")
    # 未知精通的持续窗口为 20–50 秒。已过 7 秒时，只确保未来 13 秒内仍生效。
    unknown = NS(
        game_time=605, _live_time=600, _highlord=alarak.Sample(2, wait=118),
        in_game=True, demo=False, skills={}, task_inputs={},
    )
    assert alarak.visible(unknown, 2, 12).ready is True
    assert alarak.visible(unknown, 2, 13).ready is None
    assert alarak.visible(unknown, 2, 43).ready is False
    assert alarak.visible(unknown, 2, 113).ready is True
    assert set(dialogue.LINES) == set(data.commander_by_id)
    for kind in ("idle", "loss", "soon"):
        messages = [
            dialogue.alert(c, kind, label="武器", seconds=4.01) for c in dialogue.LINES
        ]
        assert len({msg[2] for msg in messages}) == 18
        assert len({msg[1] for msg in messages}) == 1
    print(
        "18 commanders, 54 lines, two slots, queues, dummy units and conflicting clocks OK"
    )


def widgets(a):
    for p in range(4):
        choose(a, "Alarak", p)
        a.enter_demo()
        try:
            for size in (100, 50, 200, 145):
                for k in petview.SIZES:
                    a.zoom_vars[k].set(size)
                a.resize_pet()
                a._nag.clear()
                for t, pose, word in [
                    (1378, "normal", "下波"),
                    (1382, "shades", "下波"),
                    (1386, "regroup", "战损"),
                    (1390.3, "idle", "空转"),
                    (1394.2, "idle", "快升好了"),
                    (1397, "wave", "左上"),
                ]:
                    speech = tick(a, t)
                    assert word in speech[1] and a._face == pose, (
                        p,
                        t,
                        speech,
                        a._face,
                    )
                    assert labels(a, "speech_text") == speech[1:], (
                        size,
                        a._speech,
                        labels(a, "speech_text"),
                    )
                    if t == 1382:
                        assert "23:32" in speech[2] and a.pet.find_withtag("cameo")
                    if t == 1397:
                        assert "15秒" in speech[1] and "反隐" in speech[2]
                    if t == 1390.3:
                        assert "耐心" in speech[2]
                    l = a.pet_layout()
                    for tag in (
                        "time",
                        "dial",
                        "avatar",
                        "speech",
                        "highlord",
                        "count",
                    ):
                        if tag == "count" and pose == "shades":
                            continue
                        x, y, r, b = a.pet.bbox(tag)
                        assert x >= -1 and y >= -1 and r <= l.w + 1 and b <= l.h + 1, (
                            tag,
                            (x, y, r, b),
                            l,
                        )
                    assert bool(a.pet.find_withtag("ban")) == (
                        p == 2 and pose != "shades"
                    )
                assert all(s in tick(a, 1412)[1] for s in ("左上", "右下"))
            a._nag.clear()
            tick(a, 1378)
            l = a.pet_layout()
            a.on_pointer(NS(x=l.w * 0.82, y=l.h - 12 * l.g))
            assert a._hover_row == -4 and a._speech[0] == "cyan"
            a.hover_pet(False)
        finally:
            a.toggle_demo()
    print(
        "P0–P3, 50/100/145/200%, four poses, sunglasses, two lanes, stealth, hover OK"
    )


def session(a):
    choose(a, "Alarak", 2)
    a._start_game(engine.GameSnapshot(505, "往日神庙-A"))
    if not a.collapsed:
        a._toggle_collapsed()
    try:
        f = sample(a.data, 2, 1)
        a.apply_live(a._sync_token, f)
        state = lambda eta: alarak.visible(a, 2, eta)
        assert state(34).ready and not state(33).ready and state(None).ready is None
        assert state(34).missing == 3
        assert tick(a, 508)[1:] == dialogue.alert("Alarak", "short", missing=3)[1:], (
            a._speech
        )
        a.task_inputs["Alarak", "use"] = "0"
        assert state(34).missing == 1
        a.task_inputs["Alarak", "s"] = "14"
        assert not state(34).missing
        a.cast("main")
        assert state(5).ready and not state(40).ready and state(120).ready
        a.cast("undo")
        assert state(34).wait == 31
        assert tick(a, 527)[0] == "red"
        a.game_time = 551
        assert state(30).s == 14 and state(30).a is None and state(30).ready is None
        a.task_inputs["Alarak", "maxed"] = "5"
        assert alarak.visible(a, 1).maxed == 5
        assert alarak.visible(a, 1).a is None
    finally:
        a._end_game()
    assert a._highlord is None
    print("Death budget, manual override, cooldown edges, expiry, reset OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False)
    try:
        checks(app)
        widgets(app)
        session(app)
    finally:
        app.shutdown()
