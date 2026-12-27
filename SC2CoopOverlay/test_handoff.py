"""离线双人帧与 Tk 实际按钮。验证手动接管、缺级撤销、敌军形态和战损基线。"""

import ctypes
from dataclasses import replace
from struct import pack_into
from unittest.mock import patch

import clearance
import dialogue
import engine
import live
import main
from test_hh_systems import row
from test_hierarch import tick
from test_switching import send


def start(a, t):
    a._start_game(engine.GameSnapshot(t, "天界封锁"))
    if not a.collapsed:
        a._toggle_collapsed()


def auto(a, enabled):
    a.preferences["auto_upgrades"].set(enabled)
    a.apply_prefs()


def upgrade(t, line):
    return live.Frame(
        t,
        None,
        cid="Horner",
        prestige=1,
        slot=0,
        lines={"attack": line, "defense": live.Line(0)},
    )


def handoff(a):
    key = "Horner:attack"
    for done in (0, 1):
        start(a, 100)
        try:
            pending = live.Line(done, done + 1, 20)
            send(a, upgrade(100, pending))
            attack, armor = a.track_widgets[:2]
            tick(a, 101)
            auto(a, False)
            attack["button"].invoke()
            auto(a, True)
            a.undo_btn.invoke()
            assert a.in_progress(key) == done + 1 and a._research[key] == 120
            auto(a, False)
            attack["button"].invoke()
            end = a._research[key]
            armor["button"].invoke()
            auto(a, True)
            assert a._research[key] == end and not a.in_progress(key)
            assert attack["level"].cget("text") == f"{done + 1}/3"
            assert attack["mode"].cget("text") == "手动"
            assert str(attack["button"].cget("state")) == "normal"
            send(a, upgrade(130, pending))
            assert a._research[key] == 150
            assert attack["level"].cget("text") == f"{done}→{done + 1}"
            assert attack["mode"].cget("text") == "自动"
            send(a, upgrade(160, live.Line(done + 1)))
            assert key not in a._research and a.track_levels[key] == done + 1
            # 兼容尚未带“待核”位的五项撤销记录，且不能撤掉另一条已确认的攻击。
            defense = "Horner:defense"
            a._undo[defense] = a._undo[defense][:5]
            a.undo_btn.invoke()
            assert a.track_levels[defense] == 0 and a.track_levels[key] == done + 1
        finally:
            a._end_game()
    print("Manual / automatic handoff, commit, undo, legacy records and recovery OK")


def missing(a):
    key = "Horner:attack"
    start(a, 100)
    try:
        with patch.object(a, "_play_alert") as play:
            send(a, upgrade(100, live.Line(1, 2, 100)))
            send(a, upgrade(160, live.Line(1, seen=frozenset({1, 3}))))
            attack = a.track_widgets[0]
            assert key in a._uncertain and attack["elapsed"].cget("text") == "待核对"
            attack["button"].invoke()
            assert attack["mode"].cget("text") == "手动"
            a.undo_btn.invoke()
            assert key in a._uncertain and attack["elapsed"].cget("text") == "待核对"
            assert not a._reminders and not a._idle
            play.assert_not_called()
            send(a, upgrade(170, live.Line(1, 2, 30)))
            assert key not in a._uncertain and a._research[key] == 200
            tick(a, 195)
            assert "快升好了" in a._speech[1]
            play.assert_called_once_with("attack_soon")
    finally:
        a._end_game()
    assert not a._undo and not a._uncertain
    print("Missing level, undo at idle threshold, no false alert, resync and reset OK")


def snapshot(a, t, survivor=None, slot=2, pop=40, empty=False):
    head = b"5-S2-1-7\0Horner\0" + bytes(200) + b"5-S2-1-8\0Artanis\0" + bytes(200)
    roster = {"HHSCV": 20, "HHCommandCenter": 1, "HHReaper": pop, "PadA": 0, "PadB": 0}
    units = [row(k, (v, 0, 0, 0), unit=True) for k, v in roster.items()]
    if not empty:
        for name, alive, peak in (("Marine", 0, 8), (survivor, 3, 3)):
            if not name:
                continue
            values = [0] * 4
            values[slot] = alive if t >= 1020 else 0
            field = bytearray(row(name, values, unit=True))
            pack_into(
                "<H",
                field,
                len(field) - len(name) - 4 - 81 + 2 * slot,
                peak if t >= 1020 else 0,
            )
            units.append(bytes(field))
    entries = (
        row("PlayerCommander", (1, 1, 0, 0))
        + row("HornerCommander", (1, 0, 0, 0))
        + row("ArtanisCommander", (0, 1, 0, 0))
        + row("CommanderLevel", (15, 15, 0, 0))
        + row("PadC", (1, 0, 0, 0))
    )
    raw = head + b"".join(units) + bytes(48) + entries + bytes(48)
    return live.read_frame(raw, {"5-S2-1-7"}, a.data, t)


def survivors(a):
    ids = {
        u
        for c in a.data.comps
        for n in range(1, 8)
        for u in a.data.enemy_tier(c["id"], f"T{n}")["possible_units"]
    }
    data = {
        "unit": {k: [(1, 0, 0)] * 4 for k in ids},
        "created": {k: (1,) * 4 for k in ids},
    }
    assert set(clearance.sample(data, a.data.comps)) == {
        (s, k) for s in (2, 3) for k in ids
    }
    for i, unit in enumerate(
        (
            "VikingFighter",
            "VikingAssault",
            "SiegeTankSieged",
            "LurkerBurrowed",
            "InfestedAbomination",
            "HellionTank",
            "CreepTumorBurrowed",
            None,
        )
    ):
        start(a, 990)
        try:
            slot = 2 + i % 2
            send(a, snapshot(a, 990, unit, slot))
            after = snapshot(a, 1050, unit, slot)
            send(a, after)
            alive = unit not in (None, "CreepTumorBurrowed")
            assert bool(after.hostile.get((slot, unit))) == alive
            assert a.wave_view().active == alive
            assert a.wave_view().wave["t"] == (1020 if alive else 1140)
        finally:
            a._end_game()
    print(
        "All composition IDs and enemy slots, surviving forms and noncombat exclusion OK"
    )


def sparse(a):
    for delta, missing_before, missing_after, expect in (
        (19, False, False, False),
        (20, False, False, True),
        (20, True, False, False),
        (20, False, True, False),
    ):
        start(a, 990)
        try:
            before = snapshot(a, 990, empty=True)
            assert before.hostile == {} and before.army_rows == {"HHReaper"}
            send(a, replace(before, hostile=None) if missing_before else before)
            after = snapshot(a, 1050, pop=40 - delta, empty=missing_after)
            send(a, after)
            assert bool(a._loss.until) == expect
            assert (a._speech[1] == dialogue.LOSS_TITLE) == expect
            if expect:
                send(a, replace(after, t=1051))
                assert a._loss.until == 1062 and len(a._loss.shown) == 1
        finally:
            a._end_game()
    print("Sparse pre-wave roster, invalid readings, 19/20 and no duplicate loss OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test", "--no-save", "--no-hotkeys"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False, auto_commander=True, suggest_first=False)
    app.preferences["sound"].set(False)
    try:
        handoff(app)
        missing(app)
        survivors(app)
        sparse(app)
    finally:
        app.shutdown()
