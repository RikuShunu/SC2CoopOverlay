"""实况路径的彩蛋优先级测试。只用合成双槽快照、临时设置和隐藏的 Tk。"""

import ctypes
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from unittest.mock import patch

import army
import desktop
import dialogue
import engine
import hierarch
import live
import main
import nuclear
import swann
import test_horner_ui as hh
import test_spear
import test_swann
import test_tychus_ui as ty
import watergun
from test_hierarch import labels, tick
from test_switching import send
from test_zhcn import choose

CONTACT = (nuclear.Contact(2, 1, 1, 1, 1),)


def first_frame(a):
    # 前一局留下的角色选项不能被当作本局已确认身份。
    choose(a, "Tychus", 2)
    ty.begin(a, 18)
    try:
        assert a._pump.opening is None and not labels(a, "odin_sign_text")
        send(a, live.Frame(18, None, cid="Raynor", slot=0, lines={}, prestige=1))
        a.manual_player("commander")
        for cid in ("Tychus", "Artanis", "Swann"):
            choose(a, cid, 2)
            assert a._pump.opening is None and a._hierarch.start is None
            assert a._workshop.intro_until is None
    finally:
        a._end_game()
    ty.begin(a, 18)
    try:
        a.manual_player("commander")
        choose(a, "Tychus", 3)
        assert a._speech[1] == watergun.INTRO
        tick(a, 19.5)
        assert labels(a, "odin_sign_text") == (watergun.SIGN,)
        choose(a, "Swann", 2)
        tick(a, 24)
        choose(a, "Tychus", 3)
        assert not labels(a, "odin_sign_text") and a._pump.opening == 18
    finally:
        a._end_game()


def delayed_intro(a):
    for f, key in (
        (ty.snapshot(18, 2, 1), "attack"),
        (replace(test_spear.snapshot(a.data, 0, 3), t=18), "ground_attack"),
        (test_swann.sample(a.data, 18, 1, 2, land=11, flying=0), "vehicle_attack"),
    ):
        for reason in ("nuke", "upgrade"):
            choose(a, "Raynor", 0)
            ty.begin(a, 18)
            try:
                if reason == "nuke":
                    send(a, replace(f, contacts=CONTACT))
                    assert "基地留反隐" in a._speech[2]
                else:
                    send(a, replace(f, lines={key: live.Line(0, 1, 4)}))
                    assert "快升好了" in a._speech[1]
                assert a._hierarch.start is None and a._pump.opening is None
                assert a._workshop.fleet_until is None
                send(a, replace(f, t=27, contacts=(), lines={key: live.Line(1)}))
                if f.cid == "Artanis":
                    for i, line in enumerate(hierarch.BOAST):
                        assert tick(a, 27 + 2 * i)[2] == line
                        assert labels(a) == hierarch.FRONT
                elif f.cid == "Tychus":
                    assert a._speech[1] == watergun.INTRO
                    tick(a, 28.5)
                    assert labels(a, "odin_sign_text") == (watergun.SIGN,)
                else:
                    assert a._speech[1] == swann.FLEET
                    assert a._workshop.fleet_until == 27 + swann.SHOW_SECONDS
            finally:
                a._end_game()


def wedding(a):
    for slot in range(2):
        ty.begin(a, 300)
        try:
            p = slot + 1
            near = hh.read(a, hh.frame_blob(slot, p, 20, ring=(40, 39)), 300)
            full = hh.read(a, hh.frame_blob(slot, p, 20, ring=(40, 40)), 301)
            send(a, near)
            assert a._couple.shown_at is None
            a._toggle_collapsed()
            send(a, full)
            assert not a.collapsed and a._couple.shown_at is None
            a._toggle_collapsed()
            assert a.pet.find_withtag("pair_full") and a._couple.shown_at == 301
            choose(a, "Horner", 3)
            assert not a.pet.find_withtag("pair_full")
            choose(a, "Horner", p)
            send(a, replace(full, t=302))
            assert not a.pet.find_withtag("pair_full") and a._couple.finished
            choose(a, "Tychus", 2)
            choose(a, "Horner", p)
            send(a, replace(full, t=307))
            assert not a.pet.find_withtag("pair_full")
        finally:
            a._end_game()


def loss_priority(a):
    def frame(t, pop, created):
        return live.Frame(
            t,
            None,
            cid="Tychus",
            slot=1,
            prestige=2,
            lines={},
            troops=army.Army((0, pop), "测试部队", "重装地面", 1),
            hostile={(2, "Zergling"): (1, created)},
        )

    for key, t, expected in (
        ("plain", 552, dialogue.LOSS_TITLE),
        ("nuke", 552, "基地留反隐"),
        ("rift", 580, "虚空裂隙"),
        ("both", 580, "虚空裂隙"),
        ("revive", 552, "虚空重生者"),
        ("wave", 527, "基地留反隐"),
        ("hidden", 527, "全隐"),
    ):
        ty.begin(a, 522)
        try:
            send(a, frame(522, 100, 1))
            if key in ("rift", "revive", "both"):
                a.preferences["rift" if key == "both" else key].set(True)
                a._revive_anchor = 502
            if key == "hidden":
                a.preferences["unseen"].set(True)
            contact = CONTACT if key in ("nuke", "wave", "hidden", "both") else ()
            send(a, replace(frame(t, 60, 15), contacts=contact))
            assert expected in "".join(labels(a, "speech_text")), (key, a._speech)
            if key == "both":
                assert "基地留反隐" in labels(a, "speech_text")[1]
            if t == 527:
                assert a.pet.find_withtag("nuclear")
                assert (
                    a._speech[0] == "red"
                    and "15秒" in a._speech[1]
                    and "左上＋右下" in a._speech[1]
                )
                continue
            assert a._loss.until == t + 12
            if t == 552:
                assert tick(a, 563)[1] == dialogue.LOSS_TITLE
                assert tick(a, 564)[1] != dialogue.LOSS_TITLE
        finally:
            a._end_game()


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    with (
        TemporaryDirectory() as tmp,
        patch.object(engine, "STATE", Path(tmp)),
        patch.object(tk.Tk, "deiconify", return_value=None),
        patch.object(tk.Tk, "lift", return_value=None),
        patch.object(desktop, "style", return_value=True),
    ):
        app = main.create(["--test", "--no-save", "--no-hotkeys"])
        app.root.withdraw()
        app.cfg.update(sound=False, voice=False)
        try:
            first_frame(app)
            delayed_intro(app)
            wedding(app)
            loss_priority(app)
        finally:
            app.shutdown()
    print(
        "Cameos: identity, early warnings, four medals, Odin, fleet, rings and loss priority OK"
    )
