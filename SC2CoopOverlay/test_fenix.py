"""三套战甲、六名勇士和备用机体。使用合成双人关键帧和真实的 Tk 挂件。"""

import ctypes
from dataclasses import replace
from struct import pack

import dialogue
import engine
import fenix
import fenixstrip
import live
import main
import nuclear
from test_hierarch import tick
from test_nova import econ, key
from test_zhcn import choose
from tests071 import row


def sample(
    tables,
    slot=0,
    p=1,
    clocks=((60, 120), (115, 120), (0, 15)),
    rank=15,
    active=1,
    bad=False,
    duplicate_units=(),
):
    def at(n, other=0):
        return (n, other, 0, 0) if slot == 0 else (other, n, 0, 0)

    head = b"5-S2-1-7\0Fenix\0" + bytes(25) + b"5-S2-1-8\0Abathur\0" + bytes(64)
    units = {"SoACasterFenix": 1, "Probe": 20, "Nexus": 1}
    units.update({n: int(i == active) for i, n in enumerate(fenix.ACTORS)})
    for i, (base, champion) in enumerate(fenix.RESERVES.values()):
        units[base] = i
        units[champion] = int(i != 4)
    entries = {
        "FenixCommander": at(1),
        "AbathurCommander": at(0, 1),
        "PlayerCommander": at(1, 1),
        "CommanderLevel": at(rank, 15),
        "FenixNetworkedSuperiority": at(1),
    }
    if p:
        entries["CommanderPrestigeFenix" + live.PRESTIGE["Fenix"][p - 1]] = at(1)
    data = (
        head
        + b"".join(row(k, at(v, 9), unit=True) for k, v in units.items())
        + b"".join(row(k, at(1, 9), unit=True) for k in duplicate_units)
        + bytes(64)
    )
    data += b"".join(row(k, v) for k, v in entries.items()) + bytes(64)

    def region(corrupt, rows):
        z = bytearray(econ(0, True))
        payload = b"".join(
            key(n) + pack("<III", int(left * 65536), total * 65536, 0)
            for n, (left, total) in zip(fenix.LINKS, rows)
        )
        if corrupt:
            payload *= 2
        z[20 : 20 + len(payload)] = payload
        return z

    mine = region(bad, clocks)
    other = region(False, [(12, 15)] * 3)
    data += mine + other if slot == 0 else other + mine
    return live.read_frame(data, {"5-S2-1-7"}, tables, 600)


def conflicts(tables, slot):
    # 用 P2 实际开局时钟剩余量构造 P1 开局，测试锁定和向上取整。
    opening = ((1.4375, 240),) * 3
    locked = sample(tables, slot, clocks=opening, rank=2, active=-1).suits
    assert fenix.read(locked, 1, 0).status == ("2s", "2s", "锁")
    assert fenix.read(locked, 1, 1.4375).status == ("可", "可", "锁")
    for p in range(4):
        conflict = sample(tables, slot, p, rank=2, active=2).suits
        reading = fenix.read(conflict, p, 0)
        assert reading.deployed is None and reading.status[2] == "锁"
        assert "待确认" in reading.detail() and "在场" not in reading.status

    for first in ((137, 300), (1.4375, 240), (60, 120), (0, 120)):
        frame = sample(tables, slot, clocks=(first, (0, 120), (0, 15)), active=0)
        reading = fenix.read(frame.suits, 1, 0)
        assert reading.deployed is None and reading.status == ("—",) * 3
        assert reading.active[0] and frame.backups["军团士兵"] == 0
    repair = sample(tables, slot, clocks=((3.25, 300), (119, 120), (0, 15))).suits
    assert fenix.read(repair, 1, 3).hover(6)[2] == "修复中 · 剩 1 秒 · 3秒前"
    assert fenix.read(repair, 1, 3.25).status == ("可", "在场", "可")
    assert fenix.read(repair, 1, 19).status == ("可", "100s", "可")
    frame = sample(tables, slot, duplicate_units=("FenixDragoon",))
    assert fenix.read(frame.suits, 1, 0).deployed is None
    assert frame.backups["军团士兵"] == 0
    frame = sample(tables, slot, duplicate_units=("FenixKaldalisZealot", "AdeptFenix"))
    assert frame.suits.active[:2] == (None, True)
    assert "军团士兵" not in frame.backups and "使徒" not in frame.backups
    assert frame.backups["不朽者"] == 2
    assert fenix.read(frame.suits, 1, 0).deployed == 1


def check(a):
    for slot in (0, 1):
        conflicts(a.data, slot)
        for p in range(4):
            f = sample(a.data, slot, p)
            assert f.slot == slot and f.cid == "Fenix" and f.prestige == p
            assert list(f.backups.values()) == [0, 1, 2, 3, 5]
            s = f.suits
            assert s.active == (True, True, True, True, False, True)
            assert s.deployed == 1
            assert fenix.read(s, p, 46).age is None
            assert fenix.read(s, (p + 1) % 4, 1).age is None
            if p != 1:
                assert not s.timers
        assert sample(a.data, slot, bad=True).suits.timers is None
        assert not sample(
            a.data, slot, clocks=((121, 120), (115, 120), (0, 15))
        ).suits.timers
        f = sample(a.data, slot)
        s = f.suits
        assert fenix.read(s, 1, 1).status == ("59s", "在场", "可")
        assert fenix.read(s, 1, 15).status == ("45s", "100s", "可")
        for left, life in ((1, 6), (0, 5), (15, 20)):
            arbiter = replace(s, deployed=2, timers=(*s.timers[:2], (left, 15)))
            assert fenix.read(arbiter, 1, life - 0.01).status[2] == "在场"
            assert fenix.read(arbiter, 1, life).status[2] == "可"
            assert fenix.read(replace(arbiter, p=2), 2, life).deployed == 2
        assert fenix.read(replace(s, level=2), 1, 0).status[-1] == "锁"
        assert fenix.read(replace(s, deployed=None), 1, 0).status == ("—",) * 3
        assert (
            fenix.read(
                sample(a.data, slot, clocks=((220, 300), (120, 120), (1, 15))).suits,
                1,
                0,
            ).status[0]
            == "修220"
        )
        for p in (0, 2, 3):
            assert (
                sample(a.data, slot, p, clocks=((3, 15),) * 3).suits.timers
                == ((3, 15),) * 3
            )
    print(
        "Fenix: both slots / 4 prestiges, active pilots, repair and unknown, opening and P1 suit timers OK"
    )
    choose(a, "Fenix", 1)
    a._start_game(engine.GameSnapshot(600, "往日神庙"))
    if not a.collapsed:
        a._toggle_collapsed()
    a.apply_live(a._sync_token, f)
    tick(a, 601)
    assert "阿巴瑟" in a.ally_label.cget("text")
    assert fenixstrip.counts(a) == (0, 1, 2, 3, None, 5)
    assert a.cells["军团士兵"].get() == "0"
    assert len(a.pet.find_withtag("hero_live")) == 5
    assert "无备用" in a.plan("Fenix", 1, 32, None, None)[2]
    a.task_inputs["Fenix", "军团士兵"] = "1"
    a.task_inputs["Fenix", "侦察机"] = "0"
    assert fenixstrip.counts(a)[4] == 0
    assert not a.plan("Fenix", 1, 32, None, None)[2]  # 摩约未在役
    a.task_inputs.pop(("Fenix", "军团士兵"))
    a.task_inputs.pop(("Fenix", "侦察机"))
    a._nuclear.observe(601, (nuclear.Contact(2, 1, 1, 1, 1),))
    for zoom, part in ((50, 50), (50, 100), (100, 100), (145, 100), (200, 200)):
        a.cfg.update(pet_zoom=zoom, pet_actor=part, pet_gauge=part, pet_bubble=part)
        a.changed()
        l = a.pet_layout()
        assert len(a.pet.find_withtag("avatar")) == 1
        left, top, right, bottom = a.pet.bbox("avatar")
        assert 0 <= left < right <= l.w and 0 <= top < bottom <= l.h - l.strip
        assert a.pet.bbox("nuclear")[3] <= l.h - l.strip, (l, a.pet.bbox("nuclear"))
        for tag in ("suit_icon", "suit_text"):
            items = a.pet.find_withtag(tag)
            assert len(items) == 3
            for idx, item in enumerate(items):
                x, y, r, b = a.pet.bbox(item)
                assert 0 <= x < r <= l.w and l.h - l.strip <= y < b <= l.h, (
                    tag,
                    l,
                    (x, y, r, b),
                )
                assert fenixstrip.index(l, (x + r) / 2, (y + b) / 2) == idx + 6
    a.task_inputs[("Fenix", "航母")] = "3"
    tick(a, 646)
    assert fenixstrip.counts(a) == (None,) * 5 + (3,)
    assert (
        a.cells["军团士兵"].get() == "—" and not a.plan("Fenix", 1, 32, None, None)[2]
    )
    a.game_time = 660
    a.apply_live(a._sync_token, replace(f, t=660))
    assert fenixstrip.counts(a)[0] == 0
    a.game_time = 690
    a.apply_live(a._sync_token, live.Frame(690, None))
    assert fenixstrip.counts(a)[0] is None
    a._end_game()
    assert not a._fenix and not a.backups
    print(
        "Fenix: Tk mini and expanded readings, stale, manual override, hover indexes, party label and reset OK"
    )


def switching(a):
    first = sample(a.data, slot=0, p=1)
    second = sample(a.data, slot=1, p=2, active=2, clocks=((3, 15),) * 3)
    other = live.Frame(
        600, None, cid="Raynor", slot=1, ally="Fenix", prestige=3, lines={}
    )
    key = ("Fenix", "军团士兵")
    for frame in (first, other, second):
        a._start_game(engine.GameSnapshot(600, "往日神庙"))
        if not a.collapsed:
            a._toggle_collapsed()
        a.apply_live(a._sync_token, frame)
        tick(a, 600)
        assert a._current_commander()["id"] == frame.cid
        assert a._current_prestige_index() == frame.prestige
        assert key not in a.task_inputs
        if frame is first:
            previous = a._sync_token
            a.task_inputs[key] = "7"
            for cid in (
                "Nova",
                "Dehaka",
                "Vorazun",
                "Raynor",
                "Artanis",
                "Stukov",
                "Abathur",
                "Alarak",
            ):
                choose(a, cid, 1)
                assert not a.pet.find_withtag("reserve_icon")
                assert not a.pet.find_withtag("hero_live")
            choose(a, "Fenix", 1)
            assert a.cells[key[1]].get() == "7" and fenixstrip.counts(a)[0] == 7
            assert fenix.visible(a).deployed == 1
        elif frame is other:
            a.game_time = 630
            a.apply_live(previous, replace(first, t=630))
            tick(a, 630)
            assert not a._fenix and not a.backups
            assert not a.pet.find_withtag("reserve_icon")
        else:
            assert fenix.visible(a).deployed == 2
            assert fenixstrip.counts(a) == (0, 1, 2, 3, None, 5)
            assert a.cells[key[1]].get() == "0"
        a._end_game()
    print("Fenix: eight commander switches, stale token, new slot and manual reset OK")


def preview(a):
    choose(a, "Fenix", 1)
    a.enter_demo()
    try:
        faces = set()
        for t, state in (
            (1378, "normal"),
            (1382, "normal"),
            (1386, "regroup"),
            (1390, "idle"),
            (1397, "wave"),
            (1412, "wave"),
        ):
            a._nag.clear()
            tick(a, t)
            assert a._face == state, (t, a._face)
            assert len(a.pet.find_withtag("avatar")) == 1
            layout = a.pet_layout()
            assert a.pet.bbox("avatar")[3] <= layout.h - layout.strip
            faces.add(str(a.avatar("Fenix", state)))
            if t == 1378:
                assert a._speech[2] == dialogue.FENIX_RESERVE, a._speech
            if t == 1390:
                assert "空转" in a._speech[1] and "60" in a._speech[1]
            if t == 1397:
                assert a._speech[0] == "red" and "15秒" in a._speech[1]
        assert len(faces) == 4
        a.cfg.update(pet_zoom=100, pet_actor=200, pet_gauge=50, pet_bubble=50)
        tick(a, 1378)
        layout = a.pet_layout()
        _, top, _, bottom = a.pet.bbox("avatar")
        assert 0 <= top < bottom <= layout.h - layout.strip
    finally:
        a.toggle_demo()
    print("Fenix: four portraits, reserve cue, research timeout and 15s warning OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        check(a)
        switching(a)
        preview(a)
    finally:
        a.shutdown()
