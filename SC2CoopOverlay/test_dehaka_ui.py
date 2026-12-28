"""从双槽原始记录到实际挂件。运行时不访问游戏或个人配置。"""

import ctypes
from dataclasses import replace
from types import SimpleNamespace as NS

import dialogue
import engine
import live
import main
import petview
import primal
import primal_ui
import temple_clock
from test_hierarch import labels, tick
from test_primal_pack import data, timer, zone
from test_switching import send
from test_zhcn import choose
from tests071 import row


def sample(a, slot, p, t, stages=(1, 3), timers=(18, 40, None)):
    def at(n, other=0):
        return (other, n, 0, 0) if slot else (n, other, 0, 0)

    h = b"5-S2-1-7\0Dehaka\0" + bytes(40) + b"5-S2-1-8\0Artanis\0" + bytes(110)
    entries = {
        "PlayerCommander": at(1, 1),
        "DehakaCommander": at(1),
        "ArtanisCommander": at(0, 1),
        "CommanderLevel": at(15, 13),
        "DehakaPrimalWeaponsLevel1": at(1, 0),
        "DehakaPrimalArmorLevel1": at(0, 1),
    }
    units = {key: at(cells[slot][0]) for key, cells in data(slot)["unit"].items()}
    if p:
        entries["CommanderPrestigeDehaka" + live.PRESTIGE["Dehaka"][p - 1]] = at(1)
    for i, key in enumerate(("DehakaCoop", "DehakaCoopClone")):
        units[key] = at(int(stages[i] is not None and (not i or p == 3)))
        for k in (2, 3):
            entries[key + "Stage" + str(k)] = at(int((stages[i] or 0) >= k), 1)
    h += b"".join(row(key, v, unit=True) for key, v in units.items()) + bytes(64)
    h += b"".join(row(key, v) for key, v in entries.items()) + bytes(64)
    sections = [
        zone(b"".join(timer(i, v, 240) for i, v in enumerate(values) if v is not None))
        for values in (timers, (1, 1, 1))
    ]
    h += b"".join(sections[::-1] if slot else sections)
    f = live.read_frame(h, {"5-S2-1-7"}, a.data, t)
    other = live.read_frame(h, {"5-S2-1-8"}, a.data, t)
    assert other.cid == "Artanis" and other.growth is other.pack is None
    assert f.cid == "Dehaka" and f.prestige == p and f.slot == slot, (p, f)
    return f


def field(a):
    return labels(a, "primal_text")


def height(a, tag):
    b = a.pet.bbox(tag)
    return b[3] - b[1]


def point(a, x, y=100):
    l = a.pet_layout()
    return NS(x=round(l.gx + l.g * x), y=round(l.gy + l.g * y))


def frames(a):
    for slot in range(2):
        for p in (3, 2, 1, 0):
            # 下面还会送入真实神庙分支信号，必须让地图识别与该信号相符。
            a._start_game(engine.GameSnapshot(522, "往日神庙"))
            if not a.collapsed:
                a._toggle_collapsed()
            try:
                f = sample(a, slot, p, 522)
                send(a, f)
                assert not a.demo and a._current_commander()["id"] == "Dehaka"
                assert (
                    a._current_prestige_index() == p
                    and len(a._bars) == 1
                    and a._bars[0][:2] == ("attack", 1)
                ), a._bars
                assert len(a.pet.find_withtag("avatar")) == 1 + (p == 3)
                if p == 3:
                    assert f.growth == (1, 3) and field(a) == ("1–5", "10+"), (
                        f.growth,
                        field(a),
                    )
                    assert height(a, "dehaka") < height(a, "zweihaka")
                    a.on_pointer(point(a, 145))
                    assert "泽哈卡" in a._speech[1], a._speech
                    a._clear_hover()
                    send(a, sample(a, slot, p, 532, (2, None)))
                    assert field(a) == ("6+", "10+")
                    send(a, sample(a, slot, p, 543, (3, 1)))
                    assert field(a) == ("10+", "10+")
                    send(a, replace(f, t=550, slot=1 - slot, growth=(1, 1)))
                    assert a._live_time == 543
                    tick(a, 567.01)
                    assert field(a) == ("10+", "—"), field(a)
                    tick(a, 589)
                    assert field(a) == ("—", "—")
                    a.task_inputs["Dehaka", "left_level"] = "15"
                    a.task_inputs["Dehaka", "right_level"] = "1"
                    tick(a, 590)
                    assert field(a) == ("Lv.15", "Lv.1") and height(
                        a, "dehaka"
                    ) > height(a, "zweihaka")
                    assert "手选 15 级" in a.note.cget("text")
                if p == 2:
                    assert field(a) == ("18", "40", "—"), (f.pack, field(a))
                    assert [
                        r.catch for r in primal.visible(a, a.wave_view(), [], "").rows
                    ] == [True, False, None]
                    a.on_pointer(point(a, 37))
                    assert "格里维格" in a._speech[1]
                    a._clear_hover()
                    assert primal_ui.click(a, point(a, 160))
                    assert field(a)[2] == "手240", field(a)
                    send(a, sample(a, slot, 0, 524))
                    assert field(a)[2] == "手238"
                    assert (
                        primal_ui.click(a, point(a, 160), undo=True)
                        and field(a)[2] == "—"
                    )
                    a.cast("pack1")
                    tick(a, 526)
                    assert field(a)[1] == "手238", field(a)
                    a.cast("undo")
                    assert field(a)[1] == "36"
                    tick(a, 567.01)
                    assert field(a) == ("—", "—", "—")
                    a.cast("pack1")
                    choose(a, "Kerrigan")
                    assert not a.pet.find_withtag("primal")
                    choose(a, "Dehaka", 2)
                    assert field(a)[1] == "手240"
                    a.cast("undo")
                    # 活动波占住表盘时，图腾看紧跟着的下一波，而不是全部转灰。
                    signal = temple_clock.Pattern("往日神庙-A", 1, 1, 2, 15)
                    send(a, replace(sample(a, slot, p, 1200), temple_signal=signal))
                    tick(a, 1217)
                    v = a.wave_view()
                    assert v.active and v.upcoming and v.upcoming["t"] == 1219, v
                    assert [r.catch for r in primal.visible(a, v, [], "").rows] == [
                        True,
                        False,
                        None,
                    ]
                if p < 2:
                    assert len(field(a)) >= 2 and not primal_ui.click(a, point(a, 38))
            finally:
                a._end_game()
            assert not a._primal.pack.manual and a._primal.stages(522) == (None, None)
    print(
        "Dehaka: two binary player slots, own upgrades, manual correction, freshness, adjacent waves and resets OK"
    )


def demo(a):
    choose(a, "Dehaka", 3)
    a.enter_demo()
    try:
        for p in range(4):
            choose(a, "Dehaka", p)
            a._nag.clear()
            for t, face in [
                (1378, "normal"),
                (1382, "normal"),
                (1386, "regroup"),
                (1390, "idle"),
                (1397, "wave"),
                (1412, "wave"),
            ]:
                msg = tick(a, t)
                assert (
                    a._face == face and a.pet.bbox("avatar") and a.pet.bbox("dial")
                ), (p, t, a._face)
                if t == 1378 and p < 2:
                    assert "候选" in field(a) and field(a)[2] == (
                        "友军减冷却" if p else "灵能爆发"
                    )
                if t == 1386:
                    assert msg[1] == dialogue.LOSS_TITLE and "精华" in msg[2]
                if t == 1397:
                    assert msg[0] == "red" and "15" in msg[1]
                if t in (1378, 1382) and p == 3:
                    assert (height(a, "dehaka") > height(a, "zweihaka")) == (t == 1378)
        for z, actor, gauge, bubble in [
            (50, 50, 50, 50),
            (100, 100, 100, 100),
            (145, 200, 50, 150),
            (200, 50, 150, 50),
        ]:
            for key, v in zip(petview.SIZES, (z, actor, gauge, bubble)):
                a.zoom_vars[key].set(v)
            a.resize_pet()
            for p in (2, 3, 0, 1):
                choose(a, "Dehaka", p)
                for t in (1378, 1382, 1386, 1390, 1397):
                    a._nag.clear()
                    tick(a, t)
                    l = a.pet_layout()
                    for tag in ("avatar", "dial", "primal", "speech"):
                        x, y, u, v = a.pet.bbox(tag)
                        assert min(x, y) >= -1 and u <= l.w + 1 and v <= l.h + 1, (
                            z,
                            actor,
                            gauge,
                            bubble,
                            p,
                            t,
                            tag,
                            (x, y, u, v),
                            l,
                        )
                    for pos in (30, 94, 160):
                        e = point(a, pos)
                        found = primal_ui.hit(l, e.x, e.y, len(a._bars), p, True)[0]
                        assert found == (
                            -2 - (pos // 64)
                            if p == 2
                            else (-3 if pos < 98 else -4)
                            if p == 3
                            else -2
                        )
    finally:
        a.toggle_demo()
    print(
        "Dehaka: four prestiges, gestures and priority, 80 scaled scenes and 240 hit tests OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False, auto_commander=True, auto_army=True)
    try:
        frames(a)
        demo(a)
    finally:
        a.shutdown()
