"""合成双槽关键帧，实测 Tk 显示。不读取本机游戏和玩家设置。"""

import ctypes
from types import SimpleNamespace as Event

from PIL import Image

import abathur
import engine
import evolution_ui
import live
import main
import petview
from test_hierarch import labels, tick
from test_zhcn import choose
from tests071 import row


def sample(
    tables,
    p=0,
    slot=0,
    t=720,
    *,
    up=2,
    down=1,
    air=2,
    ally=False,
    anchor=True,
    duplicate="",
    extra="",
):
    def pair(x, y=0):
        return (y, x, 0, 0) if slot else (x, y, 0, 0)

    names = b"5-S2-1-7\0Abathur\0" + bytes(22) + b"5-S2-1-8\0Fenix\0"
    # 队友和敌方字段刻意与本人不相同。进化茧和共生体不是成体。
    units = {
        "Drone": 22 if anchor else 0,
        "Hatchery": 1 if anchor else 0,
        "Brutalisk": up,
        "BrutaliskBurrowed": down,
        "HotSLeviathan": air,
        "Leviathan": 8,
        "LeviathanCocoon": 1,
        "BrutaliskCocoonRoachVile": 1,
        "AbathurSymbioteBrutalisk": 6,
        "AbathurSymbioteLeviathan": 4,
        "BrutaliskPlacement": 1,
    }
    raw = names + b"".join(
        row(k, pair(v, 8)[:2] + (15, 16), unit=True)
        for k, v in units.items()
        if v is not None
    )
    if duplicate:
        raw += row(duplicate, pair(1), unit=True)
    rec = {
        "PlayerCommander": pair(1, 1),
        "AbathurCommander": pair(1),
        "FenixCommander": pair(0, 1),
        "ZergMissileWeaponsLevel1": pair(1),
        "ZergFlyerWeaponsLevel1": pair(1),
    }
    if p:
        rec["CommanderPrestigeAbathur" + ("Biomass", "DeepTunnel", "UltEvo")[p - 1]] = (
            pair(1)
        )
    if extra:
        rec["CommanderPrestigeAbathur" + extra] = pair(1)
    raw += bytes(64) + b"".join(row(k, v) for k, v in rec.items()) + bytes(64)
    return live.read_frame(raw, {"5-S2-1-8" if ally else "5-S2-1-7"}, tables, t)


def records(tables):
    for slot in (0, 1):
        for p in range(4):
            f = sample(tables, p, slot)
            assert f.cid == "Abathur" and f.prestige == p and f.lines is not None, f
            other = sample(tables, p, slot, ally=True)
            assert (
                other.ally == "Abathur"
                and other.ally_p == p
                and other.evolutions is None
            )
            if p == 1:
                assert f.evolutions is None
                continue
            assert f.evolutions == abathur.Roster(p, 3, 2), f
            above = sample(tables, p, slot, up=3, down=0)
            below = sample(tables, p, slot, up=0, down=3)
            assert above.evolutions == below.evolutions == f.evolutions
            assert (
                above.troops.supply == f.troops.supply == below.troops.supply == (6, 4)
            )
            assert sample(
                tables, p, slot, up=None, down=None, air=None
            ).evolutions.lamps == (0, 0)
            assert sample(tables, p, slot, anchor=False).evolutions is None
            assert sample(tables, p, slot, duplicate="Brutalisk").evolutions.lamps == (
                None,
                2,
            )
            assert sample(tables, p, slot, air=65535).evolutions.lamps == (3, None)
    f = sample(tables, 3, 1, up=4, down=1, air=8, extra="UltEvoLevel15")
    assert (
        f.evolutions.lamps == (3, 3)
        and f.evolutions.detail() == "莽兽 5 只　·　利维坦 8 只"
    )
    assert sample(tables, 0, air=4).evolutions.lamps == (3, None)
    assert sample(tables, 2, extra="UltEvo").evolutions is None
    assert sample(tables, 0, extra="Unknown").evolutions is None
    assert sample(tables, 2, extra="DeepTunnelLevel12").prestige == 2
    assert abathur.measure({"Drone": [()] * 4}, 0, 2) is None
    assert abathur.measure({}, 9, 0) is None
    print(
        "Abathur: owner/ally, P0-P3, burrow, cocoon/symbiote exclusion, sparse/duplicate, P3 overflow OK"
    )


def light_test():
    for pose in ("normal", "wave", "idle", "regroup"):
        with Image.open(engine.DATA / "crew" / ("abathur-" + pose + ".png")) as im:
            alpha = im.getchannel("A")
            assert alpha.getextrema() == (0, 255)
            box = alpha.point([0] * 112 + [255] * 144).getbbox()
            assert box and min(box) > 0 and box[2] < im.width and box[3] < im.height, (
                pose,
                box,
                im.size,
            )
    for left in range(4):
        for right in range(4):
            image = evolution_ui.rack(left, right)
            for j, count in enumerate((left, right)):
                for i in range(3):
                    r, g, b, _ = image.getpixel(((18 + 30 * i + 100 * j) * 5, 10 * 5))
                    if i >= count:
                        assert max(r, g, b) < 120
                    elif j:
                        assert b > r + 70
                    else:
                        assert r > b + 70
    assert evolution_ui.rack(None, None).tobytes() != evolution_ui.rack(0, 0).tobytes()
    print("Alpha bounds, all 16 light configurations and unknown marker OK")


def widgets(a):
    for p in range(4):
        choose(a, "Abathur", p)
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
                for t, pose in [
                    (1378, "normal"),
                    (1386, "regroup"),
                    (1390.3, "idle"),
                    (1394.5, "idle"),
                    (1397, "wave"),
                    (1412, "wave"),
                ]:
                    speech = tick(a, t)
                    assert a._face == pose, (a._face, t, p)
                    if t == 1397:
                        assert "反隐" in speech[2], speech
                    if t == 1386:
                        assert "没什么" in speech[2], speech
                    if t == 1390.3:
                        assert "宿主" in speech[2], speech
                    if t == 1394.5:
                        assert "快升好了" in speech[1] and "即将完成" in speech[2], (
                            speech
                        )
                    l = a.pet_layout()
                    assert bool(a.pet.find_withtag("evolutions")) == (p != 1)
                    for tag in ("avatar", "speech", "time", "dial") + (
                        ("evolutions",) if p != 1 else ()
                    ):
                        x, y, w, h = a.pet.bbox(tag)
                        assert min(x, y) >= -1 and w <= l.w + 1 and h <= l.h + 1, (
                            sizes,
                            tag,
                            a.pet.bbox(tag),
                            l,
                        )
                    assert labels(a, "speech_text") == speech[1:], (
                        sizes,
                        labels(a, "speech_text"),
                        speech,
                    )
                if p != 1:
                    tick(a, 1378)
                    for i, x in enumerate((18, 48, 78, 118, 148, 178)):
                        a.on_pointer(Event(x=l.gx + x * l.g, y=l.gy + 100 * l.g))
                        assert ("莽兽 2" if i < 3 else "利维坦 1") in a._speech[1], (
                            p,
                            sizes,
                            a._speech,
                        )
                    assert "反隐" in tick(a, 1397)[2]
                    a.hover_pet(False)
        finally:
            a.toggle_demo()
    print(
        "Tk: four poses, four prestiges, six zoom combinations, hover, danger priority and countdown OK"
    )


def session(a):
    choose(a, "Abathur", 3)
    a._start_game(engine.GameSnapshot(720, "往日神庙-A"))
    a.apply_live(a._sync_token, sample(a.data, 3, 1, air=7))
    assert abathur.visible(a).air == 7
    assert "利维坦 7 只" in a.plan("Abathur", 3, None, None, None)[1]
    a.apply_live(a._sync_token + 1, sample(a.data, 3, 1, 721, air=0))
    assert abathur.visible(a).air == 7
    a.game_time = 721
    a.apply_live(a._sync_token, sample(a.data, 3, 1, 721, up=0, down=1, air=0))
    assert abathur.visible(a).lamps == (1, 0)
    for t in (720, 766.1, float("nan")):
        a.game_time = t
        assert abathur.visible(a).lamps == (None, None)
    a.game_time = 766
    assert abathur.visible(a).lamps == (1, 0)
    a._end_game()
    assert a._evolutions is None and abathur.visible(a) is None
    print("Session: wrong token, losses, expiry, clock rollback, game reset OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        records(a.data)
        light_test()
        widgets(a)
        session(a)
    finally:
        a.shutdown()
