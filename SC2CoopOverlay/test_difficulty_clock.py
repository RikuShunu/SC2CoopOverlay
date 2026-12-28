"""合成双人升级缓存，验证版式、相互校验和双帧确认。"""
from hashlib import sha256
from itertools import product
from struct import pack, pack_into
from unittest.mock import patch

import difficulty_clock as dc


_ROOT = 256
_SIZE = 817
_ANCHOR = b"libCOMI_gv_cM_CoopAI_CachedUpgradeData"
_TIMES = {i: pack("<74i", *(4096 * (j + i) for j in range(74))) for i in range(1, 5)}
_HASHES = {i: sha256(row).hexdigest() for i, row in _TIMES.items()}


def _field(name, offset):
    return pack("<BH", 1, len(name)) + name + pack("<II", offset, 2)


def _blob(pair=(1, 4), t=30):
    buf = bytearray(_ROOT + 9 * _SIZE + 8)
    for i, marker in enumerate((b"gt_Init01LoadData_Func", b"gt_Init02Players_Func",
                                b"gt_Init03LoadingComplete_Func")):
        pos = 16 + i * 64
        buf[pos:pos + len(marker)] = marker
        pack_into("<II", buf, pos + len(marker) + 1, pos, i + 1)
    for i in range(9):
        pack_into("<BII", buf, _ROOT + i * _SIZE, 0, 6, 0)
    for i, level in enumerate(pair, 3):
        pos = _ROOT + i * _SIZE
        pack_into("<BII", buf, pos, 1, level, 74)
        pack_into("<74I", buf, pos + 13, *range(100 * i, 100 * i + 74))
        buf[pos + 417:pos + 713] = _TIMES[level]
    return (pack("<I", len(buf)) + buf + _field(_ANCHOR, _ROOT)
            + _field(b"libCOMI_gv_cM_CoopAI_Players", _ROOT - 4)
            + _field(b"libCOMI_gv_cM_CoopAIPlayer_AttackGroup", _ROOT + 9 * _SIZE)
            + pack("<6I", 0x140001, 0, t * 4096, 86400 * 4096, t * 4096, 1))


def test_layout():
    raw = _blob()
    assert dc.sample(raw, 30) is None  # 合成时间表未经认可
    assert len(set(dc._PROFILES.values())) == 4
    with patch.object(dc, "_PROFILES", _HASHES):
        for pair in product(range(1, 5), repeat=2):
            assert dc.sample(_blob(pair), 30) == dc.Sample(30, pair)
        assert dc.sample(raw, 60) is None
        for invalid in (None, b"", raw[:-1], raw + raw, raw + _field(_ANCHOR, _ROOT),
                        raw.replace(b"Init02Players", b"Init02Unknown"),
                        raw.replace(b"CoopAI_Players", b"CoopAI_Invalid"),
                        raw.replace(pack("<II", _ROOT + 9 * _SIZE, 2),
                                    pack("<II", _ROOT + 9 * _SIZE + 1, 2))):
            assert dc.sample(invalid, 30) is None
        for i in (3, 4):
            pos = 4 + _ROOT + i * _SIZE
            # 初始化、档位、数量、引用、重复引用、时间表与未使用的保留项分别损坏。
            for rel, val in ((0, 0), (1, 2), (1, 6), (5, 73), (9, 1), (13, 0),
                             (17, i * 100), (309, 1), (413, 1), (417, 9), (713, 9)):
                blob = bytearray(raw)
                pack_into("<B" if rel == 0 else "<I", blob, pos + rel, val)
                assert dc.sample(blob, 30) is None
        # 两侧槽位平移一行，不能碰巧选中一对可用档位。
        blob = bytearray(raw)
        pos = 4 + _ROOT + 2 * _SIZE
        blob[pos:pos + 2 * _SIZE] = blob[pos + _SIZE:pos + 3 * _SIZE]
        assert dc.sample(blob, 30) is None


def test_confirmation():
    low, high = (1, 2), (3, 4)
    tracker = dc.Tracker()
    for s in (dc.Sample(30, low), None, dc.Sample(30, low), dc.Sample(15, low),
              dc.Sample(96, low), dc.Sample(97, (1, 6)), dc.Sample(98, (True, 2))):
        assert tracker.observe(s) is None
    assert tracker.observe(dc.Sample(161, low)) == low
    for s in (None, dc.Sample(150, high), dc.Sample(float("nan"), high),
              dc.Sample(161, high), dc.Sample(162.1, high), dc.Sample(180, (3,))):
        assert tracker.observe(s) == low
    assert tracker.observe(dc.Sample(192, high)) is None
    assert tracker.observe(dc.Sample(222, high)) == high
    assert tracker.observe(None) == high
    # 同图换局由调用方更换跟踪器，不能继承上局的确认。
    assert dc.Tracker().observe(dc.Sample(30, low)) is None


if __name__ == "__main__":
    test_layout()
    test_confirmation()
    print("双人难度档位、缓存完整性、异常帧与两帧确认通过")
