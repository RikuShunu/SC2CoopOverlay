"""合成每位指挥官双槽攻防，从原始表到实战模式的挂件和完整面板。不访问游戏。"""

import ctypes
from collections import Counter

import dialogue
import engine
import live
import main
from test_hierarch import labels, tick
from test_switching import send
from tests071 import header, row


def snapshot(a, cid, slot, t, comp, done=0, left=0):
    def pair(n, other=0):
        return (other, n, 0, 0) if slot else (n, other, 0, 0)

    ally = "Raynor" if cid != "Raynor" else "Artanis"
    raw = (
        b"5-S2-1-7\0"
        + cid.encode()
        + bytes(200)
        + b"5-S2-1-8\0"
        + ally.encode()
        + bytes(200)
    )
    raw += b"".join(row("Pad" + str(i), unit=True) for i in range(5)) + bytes(72)
    raw += (
        row("PlayerCommander", pair(1, 1))
        + row(cid + "Commander", pair(1))
        + row(ally + "Commander", pair(0, 1))
    )
    raw += row("CommanderLevel", pair(15, 15)) + row(
        "CommanderPrestige" + ally + live.PRESTIGE[ally][0], pair(0, 1)
    )
    known = set()
    for track in a.data.upgrade_rules[cid]["tracks"]:
        prefix = live.prefixes(cid, track)[0]
        assert prefix not in known, (cid, prefix)
        known.add(prefix)
        for level in range(1, track["max_level"] + 1):
            active = bool(left and level == done + 1)
            raw += row(
                prefix + str(level),
                pair(int(level <= done), 1),
                pair(int(active)),
                pair(left if active else 0),
            )
    return live.read_frame(raw + bytes(48) + header(comp), {"5-S2-1-7"}, a.data, t)


def run(a):
    alerts = []
    a._play_alert = lambda kind, *args: alerts.append(kind)
    evidence = Counter()
    comps = set()
    for slot in range(2):
        for i, (cid, rules) in enumerate(a.data.upgrade_rules.items()):
            a._start_game(engine.GameSnapshot(20, "往日神庙-A"))
            if not a.collapsed:
                a._toggle_collapsed()
            try:
                alerts.clear()
                comp = a.data.comps[
                    (i + slot * len(a.data.commander_by_id)) % len(a.data.comps)
                ]
                f = snapshot(a, cid, slot, 20, comp)
                send(a, f)
                assert (
                    a._current_commander()["id"] == cid
                    and f.slot == slot
                    and a._current_prestige_index() == 0
                )
                assert a._current_comp()["zh"] == comp["zh"] == f.comp
                comps.add(f.comp)
                assert not a._bars, (cid, "ally-only", a._bars)
                evidence["pairs"] += 1
                ids = [v["id"] for v in rules["tracks"]]
                if not ids:
                    assert cid == "Zeratul"
                    continue
                send(a, snapshot(a, cid, slot, 26, comp, 1, 6))
                assert [b[0] for b in a._bars] == ids, (cid, ids, a._bars)
                assert all(b[1] == 2 for b in a._bars)
                assert all(
                    w["level"].cget("text") == "1→2"
                    for w in a.track_widgets[: len(ids)]
                )
                assert not a._reminders
                tick(a, 27)
                assert (
                    "快升好了" in a._speech[1]
                    and a._speech[2] == dialogue.LINES[cid].soon
                ), (cid, a._speech)
                assert labels(a, "speech_text") == a._speech[1:], (
                    cid,
                    labels(a, "speech_text"),
                    a._speech,
                )
                assert len(a._reminders) == len(ids)
                tick(a, 27.5)
                assert len(alerts) == 1, (cid, alerts)
                send(a, snapshot(a, cid, slot, 32, comp, 2))
                assert all(b[1] == 2 and b[3] == 1 for b in a._bars)
                tick(a, 91.99)
                assert not a._idle
                tick(a, 92)
                assert a._idle and len(a._reminders) == len(ids), (cid, a._speech)
                assert (
                    a._speech[2] == dialogue.LINES[cid].idle and "空转" in a._speech[1]
                ), (cid, a._speech)
                assert labels(a, "speech_text") == a._speech[1:]
                evidence["tracks"] += len(ids)
            finally:
                a._end_game()
    assert len(comps) == len(a.data.comps)
    print(
        "Raw records -> Tk: own slots, ally-only exclusion, level 2, 5s/60s, coalescing",
        dict(evidence),
        "compositions",
        len(comps),
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(
        sound=False,
        voice=False,
        auto_commander=True,
        auto_enemy=True,
        auto_upgrades=True,
        suggest_first=False,
    )
    try:
        run(a)
    finally:
        a.shutdown()
