"""合成双人技能区和任务秒，离线核对 P2 顶栏，不读取游戏与个人设置。"""
from struct import pack

import primal_pack as pp
import probe


def timer(i, left, period, flags=0):
    key = pp.LINKS[i]
    return pack("<BH", 1, len(key)) + key + pack(
        "<III", round(left * 65536), period * 65536, flags
    )


def zone(records):
    buf = bytearray(5600)
    table = probe._ANCHOR + bytes(36) + records
    buf[:len(table)] = table
    for i in range(15):
        j = 490 + 46 * i
        buf[j:j + 4] = probe._MARK
    return bytes(buf)


def data(slot):
    def row(value):
        return [(value if i == slot else 0, 0, 0) for i in range(4)]

    units = {"CoopCasterDehaka": row(1)}
    for name in pp.UNITS:
        units[name] = row(0)
        units[name + "Structure"] = row(1)
    return {
        "entry": {
            "DehakaCommander": row(1), pp.PRESTIGE: row(1),
            "MasteryDehakaBossTimedLife": row(10),
        },
        "unit": units,
    }


def slots():
    for slot in (0, 1):
        def both(payload, slot=slot):
            me = zone(payload)
            ally = zone(b"".join(timer(i, 1, 240) for i in range(3)))
            return ally + me if slot else me + ally

        table = data(slot)
        core = timer(0, 80, 120) + timer(1, 0, 60) + timer(2, 50.5, 240)
        blob = both(core)
        good = pp.measure(blob, table, slot, 2)
        assert good == pp.Sample((80, 0, 50.5), None, 10), good
        assert not pp.measure(blob, table, 1-slot, 2)
        for malformed in (True, False, 0.0, 1.0, -1, 2, "0", None):
            assert pp.measure(blob, table, malformed, 2) is None
        for bad in (None, {"unit": None}, {"unit": {}, "entry": {"DehakaCommander": [None]*4}}):
            assert pp.measure(blob, bad, slot, 2) is None
        for p in (0, 1, 3, None):
            assert pp.measure(blob, table, slot, p) is None
        assert pp.measure(blob, table, slot, 2, {("entry", pp.PRESTIGE)}) is None
        assert pp.measure(blob, table, slot, 2, {("unit", pp.UNITS[0])}).conflict
        assert pp.measure(blob, table, slot, 2, {("unit", pp.UNITS[0] + "Structure")}).left == (None, 0, 50.5)
        for bad in (
            b"", timer(0, 0, 60), timer(0, 230, 360), timer(0, 241, 240),
            timer(0, 0, 240, 1), timer(0, 0, 240) * 2,
        ):
            assert pp.measure(both(bad), table, slot, 2).left == pp.EMPTY
        # 施法器、玩家技能区、另一处本人冷却记录不能互相矛盾。
        extra = bytearray(36)
        extra[0] = 1
        extra[10] = extra[21] = slot + 1
        conflict = blob + extra + timer(1, 31, 240)
        assert pp.measure(conflict, table, slot, 2).left == (80, None, 50.5)
        table["unit"][pp.UNITS[1]][slot] = (1, 0, 0)
        assert pp.measure(blob, table, slot, 2).left[1] is None
        table["unit"][pp.UNITS[0]][slot] = (1, 0, 0)
        assert pp.measure(blob, table, slot, 2).conflict
        table["unit"]["CoopCasterDehaka"][1-slot] = (1, 0, 0)
        assert pp.measure(blob, table, slot, 2) is None


def binary():
    # 经过项目原有 probe.records 连续单位表与升级表，再进入首领模块。
    def row(name, values, stride):
        raw = bytearray(stride - 4)
        raw[-309] = 1
        raw[-113:-105] = pack("<4H", *values)
        raw[-3:] = pack("<BH", 1, len(name))
        return bytes(raw) + name.encode() + b"hB00"

    for slot in (0, 1):
        table = data(slot)
        records = b""
        for key in ("unit", "entry"):
            if key == "entry":
                records += bytes(24) + row("PlayerCommander", (1, 1, 0, 0), 313)
                records += row("DehakaCoopStage2", (0, 0, 0, 0), 313)
            for name, cells in table[key].items():
                records += row(name, [r[0] for r in cells], 1433 if key == "unit" else 313)
        blob = records + zone(timer(2, 21, 240)) + zone(timer(2, 0, 240))
        invalid = set()
        parsed = probe.records(blob, invalid=invalid)
        s = pp.measure(blob, parsed, slot, 2, invalid)
        assert s and s.left == (None, None, (21, 0)[slot]), (s, invalid)


def timing():
    tr = pp.Tracker()
    assert all(r.text == "—" and r.catch is None for r in tr.read(1, 20))
    tr.observe(30, pp.Sample((15.125, 0, 15)))
    assert [r.catch for r in tr.read(30, 45)] == [False, True, True]
    assert tr.read(30)[0].seconds == 16
    assert tr.read(30, 29)[1].catch is None
    tr.observe(30, pp.Sample())
    tr.observe(29, pp.Sample())
    assert tr.read(30, 45)[1].ready
    assert tr.read(75)[0].ready and tr.read(76)[0].text == "—"
    tr.observe(90, pp.Sample((240, 0, 0), 0, 0))
    assert tr.read(90, 120)[1].blocked and tr.read(90, 120)[1].catch is None
    assert tr.read(90, 154)[2].catch and not tr.read(90, 154)[2].ready
    tr.observe(120, pp.Sample((210, 0, 0)))
    assert tr.read(121)[1].blocked and tr.read(122)[1].ready
    tr.observe(150, pp.Sample(conflict=True))
    assert all(r.text == "—" and not r.ready for r in tr.read(150))
    tr.observe(180, None)
    assert all(r.text == "—" for r in tr.read(180))


def manual():
    tr = pp.Tracker()
    assert not tr.mark(3, 10) and not tr.mark(1, float("nan"))
    assert tr.mark(0, 100) and not tr.mark(0, 101)
    a = tr.read(100, 340)
    assert a[0].manual and a[0].catch and a[0].seconds == 240
    assert a[1].blocked and not a[1].ready
    assert tr.read(100, 339.9)[0].catch is False
    assert not tr.read(181)[1].blocked
    assert tr.read(340)[0].ready and tr.read(386)[0].text == "—"
    assert tr.mark(0, 390)
    tr.observe(420, pp.Sample((0, 0, None)))
    assert tr.read(420)[0].seconds == 210
    assert tr.mark(0, 420, undo=True)
    assert tr.read(420)[0].ready
    assert not tr.mark(0, 421, undo=True)
    assert tr.mark(1, 422)
    tr.observe(665, pp.Sample((0, 230, 0), 1, 10))
    assert tr.read(665)[1].seconds == 230 and not tr.read(665)[1].ready
    assert tr.mark(2, 700)
    tr.observe(925, pp.Sample(unavailable=(2,)))
    assert tr.read(925, 941)[2].catch is None
    assert tr.read(940)[2].text == "—" and not tr.read(940)[2].ready
    tr.observe(945, pp.Sample(conflict=True))
    assert not tr.read(945)[2].ready
    tr.observe(950, pp.Sample((0, 0, 0)))
    assert tr.read(952)[2].ready


def test_superseded_marks():
    # 本人手记预计 340 秒转好，更新的读数证明至少要等到 370 秒。
    for i in range(3):
        tr = pp.Tracker()
        assert tr.mark(i, 100)
        left = [None] * 3
        left[i] = 170
        tr.observe(200, pp.Sample(tuple(left), mastery=0))
        row = tr.read(245, 358)[i]
        assert row.seconds == 125 and not row.manual and row.catch is False
        for t in (246, 340):
            row = tr.read(t, 358)[i]
            assert row.seconds is None and row.catch is None and not row.ready
        tr.observe(341, None)
        assert not tr.read(342)[i].ready
        left[i] = 27.25
        tr.observe(343, pp.Sample(tuple(left)))
        assert tr.read(343, 370)[i].catch is False
        assert tr.read(343, 370.25)[i].catch is True
        assert tr.read(370.25)[i].ready

    # 更晚的无效证据同样不能随着丢帧消失，让过期记录重新报好。
    for sample in (
        pp.Sample(unavailable=(0,)),
        pp.Sample(conflict=True),
        pp.Sample(active=0),
    ):
        tr = pp.Tracker()
        tr.mark(0, 100)
        tr.observe(200, sample)
        tr.observe(210, None)
        row = tr.read(340, 358)[0]
        assert row.seconds is None and row.catch is None and not row.ready

    # 别的首领、迟到的旧读数、相符的倒计时都不应误清手计。
    tr = pp.Tracker()
    tr.mark(0, 100)
    tr.mark(1, 190)
    tr.observe(180, pp.Sample((200, None, None), unavailable=(1,)))
    assert tr.read(190)[1].manual
    tr.observe(200, pp.Sample((None, 230, None), unavailable=(0,)))
    tr.observe(210, None)
    row = tr.read(350, 429)[1]
    assert row.manual and row.seconds == 80 and row.catch is False
    assert tr.mark(1, 350, undo=True)
    assert tr.read(351)[1].seconds is None


if __name__ == "__main__":
    slots()
    binary()
    timing()
    manual()
    test_superseded_marks()
    print("P2 三首领双槽、首建与复用、冲突、互斥、手计撤销和波次边界通过")
