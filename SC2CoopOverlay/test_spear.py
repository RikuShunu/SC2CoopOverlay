"""亚顿之矛分槽、冷却和挂件测试。用两位玩家的合成记录，脚本不读取用户存档。"""

from struct import pack, pack_into
from types import SimpleNamespace as NS
import ctypes

import engine, live, main, spear, hierarch
from tests071 import row
from test_hierarch import labels, tick
from test_zhcn import choose


def obj(slot, energy, base, short=False):
    o = slot + 1
    x = bytearray(560)
    pack_into("<I", x, 0, (11 + base) << 18 | 1)
    x[8:20] = pack("<HB", 4452, o) * 2 + bytes(4) + b"\x40\x41"
    x[63:65] = bytes([o, o])
    x[223:235] = b"\x01\x09\0SOACaster"
    j = 286 if short else 290
    x[j - 34 : j - 30] = bytes((255, 255, 2, 0))
    pack_into("<I", x, j - 16, round(energy * 4096))
    x[j : j + 48] = spear.MODIFIERS
    x[j + 172 : j + 176] = b"   \x0b"
    pack_into("<11I", x, j + 176, *range(base, base + 11))
    return bytes(x)


def cd(slot, tag, key, left, period):
    header = bytearray(39)
    pack_into("<I", header, 0, tag)
    header[8:11] = header[19:22] = pack("<HB", 885, slot + 1)
    header[36:] = pack("<BH", 1, len(key))
    return bytes(header) + key + pack("<II", int(left * 65536), period * 65536)


def snapshot(tables, slot, p, missing=False, duplicate=False, wrong=False):
    def own(v):
        return (v, 0, 0, 0) if slot == 0 else (0, v, 0, 0)

    prefix = b"5-S2-1-1\0Artanis\0" + bytes(22) + b"5-S2-1-2\0Karax\0"
    units = b"".join(
        row(k, own(1), unit=True)
        for k in ("SoACasterArtanis", "Dragoon", "Zealot", "Nexus", "Gateway", "Probe")
    )
    records = {
        "ArtanisCommander": own(1),
        "KaraxCommander": ((0, 1, 0, 0) if slot == 0 else (1, 0, 0, 0)),
        "PlayerCommander": (1, 1, 0, 0),
        "SOAOrbitalStrike": own(1),
        "MasteryArtanisStartingAndMaxSoAEnergy": own(30),
        "SOASuperShield": own(1),
    }
    if p:
        records["CommanderPrestigeArtanis" + live.PRESTIGE["Artanis"][p - 1]] = own(1)
    b = prefix + units + b"".join(row(k, v) for k, v in records.items())
    b += (
        obj(1 - slot, 200, 110)
        + cd(1 - slot, 117, spear.ORB, 3, 30)
        + cd(1 - slot, 120, spear.TARGET, 0, 90)
    )
    b += obj(slot, 22.75, 10, slot == 1)
    if duplicate:
        b += obj(slot, 21, 80)
    b += cd(slot, 17, spear.ORB, 4, 30)
    if not missing:
        b += cd(1 - slot if wrong else slot, 20, spear.TARGET, 21, 90)
    return live.read_frame(b, {"5-S2-1-1"}, tables, 90)


def check(a):
    for slot in [0, 1]:
        for p in range(4):
            f = snapshot(a.data, slot, p)
            assert f.cid == "Artanis" and f.prestige == p and f.spear.p == p, f
            s = f.spear
            assert s.energy == 22.75 and s.maximum == 290 and s.orbital == 4
            state = spear.read(p, s, 0)
            assert len(state.skills) == 1 + (p >= 2)
            if p == 3:
                assert s.shield == 21
                assert [x.compact() for x in state.skills] == ["冷却 0:21", "回能 1:37"]
                assert spear.read(p, s, 21).skills[0].seconds == 0
            elif p == 2:
                assert (
                    state.skills[0].key == "field"
                    and state.skills[0].compact() == "回能 0:08"
                )
                assert spear.read(p, s, 8).skills[0].seconds == 0
            assert spear.read(p, s, 45).age == 45
            for age in (-0.5, 45.01):
                assert all(v.seconds is None for v in spear.read(p, s, age).skills)
            assert spear.read((p + 1) % 4, s, 0).energy is None
        assert snapshot(a.data, slot, 3, duplicate=True).spear is None
        for opt in ("missing", "wrong"):
            missing = snapshot(a.data, slot, 3, **{opt: True}).spear
            assert missing.shield is None
            assert spear.read(3, missing, 4).skills[0].compact() == "—"
    assert spear.read(3, spear.Sample(3, 199, 200, 30, 180), 33).energy == 200
    assert spear.limit("shield", 25, 24, 1).compact() == "回能 0:04"
    assert spear.limit("shield", 25, 0, 90).compact() == "冷却 1:30"
    assert spear.limit("orb", 50, 50, 0).seconds == 0
    data = {"unit": {"SoACasterArtanis": [(1, 0, 0), (0, 0, 0)]}, "entry": {}}
    raw = obj(0, 50, 10) + cd(0, 11, spear.ORB, 4, 30)
    similar = cd(0, 12, spear.FIELD + b"Dummy", 1, 1)
    field = cd(0, 12, spear.FIELD, 1, 1)
    assert spear.measure(raw + similar, data, 0, 2).field == 0
    assert spear.measure(raw + field, data, 0, 2).field == 1
    assert spear.measure(raw + field * 2, data, 0, 2).field is None
    print(
        "Two owners, four prestiges, stale data, cooldown vs energy, duplicate, missing and wrong links OK"
    )
    for p in (2, 3):
        choose(a, "Artanis", p)
        a._start_game(engine.GameSnapshot(90, "往日神庙-A"))
        try:
            if not a.collapsed:
                a._toggle_collapsed()
            a.apply_live(a._sync_token, snapshot(a.data, 1, p))
            assert labels(a, "adun_energy") == ("22",)
            assert labels(a, "adun_skill")[0] == ("冷却 0:21" if p == 3 else "回能 0:08")
            assert "亚顿之矛" in a.note.cget("text")
            L = a.pet_layout()
            x0, y0 = hierarch.rail_origin(L)
            for x, name in (
                (50, "亚顿之矛"),
                (140, ("投射能量场" if p == 2 else "护盾超载")),
                (231, "轨道轰炸"),
            ):
                a.on_pointer(NS(x=x0 + x * L.g, y=y0 + 12 * L.g))
                assert name in a._speech[1], a._speech
            a.hover_pet(False)
            tick(a, 93)
            first = labels(a, "adun_skill")
            tick(a, 93)
            assert labels(a, "adun_skill") == first
            tick(a, 136)
            assert labels(a, "adun_skill") == ("—", "—") and labels(
                a, "adun_energy"
            ) == ("—",)
        finally:
            a._end_game()
            assert not a.pet.find_withtag("adun") and not a._spear
    print("P2/P3 Tk icons, countdown, hover, pause, reset OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False)
    try:
        check(app)
    finally:
        app.shutdown()
