"""从双槽关键帧到真实 Tk 画布的离线回归。人工数据，不读游戏、不写配置。"""

import ctypes
from dataclasses import replace
from types import SimpleNamespace as NS

import engine
import live
import main
import petview
import swann
from test_hierarch import labels, tick
from test_zhcn import choose
from tests071 import row


def sample(
    tables,
    t,
    slot=0,
    p=0,
    land=8,
    flying=2,
    done=2,
    pending=True,
    malformed=False,
    other=False,
    no_land=False,
):
    def pair(own, ally=0):
        return (own, ally, 0, 0) if slot == 0 else (ally, own, 0, 0)

    names = b"5-S2-1-7\0Swann\0" + bytes(22) + b"5-S2-1-8\0Raynor\0"
    units = {
        "SCV": pair(20, 15),
        "CommandCenter": pair(1, 1),
        "FactoryFlying": pair(flying, 6),
        "FactoryTechReactor": pair(9, 2),
        "FactoryReactor": pair(2),
        "FactoryTechLab": pair(4),
        "FactoryMengsk": pair(4),
        "SIFactory": pair(7),
        "EngineeringBay": pair(1),
        "Goliath": pair(12),
    }
    if not no_land:
        units["Factory"] = pair(land, 18)
    buf = names + b"".join(row(k, v, pair(7), unit=True) for k, v in units.items())
    # 实测两种记录之间还有其他区段。若直接拼接，最后一座建筑同时命中两种
    # 步长，会被 probe.records 当成歧义项安全跳过。这里模拟一小段表间隔。
    buf += bytes(64)
    entries = {
        "PlayerCommander": pair(1, 1),
        "SwannCommander": pair(1),
        "RaynorCommander": pair(0, 1),
        "UnlockFireSuppressionSystem": pair(1),
        "DualFusionWelders": pair(1),
        "NeosteelFrame": pair(1),
        "DrakkenLaserDrillBFG": pair(1),
        "TerranVehicleAndShipWeaponsLevel1": pair(1),
    }
    if p:
        entries["CommanderPrestigeSwann" + live.PRESTIGE["Swann"][p - 1]] = pair(1)
    if p == 2:
        for extra in ("Armor", "Range", "AttackSpeed"):
            entries["CommanderPrestigeSwannTurrets" + extra] = pair(1)
    buf += b"".join(row(k, v) for k, v in entries.items())
    for i, (k, _, _) in enumerate(swann.TECH):
        complete = 2 if i == 0 and malformed else int(i < done)
        q = int(i == done and pending)
        buf += row(k, pair(complete, 1), pair(q), pair(31 * q))
    return live.read_frame(buf, {"5-S2-1-8" if other else "5-S2-1-7"}, tables, t)


def check_records(a):
    for slot in (0, 1):
        for p in range(4):
            f = sample(a.data, 70, slot, p)
            assert (f.cid, f.prestige) == ("Swann", p)
            assert f.workshop.factory == swann.Factories(8, 2)
            assert f.workshop.bay.states == (1, 1, 2, 0)
            assert f.workshop.bay.label() == "2/4"
            assert f.lines["vehicle_attack"].done == 1
            assert sample(a.data, 70, slot, p, other=True).workshop is None
            for land, air in ((0, 0), (10, 0), (7, 3), (0, 10), (0, 11), (11, 0)):
                f = sample(a.data, 71, slot, p, land, air, no_land=not land)
                assert f.workshop.factory.total == land + air
            for n in range(5):
                f = sample(a.data, 72, slot, p, done=n, pending=False)
                assert f.workshop.bay.label() == f"{n}/4"
    assert sample(a.data, 74, malformed=True).workshop.bay is None
    assert sample(a.data, 74, land=65535).workshop.factory is None
    assert swann.factories({}, 0) is None
    assert swann.engineering({}, 0) is None
    assert swann.factories({"Factory": [(5, 0, 0)]}, 0) is None
    assert swann.engineering({"HiSecAutoTracking": [(1, 0, 0)]}, 0) is None
    print(
        "P0-P3 both slots, landed/airborne 0/10/11, add-ons, ally, engineering 0-4, queue, cancelled, P2 extras OK"
    )


def send(a, t, created=None, pop=None, **opts):
    a.game_time = t
    f = sample(a.data, t, **opts)
    if created is not None:
        f.hostile = {(2, "Zergling"): (1, created)}
    if pop is not None:
        f.troops = replace(f.troops, supply=(0, pop, 0))
    a.apply_live(a._sync_token, f)


def check_session(a):
    choose(a, "Swann", 2)
    a._start_game(engine.GameSnapshot(5, "往日神庙-A"))
    if not a.collapsed:
        a._toggle_collapsed()
    try:
        assert labels(a, "factory_count") == ("—",)
        send(a, 6, p=2)
        assert a._speech == swann.PLANS
        assert labels(a, "factory_count") == ("×10",) and labels(a, "bay_count") == (
            "2/4",
        )
        assert tick(a, 10) != swann.PLANS and a._face == "normal"
        send(a, 36, p=2, land=0, flying=10, done=2, pending=False)
        assert "舰队" not in str(a._speech)
        send(a, 60, p=2, land=5, flying=6, done=3)
        assert a._speech[1] == "思旺舰队降临" and a._face == "normal", a._speech
        assert labels(a, "factory_count") == ("×11",)
        assert labels(a, "bay_count") == ("3/4",)
        assert tick(a, 63.99)[1] == swann.FLEET
        assert swann.FLEET not in str(tick(a, 64))
        assert "空转" in tick(a, 66)[1]
        send(a, 96, p=2, land=11, flying=0, done=4)
        assert swann.FLEET not in str(a._speech)
        assert labels(a, "bay_count") == ("4/4",) and labels(a, "factory_count") == (
            "×11",
        )
        # 同一局、旧时间戳或上局的数据都不能覆盖。
        a.apply_live(a._sync_token, sample(a.data, 65))
        a.apply_live(a._sync_token - 1, sample(a.data, 100))
        assert a._workshop.sample.factory.total == 11
        tick(a, 142)
        assert labels(a, "factory_count") == ("—",) and labels(a, "bay_count") == ("—",)
        send(a, 144, p=2, land=7, flying=4)
        assert swann.FLEET not in str(a._speech)
        a._toggle_collapsed()
        a.page(5)
        a.changed()
        assert "重工厂 11 座" in a.note.cget("text") and "消防系统" in a.note.cget(
            "text"
        )
        a._toggle_collapsed()
    finally:
        a._end_game()
    assert not a._workshop.sample and a._workshop.fleet_until is None
    a._start_game(engine.GameSnapshot(526, "往日神庙-A"))
    try:
        if not a.collapsed:
            a._toggle_collapsed()
        send(a, 527, p=2, flying=3, created=1)
        assert a._speech[0] == "red" and a._face == "wave"
        assert a._workshop.fleet_until is None
        assert swann.FLEET not in str(tick(a, 552))  # 仍有战术提醒
        send(a, 567, p=2, flying=3, created=15)  # 新增部队已清空
        assert a._speech[1] == swann.FLEET, a._speech
        send(a, 568, p=2, flying=1)
        assert swann.FLEET not in str(a._speech)
        a.game_time = 569
        a.apply_live(a._sync_token, live.Frame(569, None, cid="Swann", lines=None))
        assert labels(a, "factory_count") == ("—",)
    finally:
        a._end_game()
    print(
        "Tk live bridge: plans, 10 to 11 once for 4 seconds, stale, wrong token, tactics, alarm delay, restart OK"
    )


def check_switches(a):
    choose(a, "Swann", 2)
    a._start_game(engine.GameSnapshot(5, "往日神庙-A"))
    if not a.collapsed:
        a._toggle_collapsed()
    try:
        send(a, 6, land=10, flying=0, p=2)
        assert a._speech == swann.PLANS
        tick(a, 12)
        a.manual_player("commander")
        choose(a, "Artanis")
        send(a, 36, land=7, flying=4, p=2)
        assert a._workshop.fleet_until is None and not labels(a, "factory_count")
        choose(a, "Swann", 2)
        assert labels(a, "factory_count") == ("×11",)
        assert a._speech[1] == swann.FLEET and a._workshop.fleet_until == 40
        for cid, t in (("Fenix", 38), ("Karax", 40), ("Artanis", 45)):
            choose(a, cid)
            tick(a, t)
            choose(a, "Swann", 2)
            assert (swann.FLEET in str(a._speech)) == (t < 40)
            assert a._workshop.fleet_until == 40
        send(a, 50, land=2, flying=8, p=2)
        send(a, 55, land=0, flying=11, p=2)
        assert labels(a, "factory_count") == ("×11",)
        assert swann.FLEET not in str(a._speech)
    finally:
        a._end_game()

    for delta in (19, 20):
        a._start_game(engine.GameSnapshot(522, "往日神庙-A"))
        try:
            send(a, 522, p=2, created=1, pop=100)
            send(a, 527, p=2, created=1, pop=100, flying=3)
            assert a._speech[0] == "red" and a._workshop.fleet_until is None
            a.manual_player("commander")
            choose(a, "Karax")
            send(a, 552, p=2, created=15, pop=100 - delta, flying=3)
            assert a._face != "regroup" and swann.FLEET not in str(a._speech)
            choose(a, "Swann", 2)
            if delta == 19:
                assert not a._loss.until and a._speech[1] == swann.FLEET
            else:
                assert a._face == "regroup" and a._loss.until == 556
                assert a._speech[1] == "战损 · 减员≥20人口"
                assert a._workshop.fleet_until is None
                assert "战损" in tick(a, 555.99)[1]
                assert tick(a, 556)[1] == swann.FLEET
                assert a._face != "regroup" and a._workshop.fleet_until == 560
            assert swann.FLEET not in str(tick(a, 560))
            assert tick(a, 587)[0] == "red"
        finally:
            a._end_game()
        assert not a._loss.until and a._workshop.fleet_until is None
    print("Swann: switch back, 10/11 fleet once, 19/20 loss, four-second recovery and red priority OK")


def check_demo(a):
    for p in range(4):
        choose(a, "Swann", p)
        a.enter_demo()
        try:
            assert tick(a, 1378) == swann.PLANS
            assert a._face == "normal"
            assert labels(a, "factory_count") == ("×10",)
            assert tick(a, 1384)[1] == swann.FLEET
            assert (
                tick(a, 1388)[1].startswith("战损") and a._face == "regroup"
            )
            assert "空转" in tick(a, 1392)[1] and a._face == "idle"
            assert "快升好了" in tick(a, 1394)[1]
            assert "反隐" in tick(a, 1397)[2] and a._face == "wave"
            assert "左上" in tick(a, 1412)[1] and "右下" in a._speech[1]
            if p != 3:
                continue
            for sizes in [
                (50,) * 4,
                (200,) * 4,
                (100,) * 4,
                (145,) * 4,
                (125, 170, 60, 150),
                (150, 50, 175, 125),
            ]:
                for key, val in zip(petview.SIZES, sizes):
                    a.zoom_vars[key].set(val)
                a.resize_pet()
                for t in [1378, 1384, 1388, 1392, 1397]:
                    tick(a, t)
                    L = a.pet_layout()
                    for tag in (
                        "factory_count",
                        "bay_count",
                        "speech",
                        "time",
                        "avatar",
                        "dial",
                    ):
                        x, y, X, Y = a.pet.bbox(tag)
                        assert min(x, y) >= -1 and X <= L.w + 1 and Y <= L.h + 1, (
                            sizes,
                            tag,
                            (x, y, X, Y),
                            L,
                        )
                    assert labels(a, "speech_text") == a._speech[1:]
                tick(a, 1382)
                for x, y, key in (
                    (150, 24, "落地"),
                    (128, 52, "消防"),
                    (161, 74, "车船武器"),
                    (161, 89, "车船护甲"),
                ):
                    a.on_pointer(NS(x=L.gx + x * L.g, y=L.gy + y * L.g))
                    assert key in str(a._speech), (key, a._speech)
                assert tick(a, 1397)[0] == "red"
                a.hover_pet(False)
        finally:
            a.toggle_demo()
    print(
        "Four portraits, research, dual lanes, detection priority, hit targets, six size combinations OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(voice=False, sound=False)
    try:
        check_records(app)
        check_session(app)
        check_switches(app)
        check_demo(app)
    finally:
        app.shutdown()
