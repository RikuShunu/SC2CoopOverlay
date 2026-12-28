"""纯合成同步帧。覆盖共用 AI 计时器、时停和损坏记录。"""

from struct import pack, pack_into

import ai_clock as ac


def synthetic(t=960, elapsed=938.5, zero=False):
    out = bytearray(19400)
    tick = int(elapsed * 4096)
    stamp = int(t * 4096)
    pack_into("<6I", out, 0, 0x140001, 0, stamp, 86400 * 4096, stamp, 1)
    for index, period, phase in (
        (0, 4096, 2),
        (15705, 102400, 4),
        (17557, 122880, 7),
        (19099, 1792, 1),
        (19228, 11469, 9),
        (19309, 2304, 1),
    ):
        cycle = (period + 255) // 256
        part = ((tick // 256 + (0 if zero else phase)) % cycle) * 256
        pack_into("<6I", out, index + 32, 0x1140001, 0x1000002, part, period, tick, 1)
    return out


def test_cycles():
    for stamp, elapsed in (
        (120, 118.5625),
        (960, 938.5),
        (1020, 988.6875),
        (1050, 1008.4375),
        (1230, 1188.4375),
        (1530, 1472.8125),
        (1620, 1515.0625),
    ):
        for zero in (False, True):
            blob = synthetic(stamp, elapsed, zero)
            assert ac.sample(bytes(blob), stamp) == ac.Sample(stamp, elapsed)
            assert ac.sample(blob, stamp + 1 / 16) is None
            assert ac.sample(blob, stamp + 0.001) is None
    assert ac.sample(synthetic(0.0625, 0), 0.0625) is None
    assert ac.sample(synthetic(960, 961), 960) is None
    assert ac.sample(synthetic(960, 960), 960) is None
    assert ac.sample(synthetic(960, 920.5 + 1 / 4096), 960) is None


def test_corruption():
    frame = synthetic()
    extra = pack("<6I", 0x1140001, 0x1000002, 0, 2048, int(938.5 * 4096), 1)
    assert ac.sample(frame + extra, 960) == ac.Sample(960, 938.5)
    for broken in (
        b"",
        frame[24:],
        frame + frame[:24],
        frame + frame[32:],
        frame[:300] + b"!" + frame[300:],
        frame[:-65],
        frame + extra[:-1],
        frame + extra[:16] + pack("<II", 937 * 4096, 1),
        frame + frame[32 + 15705 : 32 + 15705 + 24],
    ):
        assert ac.sample(broken, 960) is None
    for offset in (0, 15705, 17557, 19099, 19228, 19309):
        for field in (0, 4, 8, 12, 16, 20):
            broken = frame.copy()
            broken[32 + offset + field + 1] ^= 1
            assert ac.sample(broken, 960) is None
    for value in (True, float("nan"), None, 0, "960"):
        assert ac.sample(frame, value) is None


if __name__ == "__main__":
    test_cycles()
    test_corruption()
    print("AI clock OK")
