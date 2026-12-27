"""斯托科夫离线回归。合成双人关键帧，不使用真实用户配置。"""

import ctypes
from dataclasses import replace
from struct import pack, pack_into
from types import SimpleNamespace as NS
from unittest.mock import patch

import admiral_ui
import army
import battle
import dialogue
import engine
import hierarch
import live
import main
import petview
import stukov
from test_hierarch import labels, tick
from test_zhcn import choose
from tests071 import row


def sample(
    tables,
    p,
    slot,
    owner=True,
    bad="",
    extra=b"",
    *,
    tanks=(4, 1),
    bunkers=(20, 2),
    temporary=0,
):
    def pair(me, other=0):
        return (other, me, 0, 0) if slot else (me, other, 0, 0)

    players = b"5-S2-1-7\0Stukov\0" + bytes(28) + b"5-S2-1-8\0Artanis\0" + bytes(100)
    ids = (
        "SICommandCenter",
        "SISCV",
        "SICivilianStructure",
        "SIInfestedBunker",
        "SIInfestedBunkerUprooted",
        "StukovInfestedDiamondBack",
        stukov.TANK,
        stukov.TANK + "Uprooted",
        "SILiberator",
        stukov.BANSHEE,
        stukov.BANSHEE + "Burrowed",
        "SILiberatorCloud",
        stukov.TANK + "DeepTunnelPlacementUnit",
        stukov.TANK + "ImpalerTentacle",
        "SIInfestedMarine",
    )
    counts = (1, 32, int(p != 1), *bunkers, 8, *tanks, 2, 2, 1, 7, 9, 12, temporary)
    units = [row(n, pair(k, 18), unit=True) for n, k in zip(ids, counts)]
    if bad == "tank":
        units.append(row(stukov.TANK, pair(4), unit=True))
    units += [row(n, unit=True) for n in ("Pad1", "Pad2", "Pad3")]
    fields = {
        "PlayerCommander": pair(1, 1),
        "StukovCommander": pair(1),
        "ArtanisCommander": pair(0, 1),
        "MasteryStukovMechAttackSpeed": pair(0, 30),
        "InfestedSiegeTankAmmo": pair(1),
        "SIBunkerLifeRegen": pair(0, 1),
        "SIBunkerArmor": pair(1),
        "SISiegeTankAmmoCapacity": pair(1),
        "SIInfestedBunkerUpgraded": pair(1),
        "SITerranVehicleArmorsLevel2": pair(1),
        "SITerranVehicleWeaponsLevel3": pair(0, 1),
    }
    if p:
        prestige = "CommanderPrestigeStukov" + live.PRESTIGE["Stukov"][p - 1]
        fields[prestige] = pair(1)
    if p == 3:
        fields["CommanderPrestigeStukovBunkersPerk"] = pair(1)
    rows = [row(n, v) for n, v in fields.items()]
    rows.append(row("InfestedSiegeTankArmoredDamage", pair(0, 1), pair(1), pair(39)))
    if bad == "prestige":
        rows.append(row(prestige, pair(1)))
    if bad == "tech":
        rows.append(row("InfestedSiegeTankAmmo", pair(0)))
    rows.append(row("Pad4"))
    blob = players + b"".join(units) + bytes(100) + b"".join(rows) + extra
    return live.read_frame(blob, {"5-S2-1-7"} if owner else {"5-S2-1-8"}, tables, 505)


def checks(d):
    for slot in (0, 1):
        for p in range(4):
            frame = sample(d, p, slot)
            s = frame.admiral
            assert s and s.p == p and s.mech == (8, 5, 2, 3), (frame, s)
            assert (s.bunkers, s.root, s.walk, s.sieged, s.buried) == (22, 20, 2, 4, 1)
            assert s.tech[1] == "1~" and s.tech[4] == "10"
            assert s.magazine == 8 and s.regen == (6 if p == 1 else 2)
            assert s.capacity == (48 if p == 2 else None)
            assert frame.troops.supply == (0, 39, 15)
            assert (
                frame.lines["vehicle_armor"].done == 2
                and frame.lines["vehicle_attack"].done == 0
            )
            assert sample(d, p, slot, owner=False).admiral is None
            assert tuple(map(len, admiral_ui.rows(s))) == admiral_ui.columns(p)
            if p == 3:
                assert s.budget() == stukov.Budget((150, 150), (4, 4), (24, 24))
                assert "差 4" in admiral_ui.rows(s)[1][1].value
                rolling = sample(
                    d, p, slot, tanks=(0, 5), bunkers=(17, 5), temporary=75
                )
                rooted = sample(d, p, slot, tanks=(5, 0))
                marched = rolling.admiral
                assert marched.tanks == rooted.admiral.tanks == 5
                assert (marched.sieged, rooted.admiral.sieged) == (0, 5)
                assert rolling.troops.supply[1:] == rooted.troops.supply[1:] == (39, 15)
                loss = battle.Loss()
                for t, f in ((500, rolling), (518, rooted)):
                    loss.observe(
                        "test",
                        replace(f, t=t, hostile={"test": 1}),
                        [{"wave": True, "t": 505}],
                    )
                assert not loss.until and len(loss.history) == 2
                assert marched.bunkers == s.bunkers and marched.budget().rate == (
                    127.5,
                    127.5,
                )
                assert "房地产" in admiral_ui.rows(marched)[0][1].note
        f = sample(d, 3, slot, bad="tank")
        assert f.admiral.tanks is None and not f.troops
        assert sample(d, 3, slot, bad="prestige").admiral is None
        assert sample(d, 3, slot, bad="tech").admiral.regen is None
    assert stukov.measure(b"", {"unit": {}, "entry": {}}, 0, 3) is None
    stamp = bytearray(36)
    pack_into("<I", stamp, 0, 88)
    stamp[10] = stamp[21] = 2
    k = b"Abil/SICivilianStructureSpawnCivilian"
    extra = stamp + pack("<BH", 1, len(k)) + k + pack("<II", 13 * 65536, 60 * 65536)
    s = sample(d, 0, 1, extra=extra).admiral
    assert s.spawn == 13
    assert sample(d, 0, 0, extra=extra).admiral.spawn is None
    assert sample(d, 0, 1, extra=extra * 2).admiral.spawn is None
    app = NS(in_game=True, demo=False, _admiral=s, game_time=510, _live_time=505)
    assert stukov.visible(app, 0).spawn == 8
    app.game_time = 520
    assert stukov.visible(app, 0).spawn is None
    for age in (0, stukov.STALE):
        app.game_time = app._live_time + age
        assert stukov.visible(app, 0).tanks == 5
    for age in (-1, stukov.STALE + 1, float("nan")):
        app.game_time = app._live_time + age
        assert stukov.visible(app, 0) == stukov.Sample(0)
    print(
        "Both owners, current forms, sparse table, duplicate and malformed rows, research, cooldown, no alias overcount OK"
    )


def plans():
    b = stukov.estimate
    assert b(20, 5, None, None, None) == stukov.Budget((120, 150), (2, 4), (24, 44))
    assert b(20, 5, 8, 30, 2) == stukov.Budget((150, 150), (3, 3), (32, 32))
    assert b(None, 0, 8, 0, 0) == stukov.Budget(None, None, (0, 0))
    assert b(0, None, 8, 0, 0) == stukov.Budget((0, 0), (0, 0), None)
    for r in range(51):
        for period in (8, 10):
            for pts in (0, 9, 15, 30):
                for regen in (0, 2):
                    n = b(r, 0, period, pts, regen).support[0]
                    assert (
                        b(r, n, period, pts, regen).need[0]
                        <= r
                        < b(r, n + 1, period, pts, regen).need[0]
                    )

    def field(n):
        return [(n, 0, 0), (11, 0, 0)]

    def group(m, r, a, s=0):
        return army.measure(
            {
                stukov.TANK: field(r),
                stukov.TANK + "Uprooted": field(m),
                "SIInfestedMarine": field(a),
                "StukovInfestedDiamondBack": field(s),
            },
            "Stukov",
            0,
        )

    assert group(4, 0, 0) == group(2, 2, 0) == group(0, 4, 0)
    assert group(2, 2, 0, 3).main == "被感染的攻城坦克"
    assert group(0, 4, 0).supply == (0, 12, 0)
    assert army.measure({stukov.BANSHEE: field(3)}, "Stukov", 0) == army.measure(
        {stukov.BANSHEE + "Burrowed": field(3)}, "Stukov", 0
    )
    loss = battle.Loss()
    f = live.Frame(95, None, cid="Stukov", troops=group(18, 0, 50), hostile={"test": 1})
    for t, g in (
        (95, f.troops),
        (110, group(0, 18, 0)),
        (122, group(0, 12, 0)),  # 常驻净损 18，限时步兵不计
        (135, group(0, 11, 0)),  # 常驻净损 21，跨过战损门槛
    ):
        loss.observe("test", replace(f, t=t, troops=g), [{"wave": True, "t": 100}])
        assert loss.until == (139 if t == 135 else 0)
    print("Stance, lifetime and loss, budget & inverse thresholds OK")


def widget(a):
    for p in range(4):
        choose(a, "Stukov", p)
        a.enter_demo()
        try:
            scales = [(n,) * 4 for n in (100, 50, 145, 200)]
            for size in [*scales, (50, 200, 50, 200), (200, 50, 200, 50)]:
                for k, value in zip(petview.SIZES, size):
                    a.zoom_vars[k].set(value)
                a.resize_pet()
                a._nag.clear()
                for t, pose, word in (
                    (1378, "normal", "下波"),
                    (1386, "regroup", "战损"),
                    (1390.4, "idle", "空转"),
                    (1394.4, "idle", "快升好了"),
                    (1397, "wave", "左上"),
                ):
                    s = tick(a, t)
                    assert a._face == pose and word in s[1], (a._face, s)
                    if p == 3:
                        assert labels(a, "admiral")[0].replace(" ", "") == "扎根20"
                    if t == 1390.4:
                        assert s[2] == dialogue.LINES["Stukov"].idle
                    l = a.pet_layout()
                    for tag in (
                        "avatar",
                        "dial",
                        "time",
                        "speech",
                        "fleet",
                        "admiral",
                        "supply",
                    ):
                        x, y, r, d = a.pet.bbox(tag)
                        assert x >= -2 and y >= -2 and r <= l.w + 2 and d <= l.h + 2, (
                            size,
                            p,
                            t,
                            tag,
                            (x, y, r, d),
                            l,
                        )
                assert all(s in tick(a, 1412)[1] for s in ("左上", "右下"))
                if p == 3 and size == (50,) * 4:
                    partial = stukov.Sample(p, (0, 1, 0, 0), root=49, walk=0)
                    with patch.object(stukov, "visible", return_value=partial):
                        tick(a, 1378)
                        shown = labels(a, "admiral")
                        assert shown.count("?") == 4 and "294~367.5" in shown, shown
                        assert all("…" not in label for label in shown), shown
            a._nag.clear()
            tick(a, 1378)
            x, y = hierarch.rail_origin(l)
            k = 0
            for j, tiles in enumerate(admiral_ui.rows(stukov.visible(a, p))):
                for i, tile in enumerate(tiles):
                    a.on_pointer(
                        NS(
                            x=x + 306 * l.g * (i + 0.5) / len(tiles),
                            y=y + l.g * (j * 25 + 12),
                        )
                    )
                    assert a._hover_row == -2 - k and a._speech[1] == tile.title, (
                        a._speech,
                        k,
                    )
                    k += 1
            assert tick(a, 1397)[0] == "red"
            a.hover_pet(False)
        finally:
            a.toggle_demo()
    print(
        "Four prestiges at 50, 100, 145 and 200 percent, four portraits, hover, alert priority and two directions OK"
    )


def session(a):
    choose(a, "Stukov", 3)
    a._start_game(engine.GameSnapshot(505, "往日神庙-A"))
    try:
        f = sample(a.data, 3, 1)
        a.apply_live(a._sync_token - 1, f)
        assert a._admiral is None
        a.apply_live(a._sync_token, f)
        assert stukov.visible(a, 3).tanks == 5
        assert stukov.visible(a, 1).tanks is None
        a.game_time = 551
        assert stukov.visible(a, 3).tanks is None
    finally:
        a._end_game()
    assert a._admiral is None
    print("Switch, stale data, game end and session token OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        checks(a.data)
        plans()
        widget(a)
        session(a)
    finally:
        a.shutdown()
