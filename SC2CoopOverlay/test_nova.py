"""合成双人对局，不用游戏、录像、用户设置或战网客户端。"""

import ctypes
from struct import pack, pack_into
from types import SimpleNamespace as NS

import dialogue
import engine
import ghost_ui
import griffin
import live
import main
import nova
import petview
from test_hierarch import tick
from test_zhcn import choose
from tests071 import row


def key(name):
    return pack("<BH", 1, len(name)) + name


def stock(link, count=3, left=90, period=150):
    data = bytearray(36)
    pack_into("<II", data, 0, left * 65536, (5 - count) * 4096)
    pack_into("<HI", data, 19, period, 5 - count)
    return key(link.encode()) + data


def econ(p, me, pad=0, discrepancy=0):
    b = bytearray(5600)
    skills = key(b"Spray") + bytes(36)
    for k, t, period in zip(
        (nova.STRIKE, nova.LIFT), (17 if me else 3, 23), nova.periods(p)
    ):
        skills += key(k) + pack("<III", t * 65536, period * 65536, 0)
    if p == 1:
        for u in nova.ROSTER["星港"]:
            skills += stock(u.link, 3 if me else 1)
    b[: len(skills)] = skills
    for i in range(15):
        j = 490 + 46 * i
        b[j : j + 4] = b"\xff\xff\x10\0"
    v = [0] * 36
    v[0], v[4], v[5] = 4096 * 40, 4096 * 26, 4096 * 14
    v[9], v[10] = (500 if me else 200), 70
    v[13], v[14] = v[9] + 50 + discrepancy, 150
    v[25], v[26] = (1200 if me else 350), 400
    v[33], v[34] = 100, 80
    pack_into("<36q", b, 490 + 2561 - 72 + pad, *v)
    return bytes(b)


def sample(tables, p, slot, owner=True, duplicate=False, conflict=False):
    def pair(me, other=0):
        return (other, me, 0, 0) if slot else (me, other, 0, 0)

    players = b"5-S2-1-7\0Nova\0" + bytes(22) + b"5-S2-1-8\0Artanis\0" + bytes(64)
    fields = {
        "PlayerCommander": pair(1, 1),
        "NovaCommander": pair(1),
        "ArtanisCommander": pair(0, 1),
        nova.COST: pair(30, 0),
        nova.NUKE: pair(20, 30),
        "TerranInfantryWeaponsLevel1": pair(1),
        "CommanderPrestigeNovaBioStarportFirst": pair(int(p == 1)),
        "CommanderPrestigeNovaBioBarracksFirst": pair(int(conflict), 1),
        "BansheePermaCloak": pair(1),
        "HealingDroneCloakHealBeam": pair(0, 1),
    }
    if p:
        fields["CommanderPrestigeNova" + live.PRESTIGE["Nova"][p - 1]] = pair(1)
    if duplicate:
        fields["Bad"] = pair(0)
    blob = players + b"".join(row(k, v) for k, v in fields.items())
    blob += row("RavenSuperScience", pair(0, 1), pair(1), pair(17))
    if duplicate:
        blob += row(nova.COST, pair(5))
    blob += bytes(120) + econ(p, slot == 0) + econ(p, slot == 1, pad=2)
    return live.read_frame(blob, {"5-S2-1-7" if owner else "5-S2-1-8"}, tables, 505)


def checks(tables):
    for slot in (0, 1):
        for p in range(4):
            f = sample(tables, p, slot)
            g = f.ghost
            assert g and (g.p, g.minerals, g.rate, g.discount, g.nuke) == (
                p,
                500,
                1200,
                30,
                20,
            ), f
            assert (g.strike, g.lift) == (17, 23)
            assert not sample(tables, p, slot, owner=False).ghost
            if p == 1:
                assert g.first == "星港" and len(g.stocks) == 9
                raven = dict(g.stocks)["raven"]
                assert raven == nova.Stock(3, 90, ("未研", "在研")), raven
                assert not sample(tables, p, slot, conflict=True).ghost.first
                assert sample(tables, p, slot, duplicate=True).ghost.discount is None
            else:
                assert not g.stocks and not g.first
    pair = econ(1, True, discrepancy=1) + econ(1, False)
    assert not nova.block(pair, 0) and nova.block(pair, 1)[:2] == (200, 350)
    for malformed in (b"", pair[:5000], pair[:5700], pair + bytes(5)):
        assert nova.block(malformed, 0) is None
    assert not nova.block(pair, 2)
    k = "StarportTrainRavenNova"
    for count in range(6):
        assert nova.charge(stock(k, count), k) == (count, 90 if count < 5 else None)
    for raw in (
        stock(k, period=300),
        stock(k) * 2,
        stock(k)[:40],
        stock(k, left=151),
        stock(k, left=0),
    ):
        assert nova.charge(raw, k) == (None, None)
    assert (
        len({k for units in nova.ROSTER.values() for u in units for k, _ in u.techs})
        == 18
    )
    print(
        "Slots, owner, conflicting markers, two rate checks, truncation, P1 charge/technology guards OK"
    )


def plans():
    b = griffin.budget
    assert b(0, 499, 1200, 700, 10, None, (10,))[0] == "差1矿"
    assert b(0, 500, 1200, 700, 10, None, (10,)) == ("预计可炸", "按不再花矿估算")
    assert b(2, 700, 0, 700, 11, 10, (10,))[0] == "冷却中"
    assert b(2, 900, 0, 700, 10, 25, (10, 25))[1] == "可空运转场"
    assert b(2, 899, 0, 700, 10, 25, (10, 25))[1] == "第二波赶不上"
    assert b(2, 1800, 0, 700, 10, None, (10, 25))[1] == "第二波赶不上"
    assert b(0, 1400, 0, 700, 10, None, (10, 40))[1] == "两波都能接"
    assert b(0, 1399, 0, 700, 10, None, (10, 40))[1] == "第二波差1矿"
    assert b(0, 1500, 0, None, 0, None, (9,))[0] == "待精通"
    assert b(0, 1500, 0, 700, None, None, (9,))[0] == "待校时"
    wave = {"label": "红点-左上+右下", "wave": True, "t": 210}
    assert griffin.targets([wave], 200) == (10, 10)
    assert b(2, 5000, 0, 700, 0, 0, (10, 10))[0] == "选一路炸"
    assert griffin.targets([dict(wave, window=(200, 220))], 200) == ()
    assert griffin.targets([dict(wave, label="左上或右下")], 200) == (10,)
    print(
        "Budget, simultaneous and consecutive red dots, P2 airlift, window and missing data OK"
    )


def calibration():
    wave = {"t": 306, "wave": True, "label": "红点-左上"}
    a = NS(
        in_game=True,
        demo=False,
        game_time=300,
        _live_time=-1,
        _nova=None,
        skills={},
        task_inputs={},
        _current_prestige_index=lambda: 2,
        active_schedule=lambda: {"events": [wave]},
    )

    def at(t, p=2):
        a.game_time = t
        return griffin.visible(a, p)

    griffin.mark(a, "ready")
    at(301)
    griffin.mark(a, "lift")
    assert at(302).strike == 4 and at(302).lift == 29
    assert at(306).strike == 0 and at(346).strike is None
    # 无快照也只外推本次手计，过了就绪提示窗口不能一直打勾。
    assert at(331).lift == 0 and at(337).lift is None
    # 900 矿只扣 200 空运，不能把另一格的共享短锁当成额外一次空袭。
    a._live_time = 300
    a._nova = nova.Sample(2, 900, 0, 30, 0, 0, 0)
    assert at(302.4).strike == 4 and at(302.4).result == "预计可炸"
    wave["t"] = 305
    assert at(302.4).result == "冷却中"
    wave["t"] = 306
    griffin.mark(a, "main")
    a._live_time = 303
    a._nova = nova.Sample(2, 700, 0, 30, 0, 3, 28)
    griffin.reconcile(a.skills, a._live_time, a._nova)
    assert set(a.skills) == {("Nova", 2, "main")}
    assert at(303).result == "预计可炸" and not at(303).manual_cd
    assert at(349).strike is None and at(349).lift is None
    # 只校正有对应读数的格子。迟到帧不能撤掉同秒及之后的手计。
    a.skills = {("Nova", 2, "strike"): (400, 430), ("Nova", 2, "lift"): (401,)}
    griffin.reconcile(a.skills, 430, nova.Sample(2, strike=2))
    assert a.skills == {("Nova", 2, "strike"): (430,), ("Nova", 2, "lift"): (401,)}
    griffin.reconcile(a.skills, 431, nova.Sample(2, strike=0, lift=0))
    assert not a.skills
    assert at(432).strike is None and at(432).lift is None
    # 出兵时刚好攒足费用、刚好转完冷却，中途显示向上取整不能改变预算。
    wave["t"] = 512
    a._live_time = 500
    a._nova = nova.Sample(2, 578, 610, 30, 0, 12, 0)
    for t in (500, 506.4, 511.99):
        assert at(t).result == "预计可炸"
    # 本人矿量、精通不随威望切换而丢失，技能仍待校时。
    assert at(506, 0).minerals == 578 and at(506, 0).strike is None
    assert at(506, 0).result == "待校时"
    assert at(499).minerals is None and at(546).minerals is None
    print(
        "Shared lock, single charge, newer calibration, stale marks and exact budget OK"
    )


def opening_stock():
    u = nova.ROSTER["星港"][0]
    first = econ(1, True).replace(stock(u.link), stock(u.link, 1, 269, 300))
    entries = {"CommanderPrestigeNovaBioStarportFirst": [(1, 0, 0), (0, 0, 0)]}
    sample = nova.measure(first + econ(1, False), entries, 0, 1, set())
    item = dict(sample.stocks)[u.icon]
    assert (item.count, item.remaining, item.period) == (1, 269, 300)
    strip = ghost_ui.unit_strip(NS(units=((u, item),)))
    # 进度条从 x=30 开始，31/300 的进度约占 4 个设计像素。
    assert strip.getpixel(ghost_ui.rect(32, 18))[:3] == (255, 202, 115)
    assert strip.getpixel(ghost_ui.rect(36, 18))[:3] == (45, 73, 100)
    print("P1 opening charge period and rendered progress OK")


def partial_sync():
    from test_spear import cd

    wave = {"wave": True, "label": "红点-左上", "t": 705}
    app = NS(
        in_game=True,
        demo=False,
        game_time=700,
        _live_time=700,
        _nova=nova.Sample(2, 900, 0, 30, 0, 0, 0),
        skills={},
        task_inputs={},
        _current_prestige_index=lambda: 2,
        active_schedule=lambda: {"events": [wave]},
    )
    griffin.mark(app, "ready")
    app.game_time = 701
    griffin.mark(app, "lift")
    app.game_time = app._live_time = 702
    # 只读到了空运的 29 秒，快照已扣 200 矿。空袭仍有四秒共用锁。
    app._nova = nova.Sample(2, 700, 0, 30, 0, None, 29)
    griffin.reconcile(app.skills, 702, app._nova)
    assert griffin.visible(app, 2).strike == 4
    assert griffin.visible(app, 2).result == "冷却中"
    wave["t"] = 706
    griffin.mark(app, "strike")
    assert griffin.visible(app, 2).result == "预计可炸"
    app.game_time = 706
    griffin.mark(app, "strike")
    assert griffin.visible(app, 2).strike == 120
    assert griffin.visible(app, 3).strike is None
    griffin.reconcile(app.skills, 708, nova.Sample(3, strike=0))
    assert griffin.visible(app, 2).strike == 120
    # 同槽的两份证据冲突、保留位或截断出错时只隐藏这一格。
    raw = key(nova.STRIKE) + pack("<III", 0, 30 * 65536, 0)
    conflict = cd(0, 99, nova.STRIKE, 15, 30)
    assert nova._cooldown(raw + conflict, raw, 0, nova.STRIKE, 30) is None
    assert nova._cooldown(raw + conflict, raw, 1, nova.STRIKE, 30) == 0
    assert nova._cooldown(raw, raw[:-1], 0, nova.STRIKE, 30) is None
    assert nova._cooldown(raw, raw[:-1] + b"\x01", 0, nova.STRIKE, 30) is None
    print("Nova partial sync, shared lock, no duplicate spend and owner conflicts OK")


def nuclear_charge():
    def pair(t, remaining, period, *, first=600, debt=None, elapsed=None):
        marker = pack("<I", 1) + key(nova.WARHEAD)
        first_row = bytearray(37)
        missing = int(remaining > 0)
        pack_into(
            "<II",
            first_row,
            0,
            round((remaining or period) * 65536),
            4096 * missing if debt is None else debt,
        )
        pack_into("<II", first_row, 17, round(period * 65536), missing)
        mirror = bytearray(24)
        pack_into("<II", mirror, 0, max(0, first - t) * 65536, first * 65536)
        pack_into("<I", mirror, 17, t * 16)
        mirror[21:] = round((t - 1.5 if elapsed is None else elapsed) * 16).to_bytes(
            3, "little"
        )
        return marker + first_row + marker + mirror

    def reading(raw, t, *, slot=1, owner=1, p=1, points=None, dead=False, invalid=()):
        def row(n):
            return [(n if i == owner else 0, 0, 0) for i in range(4)]

        entries = {"NovaCommander": row(1), nova.COST: row(30 - (points or 0))}
        if points is not None:
            entries[nova.NUKE] = row(points)
        units = {
            "NovaCoop": row(int(not dead)),
            "NovaReviveBeacon": row(int(dead)),
            "GhostAcademyNova": row(1),
            "CoopCasterNova": row(1),
        }
        blob = raw + econ(1, False) + econ(1, True)
        return nova.measure(blob, entries, slot, p, invalid, units=units, seconds=t)

    start = pair(600, 1.4375, 600)
    ready = pair(630, 0, 600)
    reused = pair(900, 405.375, 420)
    for i in (0, 1):
        assert reading(start, 600, slot=i, owner=i).warhead == nova.Warhead(
            1.4375, 600, 0
        )
        assert reading(ready, 630, slot=i, owner=i).warhead == nova.Warhead(0, 600, 0)
        assert reading(reused, 900, slot=i, owner=i).warhead == nova.Warhead(
            405.375, 420, 0
        )
        assert not reading(reused, 900, slot=1 - i, owner=i).warhead
    # P3 仅复用减半，非整数周期也必须和精通逐帧吻合。
    p3 = pair(900, 151.25, 208.5, first=597)
    assert reading(p3, 900, p=3, points=1).warhead == nova.Warhead(151.25, 208.5, 1)
    assert not reading(p3, 900, p=1, points=1).warhead
    assert not reading(reused, 900, points=1).warhead
    assert not reading(reused, 900, dead=True).warhead
    assert not reading(reused, 900, invalid={("entry", nova.NUKE)}).warhead
    assert not reading(reused, 900, invalid={("unit", "NovaCoop")}).warhead
    for bad in (
        key(b"Abil/NovaNukeTimer") + pack("<II", 0, 300 * 65536),
        key(b"Abil/MutatorAmonNovaNuke") + pack("<II", 0, 60 * 65536),
        reused + reused,
        reused[:55],
        reused[58:],
        start,
        pair(900, 405, 420, debt=0),
        pair(900, 421, 420),
        pair(900, 405, 420, elapsed=840),
        pair(900, 100, 420),
    ):
        assert not reading(bad, 900).warhead

    a = NS(
        in_game=True,
        demo=False,
        game_time=600,
        _live_time=600,
        _nova=reading(start, 600),
        _current_prestige_index=lambda: 1,
        skills={},
        task_inputs={},
        active_schedule=dict,
    )

    def view():
        return griffin.visible(a, 1)

    assert view().nuke_synced and view().nuke == 2 and view().nuke_alert
    for t in (630, 660):
        a.game_time = a._live_time = t
        a._nova = reading(pair(t, 0, 600), t)
        assert view().nuke == 0 and not view().nuke_alert
    a.game_time = 884
    griffin.mark(a, "main")
    assert view().nuke == 420 and not view().nuke_synced
    a.game_time = a._live_time = 900
    a._nova = reading(reused, 900)
    griffin.reconcile(a.skills, 900, a._nova)
    assert not a.skills and view().nuke == 406 and view().nuke_synced
    a.game_time = 946
    assert view().nuke is None and not view().nuke_alert
    print(
        "Nova global charge, opening mirror, owner, mastery, hero and alert guards OK"
    )


def widget(a):
    for p in range(4):
        choose(a, "Nova", p)
        a.enter_demo()
        try:
            for size in (100, 50, 145, 200):
                for k in petview.SIZES:
                    a.zoom_vars[k].set(size)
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
                    assert (
                        a._face == ("aim" if p == 3 and pose == "idle" else pose)
                        and word in s[1]
                    ), (a._face, s)
                    if t == 1390.4:
                        assert s[2] == (
                            "目标静止，已满一分钟。"
                            if p == 3
                            else dialogue.LINES["Nova"].idle
                        )
                    l = a.pet_layout()
                    for tag in (
                        "avatar",
                        "dial",
                        "time",
                        "speech",
                        "funds",
                        "nova",
                        "stock" if p == 1 else "aux",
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
            a._nag.clear()
            tick(a, 1378)
            for k in range(6):
                a.on_pointer(
                    NS(
                        x=l.w * (1 + 2 * (k % 3)) / 6,
                        y=l.h - (37 if k < 3 else 12) * l.g,
                    )
                )
                assert a._hover_row == -2 - k and a._speech[0] == "cyan", (
                    a._hover_row,
                    a._speech,
                )
                if p == 1 and k == 4:
                    assert "铁鸦II型" in a._speech[1]
            assert tick(a, 1397)[0] == "red"
            a.hover_pet(False)
        finally:
            a.toggle_demo()
    print(
        "Four prestiges at 50, 100, 145 and 200 percent, five portraits, hover, alert priority and two directions OK"
    )


def session(a):
    choose(a, "Nova", 1)
    a._start_game(engine.GameSnapshot(505, "往日神庙-A"))
    try:
        a.apply_live(a._sync_token, sample(a.data, 1, 1))

        def state():
            return griffin.visible(a, 1)

        assert state().first == "星港" and state().cost == 700 and state().strike == 17
        assert state().nuke == 35
        a.cast("strike")
        assert state().strike == 30
        a.cast("undo")
        assert state().strike == 17
        a.task_inputs["Nova", "first"] = "兵营"
        a.task_inputs["Nova", "ghost"] = "4"
        assert state().units[2][1].count == 4 and state().units[2][1].manual
        a.task_inputs["Nova", "discount"] = "0"
        assert state().cost == 1000
        a.game_time = 551
        assert state().minerals is None and state().units[2][1].manual
        a.task_inputs["Nova", "first"] = "自动"
        assert not state().units
    finally:
        a._end_game()
    assert a._nova is None and not a.skills
    print(
        "Live application, manual override and undo, costs, stale data and game reset OK"
    )


def switch_prestige(a):
    choose(a, "Nova", 3)
    a._start_game(engine.GameSnapshot(700, "升格之链"))
    try:
        if not a.collapsed:
            a._toggle_collapsed()
        a.manual_player("commander")
        a.apply_live(
            a._sync_token,
            live.Frame(
                700,
                None,
                cid="Nova",
                prestige=3,
                lines={},
                ghost=nova.Sample(3, 1000, 800, 0, 30, 0, 0, hero=True),
            ),
        )
        a.cast("main")
        a.cast("strike")
        assert griffin.visible(a, 3).nuke == 165
        choose(a, "Zagara", 3)
        a.cast("drop")
        choose(a, "Nova", 2)
        assert (
            griffin.visible(a, 2).strike is None and griffin.visible(a, 2).nuke is None
        )
        a.cast("strike")
        assert griffin.visible(a, 2).strike == 120
        choose(a, "Nova", 1)
        assert not griffin.visible(a, 1).units
        a.cast("undo")
        choose(a, "Nova", 3)
        assert griffin.visible(a, 3).strike == 30
        tick(a, 745)
        assert griffin.visible(a, 3).nuke == 120
        tick(a, 746)
        state = griffin.visible(a, 3)
        assert state.nuke == 119 and state.minerals is None
        assert "空袭" in state.hover(-6)[1]
        choose(a, "Nova", 2)
        assert griffin.visible(a, 2).strike == 74
    finally:
        a._end_game()
    assert not a.skills
    print("Nova P3 mastery on disconnect, P1/P2/P3 switches and per-prestige undo OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        checks(a.data)
        plans()
        calibration()
        partial_sync()
        opening_stock()
        nuclear_charge()
        widget(a)
        session(a)
        switch_prestige(a)
    finally:
        a.shutdown()
