"""霍纳与汉四威望离线复检。双人帧全为合成数据，不访问游戏和用户设置。"""

from struct import pack, pack_into

import engine
import hh_systems as hh
import horner
import live
import probe


def row(name, done, queued=(0,) * 4, left=(0,) * 4, *, unit=False):
    raw = bytearray(1429 if unit else 309)
    raw[-309] = 1
    pack_into("<4H", raw, len(raw) - 113, *done)
    pack_into("<4H", raw, len(raw) - 273, *queued)
    pack_into("<4I", raw, len(raw) - 239, *(int(t * 65536) for t in left))
    raw[-3:] = pack("<BH", 1, len(name))
    return bytes(raw) + name.encode() + b"hB00"


def charge(link, n, left, period, *, debt=None):
    key = link.encode()
    raw = bytearray(36)
    pack_into(
        "<II", raw, 0, int(left * 65536), (5 - n) * 4096 if debt is None else debt
    )
    pack_into("<II", raw, 17, int(period * 65536), 5 - n)
    return pack("<BH", 1, len(key)) + key + raw


def zone(records):
    block = bytearray(5600)
    skills = probe._ANCHOR + bytes(36) + records
    assert len(skills) < 800
    block[: len(skills)] = skills
    for i in range(15):
        pos = 800 + 46 * i
        block[pos : pos + 4] = probe._MARK
    return bytes(block)


WRAITH = "HHStarportTrainWraith"
STOCK = (
    charge(WRAITH, 2, 12.5, 150)
    + charge("Abil/HHStarportTrainViking", 0, 13, 150)
    + charge("HHStarportTrainBattlecruiser", 1, 43, 150)
    + charge("HHStarportTrainRaven", 5, 0, 90)
)


def frame(slot, p, records=STOCK, extra=b""):
    def values(n, ally=0):
        return (n, ally, 0, 0) if slot == 0 else (ally, n, 0, 0)

    head = b"5-S2-1-7\0Horner\0" + bytes(40) + b"5-S2-1-8\0Artanis\0" + bytes(180)
    units = {
        "HHSCV": 15,
        "HHStarport": 1,
        "HHReaper": 4,
        "HHReaperFlying": 3,
        "HHWidowMineBurrowed": 2,
        "HHHellionTank": 1,
        "HHWraith": 8,
        "HHVikingFighter": 2,
        "HHVikingAssault": 1,
        "HHRavenSiegeMode": 1,
        "HHBomberPlatform": 12 if p == 3 else 1,
        "Boundary": 0,  # probe 将同时匹配两表的边界行标为 invalid。
    }
    data = b"".join(row(k, values(v, 7), unit=True) for k, v in units.items())
    data += row("PlayerCommander", values(1, 1))
    data += row("HornerCommander", values(1)) + row("ArtanisCommander", values(0, 1))
    if p:
        data += row(horner.PRESTIGES[p - 1], values(1))
    for name in (
        "HHReaperFlight",
        "HHWidowMineDeathBlossom",
        "HHHellionRocket",
        "HHHellionStimDeath",
        "HHHellionAttackDoT",
        "HHWraithFury",
        "HHVikingRockets",
        "HHBattlecruiserYamatoAttacks",
        "HHMultiLock",
        "HHBomberNapalm",
        "FleetwideJump",
    ):
        data += row(name, values(1))
    data += row("HHReaperG4ClusterBombs", values(0, 1), values(1), values(20))
    data += row("HHHellionFearDeath", values(0, 1)) + extra
    me, ally = zone(records), zone(charge(WRAITH, 4, 1, 150))
    return head + data + bytes(120) + (me + ally if not slot else ally + me)


def view(s, age=0, eta=12.5, p=None):
    return hh.read(s.p if p is None else p, s, age, (), "", eta)


def verify(slot, p, tables):
    raw = frame(slot, p)
    f = live.read_frame(raw, {"5-S2-1-7"}, tables, 500)
    assert f.cid == "Horner" and f.slot == slot and f.prestige == p
    assert live.read_frame(raw, {"5-S2-1-8"}, tables, 500).squadron is None
    invalid = set()
    data = probe.records(raw, invalid=invalid)
    s = hh.measure(raw, data, slot, p, invalid)
    assert s and s == f.squadron and invalid == {("unit", "Boundary")}
    assert hh.measure(raw, data, 1 - slot, p) is None
    assert hh.measure(raw, data, slot, (p + 1) % 4) is None
    assert hh.measure(raw, data, slot, p, {("entry", "HornerCommander")}) is None
    assert hh.measure(raw, data, slot, p, {("entry", horner.PRESTIGES[0])}) is None
    state = view(s)
    assert len(state.cells) == (8, 4, 4, 3)[p] == len(view(hh.demo(p)).cells)
    assert state.detail() and state.hover(-1) is None
    assert all(len(state.hover(i)) == 3 for i in range(len(state.cells)))
    for age in (-1, 45.01, float("nan"), None):
        assert all(
            c.count is None and c.stock is None and c.status == "unknown"
            for c in view(s, age=age).cells
        )
    assert all(c.status == "unknown" for c in view(s, p=(p + 1) % 4).cells)
    if p in (0, 1):
        r, m, h, b = state.cells[:4]
        assert [x.count for x in (r, m, h, b)] == [7, 2, 0, 1]
        assert [x.lit for x in (r, m, h, b)] == [True, True, False, True]
        assert [x.tech for x in (r, m, h, b)] == [
            ("1", "~"),
            ("?", "1"),
            ("1", "1"),
            ("1", "0"),
        ]
        assert "LE9型集束炸弹" in r.detail and "喷雾刺激发射器" in h.detail
        assert (b.status == "warn") == (p == 1)
        bad = {("unit", "HHWidowMine"), ("entry", "HHReaperFlight")}
        broken = view(hh.measure(raw, data, slot, p, bad)).cells
        assert broken[1].count is None and broken[0].tech == ("?", "~")
        if p == 0:
            assert [c.count for c in state.cells[4:]] == [8, 3, 0, 1]
            assert "战术跳跃 已研" in state.note
            assert "超载反应堆" in state.cells[6].detail
    if p == 2:
        assert [c.stock for c in state.cells] == [2, 0, 1, 5]
        assert [c.count for c in state.cells] == [8, 3, 0, 1]
        assert [c.catch for c in state.cells] == [True, False, False, None]
        assert view(s, 2.5, 10).cells[0].seconds == 10
        assert view(s, 2.5, 9.99).cells[0].catch is False
        assert view(s, 2.5, 10).cells[0].catch is True
        assert view(s, 12.5).cells[0].text == "场8"
        assert view(s, 45).cells[3].stock == 5
        for eta in (None, 0, -1, float("inf")):
            assert view(s, eta=eta).cells[0].catch is None
        for records in (
            b"",
            STOCK + charge(WRAITH, 1, 8, 150),
            STOCK + charge("Abil/" + WRAITH, 0, 3, 150),
            charge(WRAITH, 1, 4, 300),
            charge(WRAITH, 1, 4, 150.125),
            charge(WRAITH, 2, 4, 150, debt=0),
            charge(WRAITH, 1, 151, 150),
            charge(WRAITH, 1, 0, 150),
            charge(WRAITH + "Extra", 2, 4, 150),
        ):
            c = view(hh.measure(frame(slot, 2, records), data, slot, 2)).cells[0]
            assert c.stock is c.catch is c.seconds is None and c.text == "场8"
        bad = {("unit", "HHStarport"), ("unit", "HHWraith")}
        assert view(hh.measure(raw, data, slot, 2, bad)).cells[0].text == "—"
    if p == 3:
        assert state.cells[0].tech == ("1",) and state.cells[0].count == 12
        for t in (None, "", "T0", "T8", "T1/T2"):
            st = hh.read(3, s, 0, ["Marine", "Scourge"], t, 5)
            assert all(c.status == "unknown" for c in st.cells[1:])
        st = hh.read(3, s, 0, ["VikingFighter", "SiegeTank"], "T4", 5)
        assert "攻城坦克" in st.cells[1].detail and st.cells[2].status == "warn"
        st = hh.read(3, s, 0, ["Banshee", "BroodLord"], "T4", 5)
        assert st.cells[1].text == "空军" and st.cells[2].status == "off"
        st = hh.read(3, s, 46, ["Marine"], "T1", 5)
        assert st.cells[0].text == "—" and st.cells[2].status == "warn"
        assert (
            hh.read(3, s, 0, ["hybridreaver", "unknown"], "T7", 5).cells[1].text == "—"
        )


def verify_corruption():
    raw = frame(0, 1, extra=row("HHReaperFlight", (0, 0, 0, 0)))
    invalid = set()
    data = probe.records(raw, invalid=invalid)
    assert ("entry", "HHReaperFlight") in invalid
    data["unit"]["HHHellion"] = []
    data["unit"]["HHReaperFlying"][0] = (200, 0, 0)
    data["entry"]["HHHellionStimDeath"][0] = (1, 1, 2)
    state = view(hh.measure(raw, data, 0, 1, invalid))
    assert state.cells[0].tech[0] == "?" and state.cells[0].count is None
    assert state.cells[2].tech[1] == "?" and state.cells[2].count is None
    data["unit"] = {}
    assert all(
        c.count is None for c in view(hh.measure(raw, data, 0, 1, invalid)).cells
    )
    for slot, p in ((False, 1), (2, 1), (0, True), (0, None)):
        assert hh.measure(raw, data, slot, p, invalid) is None
    data["entry"]["HornerCommander"][1] = (1, 0, 0)
    assert hh.measure(raw, data, 0, 1, invalid) is None


def verify_initial_charge():
    import couple
    from types import SimpleNamespace

    for slot in (0, 1):
        tracker = couple.Tracker()
        app = SimpleNamespace(
            _couple=tracker, in_game=True, demo=False, _current_prestige_index=lambda: 2,
        )
        wave = SimpleNamespace(upcoming={"t": 151}, active=False, wave=None)

        def send(t, elapsed):
            records = b"".join(
                charge(unit.link, 0, unit.period - elapsed, unit.period)
                for unit in hh.MATT
            )
            raw = frame(slot, 2, records)
            f = live.read_frame(raw, {"5-S2-1-7"}, tables, t)
            tracker.observe(f)
            app.game_time = t
            return couple.visible(app, wave, (), 0).systems

        tables = engine.Tables()
        opening = send(1 / 16, 0)
        assert all(c.stock == 0 and c.seconds is c.catch is None for c in opening.cells)
        assert "待校准" in opening.hover(0)[2]
        app.game_time = 29.95
        assert couple.visible(app, wave, (), 0).systems == opening
        synced = send(30, 28.5625)
        assert [c.seconds for c in synced.cells] == [122, 122, 122, 62]
        assert [c.catch for c in synced.cells] == [False, False, False, True]
        # 中盘真实耗尽的整周期仍然是有效读数，不因首帧情况多加固定秒数。
        middle = send(300, 0)
        assert [c.seconds for c in middle.cells] == [150, 150, 150, 90]
        app.game_time = 346
        assert all(c.stock is None for c in couple.visible(app, wave, (), 0).systems.cells)


def run():
    tables = engine.Tables()
    for slot in (0, 1):
        for p in range(4):
            verify(slot, p, tables)
    verify_corruption()
    verify_initial_charge()
    print("霍纳与汉 · 双槽四威望、科技、变形稀疏表、P2 充能边界、P3 防空候选通过")


if __name__ == "__main__":
    run()
