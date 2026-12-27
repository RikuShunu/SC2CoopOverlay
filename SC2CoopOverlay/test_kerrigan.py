"""手造两槽关键帧，覆盖网络时间区间、技能、鼠标和切局。无在线依赖。"""

import ctypes
import struct
from types import SimpleNamespace
import engine, main, live, kerrigan as k, queen
from tests071 import row


def fake(tables, p=2, me=0, total=4, made=0, drops=0, fast=0, t=500, omega=True):
    header = b"5-S2-1-1\0Kerrigan\0" + bytes(28) + b"5-S2-1-2\0Abathur\0"

    def side(v, other=0):
        return (v, other, 0, 0) if me == 0 else (other, v, 0, 0)

    def unit(n, count, born):
        r = bytearray(row(n, side(count, 9), side(1, 2), unit=True))
        struct.pack_into("<4H", r, 1429 - 81, *side(born, 85))
        return bytes(r)

    data = header + b"".join(
        [
            unit("Drone", 18, 20),
            unit("K5Kerrigan", 1, 1),
            unit("NydusNetwork", total, total),
            unit("GreaterNydusWorm", min(1, made), made),
            unit("KerriganVoidCoopEconDrop1", 0, drops),
            unit("Overlord", 3, 4),
        ]
    )
    rows = {
        "PlayerCommander": (1, 1, 0, 0),
        "KerriganCommander": side(1),
        "AbathurCommander": side(0, 1),
        "VoidCoopGreaterNydusWorm": side(int(omega), 1),
        "K5Cooldowns": side(fast, 1),
        "SomeTestUpgrade": side(1),
    }
    if p:
        rows["CommanderPrestigeKerrigan" + live.PRESTIGE["Kerrigan"][p - 1]] = side(1)
    data += b"".join(row(key, val) for key, val in rows.items())
    return live.read_frame(data, {"5-S2-1-1"}, tables, t)


def timer_tests(d):
    for p in range(4):
        for me in (0, 1):
            frame = fake(d, p, me)
            assert (
                frame.prestige == p
                and frame.cid == "Kerrigan"
                and frame.ally == "Abathur"
            )
            assert frame.queen == k.Sample(4, 0, 0, False, True, 4), frame
            q = k.Tracker()
            q.observe(500, frame.queen)
            assert q.view(500, p, {}).worm == (None if p == 1 else "≈4/4")
    assert fake(d, omega=False).queen.exits is None
    assert k.measure({"unit": {}, "created": {}, "entry": {}}, 1) is None
    manual = {("Kerrigan", "network"): "3"}
    q = k.Tracker()
    v = lambda t: q.view(t, 3, {})
    assert v(220).worm == "—/—"
    assert v(235).alarm(14) == "吸收光环快好了"
    assert v(240).aura.label == "✓" and v(250).aura.label == "?"
    assert v(595).alarm(None) == "定身波快好了"
    assert "定身波" in v(600).alarm(None)
    assert not v(680).alarm(26) and "定身波" in v(680).alarm(21)
    q.observe(500, fake(d).queen)
    q.cast("worm", 506)
    assert v(507).worm == "≈3/4"
    q.observe(530, fake(d, made=2, drops=6).queen)
    assert q.view(530, 0, manual).worm == "2/3"
    assert q.view(567, 0, manual).worm == "3/3"
    assert v(530).worm == "≈2/4" and v(560).worm == "2–3/4"
    assert v(530).aura.source == "掉落估算"
    q.observe(560, fake(d, made=2, drops=10).queen)
    assert v(560).aura.hi == 90 and v(560).aura.lo == 42
    assert v(566).worm == "3–4/4" and v(590).worm == "≈4/4"
    assert v(606).worm == "—/—"
    q.karax = True
    assert v(560).worm == "≥2/4"
    q.karax = False
    q.observe(590, fake(d, made=2, total=3, drops=10).queen)
    assert v(590).worm == "—/3"
    q.observe(620, fake(d, made=2, total=3, drops=10).queen)
    assert v(650).worm == "≈3/3"
    q.observe(650, None)
    assert v(650).worm == "—/—"
    q.cast("worm", 651)
    assert q.view(652, 0, manual).worm == "2/3"
    assert q.view(711, 0, manual).worm == "3/3"
    q.cast("wave", 700)
    q.cast("aura", 702)
    assert v(703).wave.hi == 177 and v(703).aura.hi == 119
    q.observe(710, fake(d, fast=1).queen)
    assert (v(711).wave.lo, v(711).wave.hi) == (133, 169)
    q.cast("wave", 800)
    q.cast("aura", 800)
    assert v(800).wave.hi == 144 and v(800).aura.hi == 96
    assert q.view(800, 2, {("Kerrigan", "efficiency"): "未学"}).aura.hi == 120
    assert v(892).alarm(None) == "吸收光环快好了"
    assert v(896).alarm(None) == "吸收光环预计就绪"
    q.observe(891, k.Sample(2, 3, 10, True, False, 2))
    assert not v(892).alarm(22)
    q.cast("undo", 891)
    assert not q.cast_at and not q.manual
    q = k.Tracker()
    def measured(waits):
        return k.Sample(2, 0, 0, True, True, 2, None, waits)
    q.observe(600, measured((0, 0)))
    q.cast("worm", 601)
    q.observe(620, measured((0, 0)))
    assert v(620).worm == "2/2"
    q.observe(630, measured(None))
    assert v(630).worm == "≈2/2" and q.view(630, 0, manual).worm == "2/3"
    q.observe(650, measured((40, 0)))
    q.observe(680, measured(None))
    assert v(680).worm == "≈1/2" and v(690).worm == "≈2/2"
    q.cast("wave", 685)
    assert v(679).worm == "—/—" and v(679).wave.source != "点按计时"
    print(
        "Kerrigan: verified slots, prestiges, counts, uncertainty, hero, spells and calibration"
    )


def ui_tests(a):
    a._start_game(engine.GameSnapshot(500, "往日神庙-A"))
    a.apply_live(a._sync_token, fake(a.data, p=3, me=1, fast=1))
    assert (
        a._current_commander()["id"] == "Kerrigan" and a._current_prestige_index() == 3
    )
    a._toggle_collapsed()

    def press(x):
        l = a.pet_layout()
        e = SimpleNamespace(
            x=round(l.gx + x * l.g), y=round(l.gy + 100 * l.g), x_root=30, y_root=40
        )
        a._pet_down(e)
        a._pet_up(e)
        assert a.collapsed

    press(20)
    press(92)
    press(149)
    assert (
        k.visible(a).worm == "≈3/4"
        and k.visible(a).wave.hi == 144
        and k.visible(a).aura.hi == 96
    )
    a.game_time = 520
    a.apply_live(a._sync_token, fake(a.data, p=3, me=1, made=1, fast=1, t=520))
    assert k.visible(a).worm == "≈3/4"
    a._kerrigan.cast("undo", 520)
    for p in (0, 1, 2, 3):
        a.prestige_combo.current(p)
        a._on_combo_changed()
        a.changed()
        assert ("network" in a.cells) == (p != 1)
        for z, actor, g, b in (
            (50, 50, 50, 50),
            (100, 100, 100, 100),
            (75, 175, 150, 125),
            (160, 100, 100, 100),
            (200, 200, 200, 200),
            (150, 50, 200, 50),
        ):
            a.cfg.update(pet_zoom=z, pet_actor=actor, pet_gauge=g, pet_bubble=b)
            a.changed()
            l = a.pet_layout()
            for key in (
                "avatar",
                "dial",
                "bay",
                "time_text",
                "readout_text",
                "speech",
                "speech_text",
            ):
                for item in a.pet.find_withtag(key):
                    x, y, r, bot = a.pet.bbox(item)
                    assert -1 <= x < r <= l.w + 1 and -1 <= y < bot <= l.h + 1, (
                        key,
                        l,
                        x,
                        y,
                        r,
                        bot,
                        p,
                    )
            assert queen.hit(18, 100, 5, True, p == 1)[0] == (-3 if p == 1 else -2)
            assert queen.hit(149, 100, 5, True, p == 1)[0] == -4
    a._end_game()
    assert not a._kerrigan.cast_at and not a._kerrigan.raw and k.visible(a) is None
    print(
        "Kerrigan: verified concrete UI, 4 prestiges x 6 layouts, clickable status strip and reset"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg["sound"] = False
    try:
        timer_tests(a.data)
        ui_tests(a)
    finally:
        a.shutdown()
