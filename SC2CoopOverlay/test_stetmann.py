"""用脱离玩家数据的双槽记录回放盖瑞升级、潜地、充能、红点和界面切换。"""

import ctypes
from math import inf, nan
from struct import pack, pack_into

import lab_ui, live, main, stetmann as st
from test_hierarch import tick, labels
from test_switching import send
from test_tychus import binary
from test_tychus_ui import begin
from test_zhcn import choose


def build(
    slot,
    p,
    *,
    super_gary=None,
    mastery=30,
    missing=0,
    left=8.5,
    burrow=False,
    enemy=False,
    old=False,
    old_orb=False,
    dup=False,
    flag=1,
):
    sup = (p != 1) if super_gary is None else super_gary

    def row(n, ally=0):
        return [(q, 0, 0) for q in ([ally, n] if slot else [n, ally]) + [0, 0]]

    d = {
        "PlayerCommander": row(1, 1),
        "RaynorCommander": row(0, 1),
        "StetmannCommander": row(1),
        st.ACTIVE: row(int(sup)),
        st.MASTERY: row(mastery),
        st.POWER: row(flag),
        **{k: row(i % 2, 1 - i % 2) for i, (k, _) in enumerate(st.TECH)},
    }
    if p:
        d["CommanderPrestigeStetmann" + live.PRESTIGE["Stetmann"][p - 1]] = row(1)
    u = {
        "Pylon": row(2),
        "GaryStetmann": row(int(not sup)),
        "SuperGaryStetmann": row(int(sup)),
        "SCV": row(0, 6),
    }
    for k in ("Hydralisk", "Zergling", "Ultralisk"):
        u[k + "Stetmann"] = row(0 if burrow else 3, 7)
        u[k + "StetmannBurrowed"] = row(3 if burrow else 0)

    def charge(n=0):
        b = bytearray(37)
        pack_into("<II", b, 0, round(left * 65536) if n else 4096, 4096 * n)
        pack_into("<II", b, 17, st._period(180, mastery) if n else 4096, n)
        return b

    b = bytearray(b"\xff" * 4 + b"\x01" + pack("<I", 1) + st._key(st.TOWER))
    tail = len(b)
    b.extend(charge() + bytes(5))
    if sup:
        b.extend(st._key(st.ZONE))
        at, step = len(b) + 548, 4
        b.extend(
            pack(
                "<iII",
                st._period(120, mastery) - (12 if flag else 45) * 65536,
                st._period(120, mastery),
                0,
            )
        )
    else:
        at, step = tail + 582, 16
    b.extend(bytes(at + step + 4 - len(b)))
    tag = 1 + (12 << 18)
    pack_into("<I", b, at, tag + (2 if old else 0))
    pack_into("<I", b, at + step, tag + (3 if old_orb else 1))

    def append(k, ref, ability, owner, n=0):
        h = bytearray(35)
        pack_into("<I", h, 0, ref)
        for i in (8, 19):
            pack_into("<HB", h, i, ability, owner)
        pack_into("<I", h, 31, 1)
        b.extend(h + st._key(k) + charge(n))

    # 这些编号来自本机实测。切忌直接用被测函数的映射拼包。
    append(
        st.RECALL, tag, 3215 if sup else 3217, 2 - slot if enemy else slot + 1, missing
    )
    append(st.ORB, tag + 1, 3216 if sup else 3307, slot + 1)
    if sup:
        append(st.RECALL, tag + 2, 3217, slot + 1)
        append(st.ORB, tag + 3, 3307, slot + 1)
    if dup:
        append(st.RECALL, tag, 3215, slot + 1)
    return bytes(b), {"unit": u, "entry": d}


def frame(tables, slot, p, t=300, **kwargs):
    b, d = build(slot, p, **kwargs)
    meta = b"1-S2-1-11 Stetmann    1-S2-1-12 Raynor" + bytes(400)
    return live.read_frame(meta + b + binary(d), {"1-S2-1-11"}, tables, t)


def tests(tables):
    for slot in range(2):
        for p in range(4):
            cap = 1 if p == 1 else 2
            for pts in (0, 1, 15, 29, 30):
                for n in range(cap + 1):
                    f = frame(tables, slot, p, mastery=pts, missing=n)
                    s = f.lab
                    assert (f.slot, f.prestige, f.cid) == (slot, p, "Stetmann")
                    assert s.army == (3, 3, 3), s
                    assert s.upgraded == (p != 1)
                    assert (s.zone is None) == (p == 1)
                    assert (s.recall.amount, s.recall.cap) == (cap - n, cap)
                    for t in (0, 8.4375, 8.5, 8.5625, 35):
                        r = st.read(s, p, t, 15, True)
                        assert r.stock.amount == cap - n + int(bool(n) and t >= 8.5)
                        if n == 2 and t == 8.5:
                            assert r.stock.next_in == r.stock.period
                        if p != 1:
                            assert r.forecast == ("open" if t < 3 else "gap")
                    for age in (35.01, -0.01, inf, nan):
                        assert st.read(s, p, age, 2, True) == st.Panel(p, True)
                    assert not st.read(s, (p + 1) % 4, 0, 12, True).stock
            assert not frame(tables, slot, p, enemy=True).lab.recall
            assert not frame(tables, slot, p, dup=True).lab.recall
            assert not frame(tables, slot, p, missing=cap + 1).lab.recall
            assert not frame(tables, slot, p, mastery=31).lab.recall
            bur = frame(tables, slot, p, burrow=True).lab
            lamps = st.read(bur, p, 0, 4, True).lamps
            assert lamps == st.read(frame(tables, slot, p).lab, p, 0, 4, True).lamps
            assert len(lamps) == (5 if p == 3 else 3)
            assert len(st.read(bur, p, 0, 4, False).lamps) == (3 if p == 3 else 1)
            if p != 1:
                old = frame(tables, slot, p, old=True, missing=2).lab
                assert old.recall is None and old.zone.active == 18
                assert not frame(tables, slot, p, old_orb=True).lab.zone
                assert st.read(bur, p, 0, 18, True).forecast == "gap"
                assert st.read(bur, p, 0, bur.zone.wait, True).forecast == "ready"
                assert not st.read(bur, p, 0, None, True).forecast
                assert not st.read(bur, p, 0, inf, True).forecast
                assert not frame(tables, slot, p, super_gary=False).lab.zone
        assert not frame(tables, slot, 1, super_gary=True).lab.recall
        b, d = build(slot, 2)
        assert st.measure(b, d, slot, 2, {("entry", st.POWER)}).zone is None
        assert st.measure(b, d, slot, 2, {("entry", st.TECH[0][0])}).tech[0] is None
        d["entry"][st.TECH[0][0]][slot] = (0, 1, 4.5)
        assert st.measure(b, d, slot, 2).tech[0] == "research"
        for i in range(len(b)):
            st.measure(b[:i], d, slot, 2)
        for row in (None, (), (None, 0, 0), ("?", 0, 0), (0, 0, nan), (501, 0, 0)):
            d["unit"]["SuperGaryStetmann"][slot] = row
            assert not st.measure(b, d, slot, 2).recall
        tr = st.Tracker()
        own = frame(tables, slot, 2, 300, missing=2)
        tr.observe(own)
        for badslot, t in ((slot, nan), (slot, inf), (slot, 299), (1 - slot, 330)):
            tr.observe(frame(tables, badslot, 2, t))
            assert tr.sample is own.lab and tr.at == 300
        tr.observe(frame(tables, slot, 2, 330, missing=1))
        assert tr.sample.recall.amount == 1
    print(
        "Stetmann: P0–3 both slots, 110 point/stock combinations, old Gary, stale, burrowed, truncation OK"
    )


def ui(a):
    for p in range(4):
        begin(a, 18)
        try:
            send(a, frame(a.data, p % 2, p, 18, missing=1))
            assert tick(a, 19) == st.INTRO
            assert tick(a, 22) != st.INTRO
            assert a._lab_view.p == p
            assert labels(a, "lab_recall_text") == (("0/1" if p == 1 else "1/2"),)
            assert bool(labels(a, "lab_zone_text")) == (p != 1)
            tick(a, 27)
            assert labels(a, "lab_recall_text") == (("1/1" if p == 1 else "2/2"),)
            tick(a, 54)
            assert labels(a, "lab_recall_text") == ("—",)
        finally:
            a._end_game()
    choose(a, "Stetmann", 0)
    a.enter_demo()
    try:
        for p in range(4):
            choose(a, "Stetmann", p)
            for pct in (50, 100, 200):
                for key in ("pet_zoom", "pet_actor", "pet_gauge", "pet_bubble"):
                    a.zoom_vars[key].set(pct)
                a.resize_pet()
                for t, face in (
                    (1379, "normal"),
                    (1383, "normal"),
                    (1386, "regroup"),
                    (1391, "idle"),
                    # 近战快好时空中武器仍在空转。气泡播近战，表情保留空转。
                    (1394, "idle"),
                    (1398, "wave"),
                ):
                    tick(a, t)
                    assert a._face == face, (p, t, a._face, a._speech)
                    assert labels(a, "speech_text") == a._speech[1:], (
                        p,
                        t,
                        pct,
                        a._speech,
                        labels(a, "speech_text"),
                    )
                    assert labels(a, "time_text") == (a._dial_text,)
                    assert bool(labels(a, "lab_zone_text")) == (p != 1)
                    panel = a._lab_view
                    assert panel.running and panel.p == p
                    if p == 2 and t == 1379:
                        assert labels(a, "lab_zone_text") == ("开17",)
                    if t == 1398:
                        assert "左上" in a._speech[1]
                    for i, (center, _) in enumerate(
                        lab_ui._sockets(p, len(panel.lamps))
                    ):
                        l = a.pet_layout()
                        idx, _ = lab_ui.hit(
                            l, l.gx + center * l.g, l.gy + 100 * l.g, a._bars, panel
                        )
                        assert (
                            idx == -4 - i
                            and panel.hover(idx)[1] == st.TECH[panel.lamps[i][0]][1]
                        )
    finally:
        a.toggle_demo()
    print(
        "Stetmann: parser through Tk, opening, expiry, 72 demo states, sockets and alerts OK"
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
        tests(a.data)
        ui(a)
    finally:
        a.shutdown()
