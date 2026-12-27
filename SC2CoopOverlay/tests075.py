"""雷诺分槽、能量上限、面板速度、布局和头像测试。所有测试数据手工生成。"""

import ctypes
from struct import pack_into
import main, engine, live, raynor, bridge
from tests071 import row


def orbital(owner, ident, mana, version=155):
    off = 63 if version == 155 else 62
    b = bytearray(1100)
    pack_into("<I", b, 0, (ident << 18) | 2)
    pack_into("<HBHB", b, 8, version, owner, version, owner)
    b[18:22] = b"\x40\x49\x00\x18"
    b[off : off + 2] = bytes([owner]) * 2
    pack_into("<II", b, off + 12, 2048 + 4096 * ident, 2048 + 4096 * 12)
    pos = off + 498
    pack_into("<I", b, pos, mana)
    b[pos + 16 : pos + 16 + len(raynor.MODS)] = raynor.MODS
    return bytes(b)


def fixture(d, p, slot=1, values=(0, 819199, 819200), flying=0):
    prefix = b"5-S2-1-1\0Raynor\0" + bytes(28) + b"5-S2-1-2\0Tychus\0"
    own = lambda n, o=0: (n, o, 5, 1) if slot == 0 else (o, n, 5, 1)
    units = dict(
        SCV=20,
        OrbitalCommand=3,
        OrbitalCommandFlying=flying,
        VikingFighter=3,
        VikingAssault=3,
        Banshee=4,
        Battlecruiser=6,
        DuskWing=5,
        HyperionVoidCoop=1,
        Marine=28,
        CommandCenter=2,
    )
    body = b"".join(row(k, own(n, 6), own(4), unit=True) for k, n in units.items())
    rows = {
        "RaynorCommander": own(1)[:2],
        "TychusCommander": own(0, 1)[:2],
        "PlayerCommander": (1, 1),
        "foo": (0, 1),
        "bar": (1, 0),
    }
    if p:
        rows["CommanderPrestigeRaynor" + live.PRESTIGE["Raynor"][p - 1]] = own(1)[:2]
    data = prefix + body + b"".join(row(k, (*n, 0, 0)) for k, n in rows.items())
    data += b"".join(orbital(slot + 1, i + 1, mana) for i, mana in enumerate(values))
    data += orbital(2 - slot, 4, 819200)
    return live.read_frame(data, {"5-S2-1-1"}, d, 600)


def check():
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg["sound"] = False
    try:
        d = a.data
        for p in range(4):
            for slot in range(2):
                f = fixture(d, p, slot)
                assert f.prestige == p and f.ray == raynor.State(3, 1, 60), f
        for values in ((600,), (820000, 819200, 100), (819200,) * 4):
            assert fixture(d, 0, values=values).ray == raynor.State(3, None, 60)
        assert fixture(d, 2, flying=2).ray == raynor.State(5, None, 60)
        assert fixture(d, 3, values=(100, 0, 819199)).ray.full == 0
        assert fixture(d, 3, values=(819200,) * 3).ray.full == 3
        assert raynor.individual_energy(orbital(2, 1, 819200, 154), 1, 1) == (819200,)
        assert raynor.individual_energy(orbital(2, 1, 819200) * 2, 1, 2) == None
        assert raynor.individual_energy(orbital(2, 1, 819200), 0, 1) == None
        assert raynor.measure(b"", {}, 0) == raynor.State()
        assert raynor.measure(b"", {"SCV": [(12, 0, 0)]}, 0) == raynor.State(0, 0, 0)
        a._start_game(engine.GameSnapshot(600, "往日神庙-B"))
        a.apply_live(a._sync_token, fixture(d, 3))
        assert (
            a._current_commander()["id"] == "Raynor"
            and a._current_prestige_index() == 3
        )
        a._toggle_collapsed()

        def values():
            return [
                a.pet.itemcget(i, "text") for i in a.pet.find_withtag("readout_text")
            ]

        def select(p):
            a.prestige_combo.current(p)
            a._on_combo_changed()

        assert values() == ["3", "1", "+60%"], values()
        select(1)
        assert not values() and "orbitals" not in a.cells
        for p in [0, 2]:
            select(p)
            assert values() == ["3", "1"]
        select(3)
        for z, actor, gauge, bubble in [
            (50, 50, 50, 50),
            (75, 175, 150, 125),
            (100, 100, 100, 100),
            (160, 100, 100, 100),
            (200, 200, 200, 200),
            (150, 50, 200, 50),
        ]:
            a.cfg.update(
                pet_zoom=z, pet_actor=actor, pet_gauge=gauge, pet_bubble=bubble
            )
            a.changed()
            L = a.pet_layout()
            for key in (
                "readout_text",
                "time_text",
                "avatar",
                "bay",
                "dial",
                "speech_text",
            ):
                for item in a.pet.find_withtag(key):
                    x, y, r, b = a.pet.bbox(item)
                    assert -1 <= x < r <= L.w + 1 and -1 <= y < b <= L.h + 1, (
                        key,
                        L,
                        x,
                        y,
                        r,
                        b,
                    )
        for i, x in enumerate((48, 94, 156)):
            idx, over = bridge.hit(x, 98, 4, True, True)
            assert idx == -2 - i and not over
        a.game_time = 646
        a.changed()
        assert values() == ["—", "—", "—"]
        a.task_inputs.update(
            {
                ("Raynor", "orbitals"): "5",
                ("Raynor", "charged"): "6",
                ("Raynor", "starport"): "100",
            }
        )
        a.changed()
        assert values() == ["5", "—", "+100%"]
        a.task_inputs["Raynor", "charged"] = "0"
        a.changed()
        assert values() == ["5", "0", "+100%"]
        a.game_time = 648
        a._loss.until = 656
        a.changed()
        assert a._face == "wave"
        a._loss.until = 680
        a.game_time = 673
        a.changed()
        assert a._face == "regroup" and "战损" in a._speech[1]
        a.game_time = 681
        a.changed()
        assert a._face == "normal"
        a._end_game()
        assert not values() and a._raynor == raynor.State() and not a.task_inputs
        print(
            "v075 counts, energy validation, player slots, P0–P3, 6 sizes, priority and reset OK"
        )
    finally:
        a.shutdown()


if __name__ == "__main__":
    check()
