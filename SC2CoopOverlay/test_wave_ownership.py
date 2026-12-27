"""相邻进攻的基线及熔火危机进攻槽、防核槽。只用脱敏计数和合成帧。"""

import ctypes
from struct import pack_into

import clearance
import engine
import live
import main
import nuclear
import probe
import temple_clock
import waveclock
from test_hh_systems import row
from test_hierarch import tick
from test_switching import send


def start(a, name, t):
    a._start_game(engine.GameSnapshot(t, name))
    if not a.collapsed:
        a._toggle_collapsed()


def temple(a):
    # 合成同向连续波次，先前仍在场的单位不能误计为新一波。
    for branch in ("往日神庙-A", "往日神庙-B"):
        start(a, "往日神庙", 360)
        signal = temple_clock.Pattern(branch, 1, 1, 1, 15)
        try:
            for t, x, y, peak in (
                (360, 0, 0, 18),
                (390, 18, 18, 18),
                (420, 25, 27, 42),
                (450, 4, 5, 42),
            ):
                enemies = {(2, "Zergling"): (x, peak), (3, "Zergling"): (y, peak)}
                send(a, live.Frame(t, None, hostile=enemies, temple_signal=signal))
            v = a.wave_view()
            assert v.active and v.wave["base"] == 407 and v.wave["t"] == 424
            assert a._clearance.closed is None
            tick(a, 454)
            v = a.wave_view()
            assert v.urgent and v.seconds == 15 and v.wave["base"] == 452
        finally:
            a._end_game()

    # 旧波抬高基线，新兵未超过峰值，邻槽峰值足以造成误收起。
    branch = "往日神庙-A"
    sig = temple_clock.Pattern(branch, 1, 1, 0, 0)
    events = temple_clock.align(a.data.schedules[branch], sig)["events"]
    for extra, expect in ((2, True), (0, False)):
        c = clearance.Tracker()
        for t, n, air in (
            (720, 0, 0),
            (750, 4, 0),
            (780, 5, 0),
            (810, 3, 3),
            (840, extra, 0),
        ):
            c.observe(
                branch, t, {"Adept": (n, 8), "Phoenix": (air, 3 if t >= 810 else 0)}
            )
        assert waveclock.select(events, 840, 15, c, branch).active == expect
    for cur, expect in (
        ({"Adept": (0, 8), "Sentry": (0, 4)}, False),
        ({"Adept": (0, 7), "Sentry": (0, 4)}, True),
        ({"Adept": (0, 8)}, True),
        ({"Adept": (1, 8), "Sentry": (0, 4)}, True),
    ):
        c = clearance.Tracker()
        c.observe(branch, 990, {"Adept": (2, 8), "Sentry": (1, 4)})
        c.observe(branch, 1020, cur)
        assert waveclock.select(events, 1020, 15, c, branch).active == expect
        assert not waveclock.select(events, 1042, 15, c, branch).active
    # 同一批小空投在两张关键帧之间已结束。未知、缺行、过早、峰值回退均不推断。
    zero = {"Adept": (0, 8), "Sentry": (0, 4)}
    for old, when, post, expect in (
        ({"Adept": (5, 8)}, 1020, zero, False),
        ({"Adept": (5, 8)}, 1016, zero, True),
        ({"Adept": (5, 9)}, 1020, zero, True),
        ({"Scout": (5, 8)}, 1020, zero, True),
        (zero, 1020, zero, True),
        ({"Adept": (5, 8)}, 1020, {"Adept": (0, 8)}, True),
        ({"Adept": (5, 8)}, 1020, {"Adept": (1, 8), "Sentry": (0, 4)}, True),
    ):
        c = clearance.Tracker()
        c.observe(branch, 930, old)
        c.observe(branch, 990, zero)
        c.observe(branch, when, post)
        assert waveclock.select(events, 1020, 15, c, branch).active == expect
    print(
        "Temple A/B overlap, lower base, next alert, empty rows, missing, rollback and timeout OK"
    )


def unit(name, values, peak=None):
    r = bytearray(row(name, (0,) * 4, unit=True))
    pos = len(r) - len(name) - 4
    pack_into("<6H", r, pos - 113, 0, 0, *values)
    pack_into("<6H", r, pos - 81, 0, 0, *(peak or values))
    return bytes(r)


def raw(marine, ghosts=(0,) * 4, nukes=(0,) * 4, extra=b""):
    head = b"5-S2-1-7\0Horner\0" + bytes(200) + b"5-S2-1-8\0Artanis\0" + bytes(200)
    entries = (
        row("PlayerCommander", (1, 1, 0, 0))
        + row("HornerCommander", (1, 0, 0, 0))
        + row("ArtanisCommander", (0, 1, 0, 0))
        + row("CommanderLevel", (15, 15, 0, 0))
        + row("PadX", (1, 0, 0, 0))
    )
    return (
        head
        + row("HHSCV", (20, 0, 0, 0), unit=True)
        + row("HHReaper", (10, 0, 0, 0), unit=True)
        + row("HHCommandCenter", (1, 0, 0, 0), unit=True)
        + marine
        + unit("Ghost", ghosts)
        + unit("Nuke", nukes)
        + extra
        + bytes(48)
        + entries
        + bytes(48)
    )


def conflicting_rows(a):
    # 维京在出兵前没有行。出兵后若首次出现的是冲突行，不能因只有
    # 陆战队留下可读的归零计数，就推断已经全灭。独立的防核读数照常。
    for name, t, alive in (
        ("天界封锁", 240, (3, 0, 0, 0)),
        ("熔火危机", 210, (0, 0, 3, 0)),
    ):
        before = raw(unit("Marine", (0,) * 4), ghosts=alive)

        def decode(when, extra, alive=alive):
            blob = raw(unit("Marine", (0,) * 4, (8,) * 4), alive, alive, extra)
            return live.read_frame(blob, {"5-S2-1-7"}, a.data, when)

        start(a, name, t - 30)
        try:
            send(a, live.read_frame(before, {"5-S2-1-7"}, a.data, t - 30))
            for i, kind in enumerate(("VikingFighter", "HybridDestroyer")):
                f = decode(t + 30 + i, unit(kind, alive) * 2)
                send(a, f)
                assert a.wave_view().active and a._clearance.closed is None
                assert len(a._clearance.samples) == 1
                assert a._nuclear.level(f.t) == 2
            valid = decode(t + 32, unit("VikingFighter", alive))
            send(a, valid)
            assert a.wave_view().active and len(a._clearance.samples) == 2
            cleared = raw(
                unit("Marine", (0,) * 4, (8,) * 4),
                ghosts=alive,
                extra=unit("VikingFighter", (0,) * 4, alive)
                + unit("CreepTumorBurrowed", alive) * 2,
            )
            send(a, live.read_frame(cleared, {"5-S2-1-7"}, a.data, t + 33))
            assert not a.wave_view().active and a._clearance.closed == (name, t)
            assert not a._nuclear.level(t + 33)
        finally:
            a._end_game()
    print("Conflicting enemy rows, separate nuclear readings and recovery OK")


def molten(a):
    before = raw(unit("Marine", (0, 0, 0, 0)))
    after = raw(unit("Marine", (0, 0, 4, 3), (1, 1, 4, 3)))
    ghost = raw(unit("Marine", (0, 0, 0, 0)), (2, 0, 0, 3), (1, 0, 0, 1))
    extra = {}
    data = probe.records(after, extra_units=extra)
    assert data == probe.records(after) and len(data["unit"]["Marine"]) == 4
    assert extra["Marine"] == ((4, 4), (3, 3))
    invalid = set()
    duplicate = raw(unit("Marine", (0,) * 4), extra=unit("Marine", (0, 0, 2, 1)))
    probe.records(duplicate, extra_units=extra, invalid=invalid)
    assert ("unit", "Marine") in invalid and "Marine" not in extra

    def decode(t, blob):
        return live.read_frame(blob, {"5-S2-1-7"}, a.data, t)

    for name, start_time, expected in (
        ("熔火危机", 210, True),
        ("天界封锁", 240, False),
    ):
        start(a, name, start_time - 30)
        try:
            send(a, decode(start_time - 30, before))
            send(a, decode(start_time + 30, after))
            assert a.wave_view().active == expected
            tick(a, start_time + 40)
            assert not a.wave_view().active
            send(a, decode(600, ghost))
            assert set(a._nuclear.contacts) == ({2, 5} if expected else {2})
            assert a._nuclear.level(600) == 2
            assert a._nuclear.level(608) == 1
        finally:
            a._end_game()
    start(a, "熔火危机", 180)
    try:
        send(a, decode(180, before))
        send(a, decode(240, raw(unit("Marine", (4, 3, 0, 0), (4, 3, 4, 3)))))
        assert not a.wave_view().active
        send(a, live.Frame(330, None, hostile={(2, "Marine"): (0, 0)}))
        send(a, live.Frame(390, None, hostile={(2, "Marine"): (0, 12)}))
        assert a.wave_view().active  # 旧四槽帧不足以判断本图进攻波。
        only_six = raw(unit("Marine", (0,) * 4), (0, 0, 0, 2), (0, 0, 0, 1))
        send(a, live.read_frame(only_six, set(), a.data, 570))
        assert not a._nuclear.level(570)
        f = decode(600, only_six)
        assert f.contacts == () and f.molten_contacts == (
            nuclear.Contact(5, 2, 1, 2, 1),
        )
        send(a, f)
        assert a._nuclear.level(600) == 2
        bad = raw(unit("Marine", (0,) * 4), (0, 0, 0, 300), (0, 0, 0, 1))
        send(a, decode(630, bad))
        assert a._nuclear.level(630) == 1 and a._nuclear.at == 600
        split = raw(unit("Marine", (0,) * 4), (0, 0, 2, 0), (0, 0, 0, 1))
        send(a, decode(640, split))
        assert not a._nuclear.level(640)
    finally:
        a._end_game()
    print(
        "Molten offense slots, independent nuclear slots, map change and old frames OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test", "--no-save", "--no-hotkeys"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False, suggest_first=False)
    app.preferences["sound"].set(False)
    try:
        temple(app)
        molten(app)
        conflicting_rows(app)
    finally:
        app.shutdown()
