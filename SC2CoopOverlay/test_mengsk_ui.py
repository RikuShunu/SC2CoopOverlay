"""真 Tk 的蒙斯克界面、四威望和预告优先级，使用合成双槽，不启动游戏。"""

import ctypes
from types import SimpleNamespace
from dataclasses import replace

import imperial, imperial_ui, main, mengsk
import live
from test_hierarch import tick, labels
from test_mengsk import frame, COUNTS, raw, draft, global_timer, MINE
from test_tychus import binary
from test_tychus_ui import begin, point
from test_switching import send
from test_zhcn import choose


def set_size(a, zoom=100, actor=100, gauge=100, bubble=100):
    for k, v in zip(
        ("pet_zoom", "pet_actor", "pet_gauge", "pet_bubble"),
        (zoom, actor, gauge, bubble),
        strict=True,
    ):
        a.zoom_vars[k].set(v)
    a.resize_pet()


def check_readouts(a):
    for tag in ("imperial_energy", "imperial_rate"):
        value = labels(a, tag + "_text")
        assert len(value) == 1 and "…" not in value[0], value
    for i in range(3):
        for t in labels(a, f"imperial_cell{i}_text"):
            assert "…" not in t, t
    assert labels(a, "time_text") == (a._dial_text,)


def owner(a):
    for p in range(4):
        begin(a, 18)
        try:
            f = frame(a.data, p % 2, p, 18, energy=100, eta=0)
            send(a, f)
            assert tick(a, 19) == imperial.ALLY["Raynor"]
            assert tick(a, 22) != imperial.ALLY["Raynor"]
            assert a._empire_view.reading.p == p
            assert labels(a, "imperial_energy_text") == ("≈100",)
            if p == 3:
                assert all(
                    labels(a, f"imperial_slot{i}_text") == (str(n),)
                    for i, n in enumerate(COUNTS)
                )
            if p in (0, 2):
                a.on_pointer(point(a, 82, 99))
                assert a._speech[2] == "预计就绪 · 确认皇权", a._speech
                a.hover_pet(False)
            if p == 1:
                a.on_pointer(point(a, 135, 99))
                assert "20 点" in a._speech[1] and "预计就绪" in a._speech[2]
                a.hover_pet(False)
            changed = frame(a.data, p % 2, p, 48, energy=20, eta=0)
            send(a, changed)
            assert tick(a, 48)
            assert labels(a, "imperial_energy_text") == ("20",)
            tick(a, 83)
            assert a._empire_view.reading.sample
            tick(a, 83.0625)
            assert labels(a, "imperial_energy_text") == ("—",)
            tick(a, 84)
            assert not a._empire_view.reading.sample
        finally:
            a._end_game()
    print(
        "Mengsk: parsed snapshots through Tk, both slots, intro, low energy re-anchor, hover and expiry OK"
    )


def linked_hud(a):
    def sample(slot, p, t, energy, timer=b""):
        b, d = raw(slot, p, separate=True, layout=304, energy=energy)
        return live.read_frame(timer + b + draft(slot) + binary(d), MINE, a.data, t)

    for slot in (0, 1):
        for p in (0, 2):
            begin(a, 690)
            try:
                send(a, sample(slot, p, 690, 55))
                for t, stock in ((690, "1/4"), (722.9375, "1/4"), (723, "2/4")):
                    tick(a, t)
                    assert labels(a, "imperial_cell0_text") == (stock,)
            finally:
                a._end_game()
        begin(a, 450)
        try:
            send(a, sample(slot, 1, 450, 10, global_timer()))
            for t, status, label in (
                (450, "cooldown", "3s"), (452, "cooldown", "1s"),
                (452.0625, "short", "0s"), (460, "stale", "—"),
            ):
                tick(a, t)
                assert a._empire_view.reading.strike_state == status
                assert labels(a, "imperial_cell2_text") == (label,)
            assert "上次冷却" in a._empire_view.hover(-8)[2]
            send(a, sample(slot, 1, 480, 100, global_timer(0)))
            tick(a, 489.9375)
            assert a._empire_view.reading.strike_state == "projected"
            tick(a, 490)
            assert labels(a, "imperial_cell2_text") == ("—",)
            assert "上次就绪" in a._empire_view.hover(-8)[2]
            send(a, sample(slot, 1, 510, 3))
            tick(a, 510)
            assert labels(a, "imperial_energy_text") == ("3",)
            assert a._empire_view.hover(-8)[2] == "等待本人同步"
        finally:
            a._end_game()
    print("Mengsk: draft replenishment, P1 strike cooldown, expiry and re-anchor in Tk OK")


def edge_labels(a):
    for slot in range(2):
        begin(a, 142)
        try:
            base = frame(a.data, slot, 0, 142, energy=100, eta=0)
            set_size(a, 50, 50, 50, 50)
            for i, fields in enumerate(
                (
                    {},
                    {"energy": 71, "tier": 2},
                    {"support": None},
                    {"energy": None, "tier": 3, "support": None},
                    {"support": (280, 240)},
                    {"energy": None, "tier": 4, "support": None},
                )
            ):
                s = replace(base.empire, meter=replace(base.empire.meter, **fields))
                t = 142 + i * 2
                f = replace(base, t=t, empire=s)
                send(a, f)
                tick(a, t)
                check_readouts(a)
                expected = (
                    "同步时已就绪",
                    "冷却已好 · 等皇权",
                    "同步时已就绪",
                    "冷却已好 · 核对皇权",
                    "同步时已就绪",
                    "冷却已好 · 核对皇权",
                )[i]
                assert a._empire_view.hover(-4)[2] == expected
                tick(a, t + 0.25)
                check_readouts(a)
                if i == 2:
                    assert a._empire_view.hover(-4)[2] == "冷却已好 · 核对皇权"
                if i == 4:
                    assert labels(a, "imperial_rate_text") == ("140/m",)
                if i == 5:
                    assert labels(a, "imperial_energy_text") == ("采100",)
                    assert a._empire_view.hover(-2)[2] == "当时 100 点"
                    assert a._empire_view.reading.reserve == ""
        finally:
            set_size(a)
            a._end_game()
    print(
        "Mengsk: smallest gauge, 100 points, tier band, unavailable regen and 140/min OK"
    )


def demo(a):
    choose(a, "Mengsk", 0)
    a.enter_demo()
    try:
        for p in range(4):
            choose(a, "Mengsk", p)
            for size in (
                (50, 50, 50, 50),
                (100, 100, 100, 100),
                (200, 200, 200, 200),
                (100, 65, 150, 105),
            ):
                set_size(a, *size)
                for t, face in (
                    (1379, "normal"),
                    (1383, "normal"),
                    (1386, "regroup"),
                    (1388, "regroup"),
                    (1391, "idle"),
                    (1394, "idle"),
                    (1398, "wave"),
                ):
                    tick(a, t)
                    assert a._face == face, (p, size, t, a._face, a._speech)
                    assert labels(a, "speech_text") == a._speech[1:], (
                        p,
                        size,
                        t,
                        a._speech,
                    )
                    check_readouts(a)
                    assert len(a.pet.find_withtag("avatar")) == 1
                    assert bool(a.pet.find_withtag("aide")) == (
                        face == "wave" and p in (1, 3)
                    )
                    assert bool(a.pet.find_withtag("imperial_roster")) == (p == 3)
                    assert bool(a.pet.find_withtag("imperial_rail")) == (p != 3)
                    l = a.pet_layout()
                    if face == "regroup":
                        line = (
                            "计划之中"
                            if l.avatar / 162 < 0.72 or t >= 1387
                            else "大获全胜"
                        )
                        assert labels(a, "imperial_line_text") == (line,)
                        assert a._speech[2] == "把这段剪掉。"
                    if t == 1398:
                        assert "左上" in a._speech[1] and a._speech[0] == "red"
                    if p == 3 and t == 1383:
                        w, left, top = imperial_ui.rack(l)
                        assert (w == 196) == (size[1] == 65)
                        for i, x, y, width in imperial_ui.slots(w):
                            pos = SimpleNamespace(
                                x=round(left + (x + width / 2) * l.g),
                                y=round(top + (y + 13) * l.g),
                            )
                            a.on_pointer(pos)
                            assert a._speech[1] == mengsk.NAMES[i], (size, i, a._speech)
                            assert labels(a, f"imperial_slot{i}_text") == (
                                str(COUNTS[i]),
                            )
                            a.hover_pet(False)
    finally:
        a.toggle_demo()
    print(
        "Mengsk: 112 Tk poses, mic, cue board, P1/P3 aides, wide/narrow portraits, 40 hovers OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(
        sound=False,
        voice=False,
        auto_commander=True,
        auto_upgrades=True,
        auto_army=True,
        suggest_first=False,
        persistent_bubble=True,
    )
    try:
        owner(a)
        linked_hud(a)
        edge_labels(a)
        demo(a)
    finally:
        a.shutdown()
