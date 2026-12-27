"""离线双槽测试。用脚本常量搭建合成局，包含完整玩家表、技能区和记录表。"""

import ctypes
from struct import pack, pack_into
from types import SimpleNamespace

import live, main, zeratul as z
from test_tychus import binary, record
from test_primal_pack import zone
from test_hierarch import tick, labels
from test_switching import send
from test_tychus_ui import begin
from test_zhcn import choose


def key(name, offset):
    return pack("<BH", 1, len(name)) + name + pack("<II", offset, 2)


def build(
    slot=0,
    p=2,
    number=2,
    left=0,
    *,
    hint=0,
    artifact=0,
    pickup=0,
    hero=1,
    owner=None,
    duplicate=False,
    ended=0,
    damage=False,
    period=180,
    extra=None,
):
    def row(n, ally=0):
        v = [n, ally] if slot == 0 else [ally, n]
        return [(i, 0, 0) for i in v + [0, 0]]

    u = {
        "Pylon": row(16),
        "ZeratulCoop": row(hero),
        "ZeratulACArtifact": row(1),
        "ZeratulArtifactPickup1": row(0),
        "ZeratulArtifactPickup2": row(pickup, 1),
        "ZeratulArtifactPickup3": row(0),
        "ZeratulArtifactPickupUnlimited": row(0),
        "ProphecyArtifactHintUnit": row(0, 1),
        "ZeratulStalker": row(10),
        "SCV": row(0, 6),
    }
    d = {
        "PlayerCommander": row(1, 1),
        "RaynorCommander": row(0, 1),
        "ZeratulCommander": row(1),
        "ProphecyArtifactsDiscovered": row(ended, 1),
        z.UNLIMITED: row(max(0, number - 4) if extra is None else extra),
        **{
            "ZeratulArtifactTier" + str(n): row(int(n < number), 1) for n in range(1, 4)
        },
    }
    if p:
        d["CommanderPrestigeZeratul" + live.PRESTIGE["Zeratul"][p - 1]] = row(1)
    meta = b"1-S2-1-11 Zeratul    1-S2-1-12 Raynor" + bytes(400)
    ps = 512
    b = bytearray(1040)
    b[ps - 44 : ps - 8] = z.HINTS
    b[48:76] = z.MARK
    pack_into("<I", b, ps - 48, 173)
    pack_into("<III", b, ps - 8, hint, artifact, number)
    pack_into("<I", b, ps + 277, slot + 1 if owner is None else owner)
    if damage:
        b[ps - 29] ^= 1
    header = b"".join(
        key(z.PREFIX + k, v)
        for k, v in (
            (b"ZeratulProphecyArtifactNumber", ps),
            (b"Fenix_ChampionAvengingProtocolBuffStackMaxCount", 48),
            (b"ZeratulPlayer", ps + 277),
            (b"ZeratulProphecyCamera", ps - 48),
            (b"ZeratulProphecyHintUnit", ps - 8),
        )
    )
    payload = b"" if left is None else record(left, period, key=z.VISION)
    local = zone(payload * (2 if duplicate else 1))
    ally = zone(record(54, 90, key=z.VISION))
    return (
        meta
        + (ally + local if slot else local + ally)
        + header
        + pack("<I", len(b))
        + bytes(b)
        + binary({"unit": u, "entry": d})
    )


def player_case(tables, slot, p):
    def read(t=300, **kwargs):
        return live.read_frame(build(slot, p, **kwargs), {"1-S2-1-11"}, tables, t)

    f = read()
    assert (f.cid, f.slot, f.ally, f.prestige) == (
        "Zeratul",
        slot,
        "Raynor",
        p,
    ), f
    assert f.prophecy == z.Sample(p, 2, True, 0, 0, False), f.prophecy
    assert read(hero=0).prophecy.alive is False
    assert read(left=54.2).prophecy.left > 54
    assert read(left=None).prophecy.left is None
    assert read(duplicate=True).prophecy.left is None
    assert read(left=-0.01).prophecy.left == 0
    assert read(left=-1).prophecy.left is None
    assert read(ended=1).prophecy is None
    assert read(pickup=1).prophecy.started
    assert read(hint=32).prophecy.started
    assert read(owner=2 - slot).prophecy is None
    assert read(damage=True).prophecy is None
    assert (read(number=3).prophecy is None) == (p == 3)
    assert (read(number=5).prophecy is not None) == (p == 2)
    a = SimpleNamespace(
        demo=False,
        in_game=True,
        _reading=False,
        _current_prestige_index=lambda: p,
        game_time=300,
    )

    def push(t, **kw):
        a.game_time = t
        tr.observe(read(t, **kw))
        return tr.cue(a, True)

    tr = z.Tracker()
    assert not push(300, number=1, artifact=123)
    assert not push(330, number=1, artifact=123)
    assert not push(360, artifact=123, left=1)
    assert not push(390, artifact=123)
    assert not push(419.95, artifact=123)
    assert push(420, artifact=123) == ("idle", z.REMINDER)
    assert not tr.cue(a, False)
    a.game_time = 424
    assert not tr.cue(a, True)
    assert not push(450, artifact=123)
    for kw in ({"hint": 1}, {"pickup": 1}, {"artifact": 52}):
        tr = z.Tracker()
        assert not push(300) and not push(315, **kw) and not push(345)
        assert not push(375)
    tr = z.Tracker()
    assert not push(300) and not push(317, hero=0) and not push(330)
    assert not push(365) and push(395)
    # 同片在已就绪后重新进 10 秒施法冷却，丢了中间记录也不应再提示。
    for missing in (False, True):
        tr = z.Tracker()
        assert not push(480)
        if missing:
            assert not push(495, left=None)
        assert not push(510, left=7, period=10)
        assert not push(540, period=10) and not push(570, period=10)
        if p != 3:
            assert not push(600, number=3)
            assert push(630, number=3) == ("idle3", z.REMINDER)
    if p:
        # 本人已核对，首帧只有默认威望，没有可用的预言数据。
        def initial(me, damaged):
            return live.read_frame(
                build(me, 0, damage=damaged), {"1-S2-1-11"}, tables, 300
            )

        for me, damaged in ((slot, True), (1 - slot, True), (slot, False)):
            tr = z.Tracker()
            tr.observe(initial(me, damaged))
            assert not push(450, left=10) and not push(480)
            assert bool(push(510)) == (me == slot and damaged)
        # 预置首片不证明 P0。先读到英雄或技能的已确认威望、或换槽，均不可纠正。
        for me, hero, left, accept in (
            (slot, 0, None, True),
            (1 - slot, 0, None, False),
            (slot, 1, None, False),
            (slot, 0, 0, False),
            (slot, 0, 5, False),
        ):
            tr = z.Tracker()
            for t in (30, 60):
                tr.observe(
                    live.read_frame(
                        build(
                            me,
                            0,
                            number=1,
                            hero=hero if t == 30 else 0,
                            artifact=77,
                            left=left if t == 30 else None,
                        ),
                        {"1-S2-1-11"},
                        tables,
                        t,
                    )
                )
            assert not push(90, number=1, hero=0, artifact=77, left=None)
            assert tr.confirmed == accept
            assert not push(480, artifact=77)
            assert bool(push(510, artifact=77)) == accept
            if p == 2:
                assert not push(780, number=4)
                assert bool(push(810, number=5)) == accept
    if p == 2:
        for n in (101, 102, 103, 104):
            assert read(number=n).prophecy.number == n
        for extra in (100, 101):
            assert read(number=105, extra=extra).prophecy is None
        assert read(number=104, extra=99).prophecy is None
        tr = z.Tracker()
        tr.observe(initial(slot, True))
        assert not push(800, number=4)
        assert push(830, number=5) == ("normal", z.FOURTH)
        tr = z.Tracker()
        assert not push(500, number=4)
        assert push(530, number=5) == ("normal", z.FOURTH)
        assert push(560, number=5) == ("idle3", z.REMINDER)
        assert not push(590, number=5)
        assert not push(620, number=4)
        assert not push(650, number=5)


def tests(tables):
    for slot in (0, 1):
        for p in range(4):
            player_case(tables, slot, p)
    print(
        "Zeratul: binary frames, P0-P3, both slots, cross-owner, acted, dead, expired, P2 fourth OK"
    )


def ui(a):
    for i, ally in enumerate(("Artanis", "Raynor", "Swann")):
        begin(a, 18)
        try:
            send(
                a,
                live.Frame(
                    18, None, cid="Zeratul", ally=ally, lines={}, slot=i % 2, prestige=0
                ),
            )
            assert tick(a, 19) == z.INTRO.get(ally, z.INTRO[""])
            assert a._face == ("braid" if i == 0 else "normal")
            assert labels(a, "speech_text") == a._speech[1:]
            assert tick(a, 22) != z.INTRO.get(ally, z.INTRO[""])
        finally:
            a._end_game()
    begin(a, 300)
    try:
        for t in (300, 330):
            send(a, live.read_frame(build(), {"1-S2-1-11"}, a.data, t))
        assert tick(a, 330) == z.REMINDER, (a._speech, a._prophet.__dict__)
        assert a._face == "idle"
        assert labels(a, "speech_text") == z.REMINDER[1:]
        assert tick(a, 334) != z.REMINDER
        assert tick(a, 587)[0] == "red" and a._face in ("wave", "left", "storm")
    finally:
        a._end_game()
    choose(a, "Zeratul", 0)
    a.enter_demo()
    try:
        for p in range(4):
            choose(a, "Zeratul", p)
            for pct in (50, 100, 200):
                for key in ("pet_zoom", "pet_actor", "pet_gauge", "pet_bubble"):
                    a.zoom_vars[key].set(pct)
                a.resize_pet()
                for t in (1379, 1383, 1386, 1398):
                    tick(a, t)
                    assert a._face in (
                        "normal",
                        "idle",
                        "idle3",
                        "regroup",
                        "left",
                        "storm",
                    )
                    assert len(a.pet.find_withtag("avatar")) == 1
                    assert labels(a, "time_text") == (a._dial_text,)
                    assert labels(a, "speech_text") == a._speech[1:], (
                        p,
                        t,
                        pct,
                        a._speech,
                        labels(a, "speech_text"),
                    )
                    if t == 1398:
                        assert (
                            a._face == ("storm" if p == 3 else "left")
                            and "左上" in a._speech[1]
                        )
    finally:
        a.toggle_demo()
    print(
        "Zeratul: Tk opening, actual parser→panel, 48 demo states, loss and red priority OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(
        sound=False,
        voice=False,
        auto_commander=True,
        auto_army=True,
        auto_upgrades=True,
        suggest_first=False,
        persistent_bubble=True,
    )
    try:
        tests(app.data)
        ui(app)
    finally:
        app.shutdown()
