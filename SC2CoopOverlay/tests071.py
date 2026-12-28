"""离线构造的槽位、研究、阵容、威胁、神庙和切局测试。"""

import struct, sys
from pathlib import Path
import army, danger, engine, live, main, overlay, temple


def row(
    name,
    complete=(0, 0, 0, 0),
    pending=(0, 0, 0, 0),
    remaining=(0, 0, 0, 0),
    unit=False,
):
    raw = bytearray(1429 if unit else 309)
    raw[-309] = 1
    for offset, values, code in (
        (113, complete, "H"),
        (273, pending, "H"),
        (239, [int(v * 65536) for v in remaining], "I"),
    ):
        struct.pack_into("<4" + code, raw, len(raw) - offset, *values)
    raw[-3:] = bytes((1, len(name), 0))
    return bytes(raw) + name.encode() + b"hB00"


def header(c):
    return (
        '<s val="@@StandardTooltipHeaderSub">'
        + c["race_zh"]
        + '军团</s><n/><s val="@@StandardTooltipHeader">'
        + c["zh"]
        + "</s>"
    ).encode()


def run():
    a = main.create(["--test"])
    a.root.attributes("-alpha", 0)
    a.cfg["sound"] = False
    d = a.data
    num = 0
    for cid, rule in d.upgrade_rules.items():
        for track in rule["tracks"]:
            names = live.prefixes(cid, track)
            assert names, (cid, track)
            for lvl in range(1, track["max_level"] + 1):
                entry = {
                    names[0] + str(lvl): [(0, 0, 0), (1, 0, 0), (1, 0, 0), (1, 0, 0)]
                }
                assert live.line(entry, 0, cid, track).done == 0
                assert live.line(entry, 1, cid, track).done == lvl
            num += 1
    for i, c in enumerate(d.comps):
        h = header(c)
        assert live.enemy(h + h, d.comps) == c["zh"]
        for blob in (h[:-1], h + header(d.comps[i - 1]), c["zh"].encode()):
            assert live.enemy(blob, d.comps) is None
    base = b"5-S2-1-11\0Stetmann\0" + bytes(220) + b"5-S2-1-22\0Artanis\0" + bytes(250)
    units = b"".join(
        row(n, (0, 18, 0, 0) if n == "Dragoon" else (0, 0, 0, 0), unit=True)
        for n in ["A", "B", "C", "Dragoon", "D", "E"]
    )
    rows = b"".join(
        [
            row("PlayerCommander", (1, 1, 0, 0)),
            row("StetmannCommander", (1, 0, 0, 0)),
            row("ArtanisCommander", (0, 1, 0, 0)),
            row("CommanderPrestigeStetmannGary", (1, 0, 0, 0)),
            row("CommanderPrestigeArtanisOrbitalStrikes", (0, 1, 0, 0)),
            row("ProtossGroundWeaponsLevel1", (0, 1, 1, 1)),
            row(
                "ProtossGroundWeaponsLevel2", (0, 0, 1, 1), (0, 1, 0, 0), (0, 64, 0, 0)
            ),
            row("ProtossGroundWeaponsLevel3", (0, 0, 1, 1)),
        ]
    )
    test = base + units + bytes(70) + rows + header(d.comps[0])
    h = {"5-S2-1-22"}
    f = live.read_frame(test, h, d, 330)
    assert (
        f.lines["ground_attack"] == live.Line(1, 2, 64)
        and f.prestige == 3
        and f.ally_p == 2
    )
    assert f.troops.main == "龙骑士" and f.troops.supply == (36, 0)
    assert not live.read_frame(test, h | {"5-S2-1-11"}, d, 330).cid
    assert not live.read_frame(base + b"ProtossShieldsLevel2", h, d, 330).lines
    assert not live.read_frame(test + rows, h, d, 330).lines
    a._start_game(engine.GameSnapshot(330, "往日神庙"))
    tk = a._sync_token
    a.apply_live(tk - 1, f)
    assert not a.track_levels
    a.apply_live(tk, f)
    key = "Artanis:ground_attack"
    assert a.track_levels[key] == 1 and a.in_progress(key) == 2
    assert a._research[key] == 394 and a.track_widgets[0]["level"].cget("text") == "1→2"
    assert a.current_map == "往日神庙-A" and a._temple.auto
    a.apply_army(army.measure({"Dragoon": [(1, 0, 0)]}, "Artanis", 0))
    a.changed()
    assert a.track_widgets[0]["elapsed"].cget("text") == "01:04"
    assert "ground_attack" in [bar[0] for bar in a._bars]
    a.apply_army(f.troops)
    a.changed()
    assert (
        next(e for e in a.active_schedule()["events"] if e.get("base") == 257)["t"]
        == 284  # B 线较早的 252 秒出兵，再集结 30 秒并等待发令 2 秒。
    )
    assert (
        next(e for e in d.schedules["往日神庙-A"]["events"] if e.get("base") == 257)[
            "t"
        ]
        == 257
    )

    def advance(t, line, hybrids):
        f.t = t
        f.hybrids = hybrids
        f.lines["ground_attack"] = line
        a.game_time = t
        a.apply_live(tk, f)

    advance(360, live.Line(1, 2, 27.25), (2, 0))
    assert abs(a._research[key] - (360 + 27.25 / 1.225)) < 0.001
    a.game_time = 378
    a.changed()
    assert any(x[1] == "soon" for x in a._reminders)
    advance(390, live.Line(2), (2, 1))
    assert a.current_map == "往日神庙-B" and a.track_levels[key] == 2
    a._apply_snapshot(engine.GameSnapshot(392, "往日神庙"))
    assert a.current_map == "往日神庙-B"
    a._toggle_branch()
    advance(420, live.Line(2, 3, 205), (2, 1))
    assert a.manual_map and a.current_map == "往日神庙-A"
    advance(450, live.Line(2), (2, 1))
    assert (
        a.track_levels[key] == 2 and not a.in_progress(key) and key not in a._research
    )
    a.prestige_combo.current(1)
    a.manual_player("prestige")
    a.comp_var.set(engine.pretty_comp_name(d.comps[2]))
    a.manual_player("enemy")
    advance(480, live.Line(2), (2, 1))
    assert a._current_prestige_index() == 1 and a._current_comp() == d.comps[2]
    a.game_time = 510
    a.changed()
    assert a._idle
    for t in (360, 600, 750):
        for delta, branch in (
            ((1, 0), "A"),
            ((0, 1), "B"),
            ((1, 1), None),
            ((0, 0), None),
        ):
            m = temple.Temple()
            assert m.observe(t, (0, 0)) is None
            assert m.observe(t + 30, delta) == (
                "往日神庙-" + branch if branch else None
            )
    for troop, action in [("Dragoon", True), ("PhoenixAiur", False)]:
        info = army.measure({troop: [(30, 0, 0)]}, "Artanis", 0)
        risk = danger.evaluate(
            a.stats,
            "Artanis",
            info.supply,
            "按人口判断",
            3,
            ["SiegeTank", "Immortal", "Colossus", "VikingFighter"],
            None,
            [],
            False,
            info,
        )
        assert ("龙骑" in risk.advice) == action
        if action:
            assert set(risk.targets) == {
                a.stats[n][0] for n in ("Immortal", "SiegeTank")
            }
    a._end_game()
    assert not a._live_lines and not a._army and not a._temple.branch
    a.shutdown()
    print(
        num,
        "tracks, 19 compositions, ownership, cancellation, acceleration, manual overrides, armor and temple OK",
    )


if __name__ == "__main__":
    run()
