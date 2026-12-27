"""真实 Tk 窗口。合成双方记录，不进入游戏，不写个人设置。"""

import ctypes
from dataclasses import replace
from types import SimpleNamespace

import couple
import couple_ui
import dialogue
import engine
import live
import main
import nuclear
import petview
from test_hh_systems import frame as fleet_blob, row
from test_hierarch import labels, tick
from test_horner_data import frame_blob
from test_switching import send, start
from test_zhcn import choose


def read(a, raw, t):
    frame = live.read_frame(raw, {"5-S2-1-7"}, a.data, t)
    assert frame.cid == "Horner"
    return frame


def thresholds():
    app = SimpleNamespace(game_time=0, demo=False)
    for p in range(4):
        tracker = couple.Tracker()

        def pair(m, h, measured=True, p=p):
            sides = (
                couple.Side(0, 60, None, h, measured),
                couple.Side(1, 60, None, m, measured),
            )
            return couple.State(p, True, sides)

        assert not pair(39, 40).matched and not pair(40, 39).matched
        assert not pair(39, 100).matched and not pair(100, 39).matched
        assert not pair(None, 80).matched and not pair(100, 100, False).matched
        assert not tracker.wedding(app, pair(39, 40), True)
        assert not tracker.wedding(app, pair(40, 40), False)
        assert tracker.shown_at is None
        both = pair(40, 40)
        assert both.matched and not both.full and tracker.wedding(app, both, True)
        app.game_time += 1
        assert tracker.wedding(app, both, True)
        assert not tracker.wedding(app, both, False)
        assert not tracker.wedding(app, both, True)
        app.game_time += 10
        assert not tracker.wedding(app, pair(100, 100), True)
    print("Horner wedding: 39/40, 40/39, missing, estimates, quiet 40/40, no replay OK")


def frames(a):
    for slot in range(2):
        for p in range(4):
            start(a)
            try:
                first = read(a, fleet_blob(slot, p), 522)
                send(a, first)
                assert (
                    a._current_commander()["id"] == "Horner"
                    and a._current_prestige_index() == p
                )
                assert not any("%" in t for t in labels(a, "bond_text"))
                assert a._couple.shown_at is None
                if p == 2:
                    assert labels(a, "squadron_text") == ("2", "0", "1", "5")
                    tick(a, 534.5)
                    assert labels(a, "squadron_text")[0] == "场8"
                f = read(a, frame_blob(slot, p), 536)
                # 两支队伍都够 100，只有估算或错位的帧仍不亮婚戒。
                send(
                    a, replace(f, couple=replace(f.couple, full=False, measured=False))
                )
                assert labels(a, "bond_text") == ("≈65%", "≈65%")
                assert a._couple.shown_at is None
                send(a, replace(f, t=537, slot=1 - slot))
                assert a._couple.shown_at is None and a._couple.at == 536
                send(a, replace(f, t=537))
                assert labels(a, "bond_text") == ("+65%", "+65%")
                # 542 秒双向红点正在预警。保持安静，清波后再次确认仍双满。
                assert a._couple.shown_at is None and a._speech[0] == "red"
                tick(a, 558)
                assert not a.pet.find_withtag("pair_full")
                near = read(a, frame_blob(slot, p, 20, ring=(40, 39)), 582)
                send(a, near)
                assert a._couple.shown_at is None
                t = 583
                just = read(a, frame_blob(slot, p, 20, ring=(40, 40)), t)
                send(a, just)
                assert labels(a, "bond_text") == ("+24%", "+24%")
                assert just.couple.measured and not just.couple.full
                assert a.pet.find_withtag("pair_full") and a._couple.shown_at == t, (
                    p,
                    t,
                    a._speech,
                )
                tick(a, t + 3.3)
                assert not a.pet.find_withtag("pair_full")
                send(a, replace(f, t=t + 5))
                assert a._couple.shown_at == t and not a.pet.find_withtag("pair_full")
                choose(a, "Horner", (p + 1) % 4)
                assert labels(a, "bond_text") == ("—", "—")
                choose(a, "Horner", p)
                tick(a, t + 50)
                assert labels(a, "bond_text") == ("+65%", "+65%")
                tick(a, t + 50.01)
                assert labels(a, "bond_text") == ("—", "—")
            finally:
                a._end_game()
            assert a._couple.shown_at is None
    print(
        "Horner live path: both slots × 4 prestiges, expiry, owner, stock, rings and reset OK"
    )


def point(a, x, y):
    l = a.pet_layout()
    return SimpleNamespace(x=round(l.gx + x * l.g), y=round(l.gy + y * l.g))


def priority(a):
    def begin(t=300):
        a._start_game(engine.GameSnapshot(t, "往日神庙-A"))
        if not a.collapsed:
            a._toggle_collapsed()

    contact = (nuclear.Contact(2, 1, 1, 1, 1),)
    for p in (0, 2):
        choose(a, "Karax")
        begin()
        try:
            # 自动识别与四秒后完成的升级在同一帧。切换过程中不能先用掉婚戒。
            raw = frame_blob(0, p, 20, ring=(40, 40))
            marker = b"ArtanisCommanderhB00"
            i = raw.index(marker) + len(marker)
            attack = row("HHVehicleAndShipWeaponsLevel1", (0,) * 4, (1, 0, 0, 0), (4, 0, 0, 0))
            f = read(a, raw[:i] + attack + raw[i:], 301)
            assert f.lines["attack"].left == 4
            send(a, f)
            assert "快升好了" in a._speech[1] and a._couple.shown_at is None
            tick(a, 306)
            assert a.pet.find_withtag("pair_full") and a._couple.shown_at == 306
            # 不能用 tick/changed 强制清缓存，须通过实际游戏时钟跨过非整秒期限。
            for t, shown in ((309.125, True), (309.2, False), (309.25, False)):
                a._apply_snapshot(engine.GameSnapshot(t, "往日神庙-A"))
                assert bool(a.pet.find_withtag("pair_full")) == shown
        finally:
            a._end_game()

    for slot in (0, 1):
        begin()
        try:
            a.commander_var.set(a.data.commander_by_id["Horner"]["zh"])
            a.commander_combo.event_generate("<<ComboboxSelected>>")
            a.prestige_combo.current(0)
            a.prestige_combo.event_generate("<<ComboboxSelected>>")
            assert a._manual_identity
            first = read(a, frame_blob(slot, 0, ring=(40, 39)), 300)
            send(a, first)
            assert a._live_owner == ("Horner", slot)
            send(a, read(a, frame_blob(1 - slot, 0, ring=(40, 40)), 301))
            assert a._couple.at == 300 and a._couple.shown_at is None
            a.on_pointer(point(a, 98, 100))
            f = read(a, frame_blob(slot, 0, ring=(40, 40)), 301)
            send(a, replace(f, contacts=contact))
            assert a._couple.at == 301 and "核弹" in a._speech[2]
            a.on_pointer(point(a, 14, 132))
            assert "核弹" in tick(a, 308.99)[2]
            assert "收割者" in tick(a, 309)[1] and a.pet.find_withtag("nuclear")
            a.on_pointer(point(a, 98, 100))
            assert a._speech[1] == "我的另一半" and a._couple.shown_at is None
            a.hover_pet(False)
            send(a, replace(f, t=310, contacts=()))
            assert a.pet.find_withtag("pair_full")
            send(a, replace(f, t=311, contacts=contact))
            assert not a.pet.find_withtag("pair_full") and "核弹" in a._speech[2]
            send(a, replace(f, t=312, contacts=()))
            assert not a.pet.find_withtag("pair_full") and a._couple.finished
        finally:
            a._end_game()

    begin(526)
    try:
        a.preferences["unseen"].set(True)
        f = read(a, frame_blob(0, 0, ring=(40, 40)), 526)
        send(a, replace(f, contacts=contact, lines={"attack": live.Line(0, 1, 4)}))
        a.on_pointer(point(a, 98, 100))
        assert "快升好了" in a._speech[1] and a.pet.find_withtag("nuclear")
        assert "15秒" in tick(a, 527)[1] and "反隐" in a._speech[2]
        assert a.pet.find_withtag("nuclear") and a._couple.shown_at is None
    finally:
        a._end_game()
    print("First frame, exact expiry, owner lock, nuclear / hover / upgrades / detection OK")


def preview(a):
    choose(a, "Horner", 2)
    a.enter_demo()
    try:
        for p in range(4):
            choose(a, "Horner", p)
            a._nag.clear()
            tick(a, 1378)
            assert labels(a, "bond_text") == ("+36%", "+21.6%")
            n = (8, 4, 4, 3)[p]
            for i in range(n):
                a.on_pointer(point(a, 2 + 192 * (i + 0.5) / n, 132))
                assert a._hover_row == -5 - i
                assert labels(a, "speech_text") == a._speech[1:], (
                    p,
                    i,
                    a._speech,
                    labels(a, "speech_text"),
                )
            a.on_pointer(point(a, 97, 100))
            assert a._speech[1] == "我的另一半"
            tick(a, 1382)
            assert not a.pet.find_withtag("pair_full")
            a._clear_hover()
            for t, tag in (
                (1378, "normal"),
                (1382, "full"),
                (1386, "regroup"),
                (1390, "idle"),
                (1397, "wave"),
                (1412, "wave"),
            ):
                msg = tick(a, t)
                assert a.pet.find_withtag("pair_" + tag), (p, t, tag, a._speech)
                assert a.pet.find_withtag("han" if p == 1 else "horner")
                if t == 1382:
                    assert labels(a, "bond_text") == ("+36%", "+24%")
                    assert "已满" not in a.note.cget("text").splitlines()[1]
                if t == 1386:
                    assert msg[1:] == dialogue.alert("Horner", "loss")[1:]
                if t == 1390:
                    assert (
                        "60 秒" in msg[1] and ("再来" if p == 1 else "结婚") in msg[2]
                    )
                if t == 1397:
                    assert msg[0] == "red" and "15秒" in msg[1] and "左上" in msg[1]
        for zoom in ((50, 50, 50, 50), (145, 200, 50, 150), (200, 50, 150, 50)):
            for key, v in zip(petview.SIZES, zoom):
                a.zoom_vars[key].set(v)
            a.resize_pet()
            for p in range(4):
                choose(a, "Horner", p)
                a._nag.clear()
                for t in (1378, 1382, 1386, 1390, 1397):
                    tick(a, t)
                    l = a.pet_layout()
                    for tag in ("avatar", "dial", "bond", "squadron", "speech"):
                        x, y, u, v = a.pet.bbox(tag)
                        assert min(x, y) >= -1 and u <= l.w + 1 and v <= l.h + 1, (
                            zoom,
                            p,
                            t,
                            tag,
                            (x, y, u, v),
                            l,
                        )
                    e = point(a, 98, 100)
                    assert couple_ui.hit(l, e.x, e.y, len(a._bars), p, True) == (
                        -3,
                        False,
                    )
                    assert couple_ui.hit(l, e.x, e.y, len(a._bars), p, False) == (
                        -1,
                        False,
                    )
    finally:
        a.toggle_demo()
    print(
        "Horner widgets: 10 portraits, all tooltips at 100%, alerts and 60 mixed-scale scenes OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False, auto_commander=True, auto_army=True)
    try:
        thresholds()
        frames(a)
        priority(a)
        preview(a)
    finally:
        a.shutdown()
