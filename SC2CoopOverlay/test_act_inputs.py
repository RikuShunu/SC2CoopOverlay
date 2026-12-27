"""ACT 输入回归。合成二人区、第三至十五槽和多表，不启游戏、窗口或文件监听。"""
from struct import pack_into
from types import SimpleNamespace as NS
from unittest.mock import patch

import act_live as a
import live
import probe


def packet(*, pad=0, distance=5204):
    """每个槽的生产、损失、击杀分项故意设为不同的值。"""
    b = bytearray(distance * 15 + 200)
    for slot in range(15):
        anchor = slot * distance + 100
        at = anchor + 60
        if slot < 2:
            b[anchor:anchor + len(probe._ANCHOR)] = probe._ANCHOR
        for i in range(15):
            k = at + i * 46
            b[k:k + 4] = probe._MARK
        w = [0] * 159
        w[0] = w[4] = 4096 * (slot + 10)
        w[1] = 256 * (slot + 1)
        w[9] = 50
        w[38], w[43] = 1000 + slot, 2000 + slot
        w[58], w[63] = 100 + slot, 200 + slot
        w[138], w[143] = 300 + slot, 400 + slot
        pack_into("<159q", b, at + 2489 + pad, *w)
    return bytes(b)


def frame(slot=0):
    names = ("Artanis", "Karax")[::1 if not slot else -1]
    return NS(slot=slot, cid=names[0], prestige=0, ally=names[1], ally_p=2)


def decode(b, slot=0):
    names = ("1-S2-1-1", "1-S2-1-2")
    return a.decode(b, frame(slot), {}, names if not slot else names[::-1], audit_waves=True)


def test_support():
    main = {"unit": {"Queen": [(i, 0, 0) for i in (90, 80, 3, 4)]}}
    extra = {"Queen": ((5, 8), (6, 9))}
    expected = tuple((i - 1, "Queen", i) for i in range(3, 7))
    assert a._support({}, extra, ()) == expected[2:]
    assert a._support(None, extra, ()) == expected[2:]
    assert a._support(main, None, ()) == expected[:2]
    assert a._support(main, extra, ()) == expected
    assert a._support(main, extra, {("entry", "Queen")}) == expected
    # 不检查玩家槽、其他兵种或队列等与辅助单位在场数无关的值。
    tiny = {"unit": {"Queen": [None, None, (3,), (4,)], "Marine": None}}
    assert a._support(tiny, extra, {("unit", "Marine")}) == expected
    assert a._support(main, extra, {("unit", "Queen")}) is None
    assert a._support(main, extra, None) is None
    assert a._support({}, extra, {("unit", "Observer")}) is None
    assert a._support({}, {}, ()) == ()
    for data, other in (({"unit": True}, extra), (None, False), ((1,), None)):
        assert a._support(data, other, ()) is None
    for invalid in (None, (), ((5, 2),), ((-1, 0), (0, 0)), ((True,), (0,)),
                    ((65536,), (0,)), ((5,), ()), ((5,), None), (("5",), (0,))):
        assert a._support(main, {"Queen": invalid}, ()) is None
    assert a._support({"unit": {"Queen": ((0,), (1,), (2,))}}, extra, ()) is None


def test_players_and_slots():
    for pad in range(0, 18, 2):
        b = packet(pad=pad)
        one = decode(b)
        two = decode(b, 1)
        assert one.pair == two.pair[::-1] and one.tags == two.tags[::-1]
        assert one.components[0] == two.components[0][::-1] == ((1000, 2000), (1001, 2001))
        assert one.components[1] == two.components[1] == tuple(
            (300 + i, 400 + i, 100 + i, 200 + i) for i in range(2, 15)
        )
        assert one.enemy == two.enemy == ((1410, 610), (1418, 618))
    for handles in (None, (), ("a",), ("", "b"), ("a", "a"), (None, "b"), ("角色", "b")):
        assert a.decode(b, frame(), {}, handles) is None
    assert not a.decode(b, frame(True), {}, ("a", "b"))
    assert decode(b[:8000]) is None


def test_bad_enemy():
    b = packet()
    good = decode(b)
    def broken(raw):
        s = decode(bytes(raw))
        assert s.pair == good.pair and s.tags == good.tags
        assert s.enemy == () and s.components == (good.components[0], ())
    for i in range(2, 15):
        start = 160 + 5204 * i
        for offset, size in ((0, 15 * 46), (46 * 7, 4)):
            x = bytearray(b)
            x[start + offset:start + offset + size] = bytes(size)
            broken(x)
        broken(b[:start] + b[start + 5204:])
        broken(b[:start + 2489 + 1271])
        for k, value in ((58, -1), (63, 10_000_000), (138, -2), (143, 10_000_000),
                         (1, -256), (6, 1)):
            x = bytearray(b)
            pack_into("<q", x, start + 2489 + k * 8, value)
            broken(x)
    x = bytearray(b)
    start = 160 + 5204 * 8 + 2489
    x[start:start + 1272] = bytes(1272)
    assert decode(bytes(x)).components[1][6] == (0, 0, 0, 0)
    pack_into("<q", x, start, -256)
    broken(x)
    # 旧版可能在不同候选偏移读出两个自洽向量。不得擅自选其中一个。
    x = bytearray(b)
    pack_into("<q", x, start + 9 * 8, 0)
    broken(x)
    assert a.vector(b, -1) is None and a._enemy(b, -1) == ()
    # 所有候选偏移都为空时可跳过空槽的重复解包。
    with patch.object(a, "_VECTOR", NS(size=1272)):
        assert a.vector(bytes(2489 + 1272 + 16), 0, player=False) == (0,) * 159


def test_switch():
    # 实际 read_frame 开关。身份表和玩家分项只在确认身份且开启时使用。
    blob = b"1-S2-1-1 Artanis    1-S2-1-2 Karax " + packet()
    tb = NS(comps=[], commander_by_id={"Artanis": 1, "Karax": 2},
            upgrade_rules={k: {"tracks": []} for k in ("Artanis", "Karax")})
    rows = {"unit": {}, "created": {},
            "entry": {"PlayerCommander": [(1, 0, 0), (1, 0, 0)],
                      "ArtanisCommander": [(1, 0, 0), (0, 0, 0)],
                      "KaraxCommander": [(0, 0, 0), (1, 0, 0)]}}
    mine = {"1-S2-1-1"}
    with (patch.object(live, "records", return_value=rows),
          patch.object(live.adun, "measure", return_value=None),
          patch.object(a, "decode", wraps=a.decode) as call,
          patch.object(a, "tag", wraps=a.tag) as tags,
          patch.object(a, "_support", wraps=a._support) as support,
          patch.object(a, "_enemy", wraps=a._enemy) as slots):
        assert live.read_frame(blob, mine, tb, 30).act is None
        assert live.read_frame(blob, mine, tb, 30, act=False).act is None
        for handles in (set(), mine | {"1-S2-1-2"}):
            assert live.read_frame(blob, handles, tb, 30, act=True).act is None
        assert call.call_count == slots.call_count == tags.call_count == support.call_count == 0
        f = live.read_frame(blob, mine, tb, 30, act=True)
        assert f.act and f.act.pair[0].killed == 3000 and not f.act.components
        assert call.call_count == 1 and tags.call_count == 2
        assert slots.call_count == support.call_count == 0


if __name__ == "__main__":
    test_support()
    test_players_and_slots()
    test_bad_enemy()
    test_switch()
    print("ACT inputs: support, ownership, 13 slots, damage/absence, ACT off/on OK")
