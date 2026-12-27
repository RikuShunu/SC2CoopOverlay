"""快照中的相邻记录。测试用独立逐点展开法比对区段和顺序，所有名字均为合成。"""

import random
import struct

import probe


def reference(loc):
    result = {}
    for stride in (313, 1433):
        valid = set()
        for i in loc:
            chain = []
            while i in loc:
                chain.append(i)
                i += stride + len(loc[i])
            if len(chain) >= 5:
                valid.update(chain)
        for i in sorted(valid, reverse=True):
            result.setdefault(i, set()).add(stride)
    return result


def check(gaps, omitted=()):
    marks = [b"A1", b"V", b"Long-Name:5.6", b"B_2", b"XyZ9"]
    blob = bytearray(400)
    for idx, gap in enumerate(gaps):
        label = marks[idx % len(marks)]
        if idx in omitted:
            label = b"?" * len(label)
        blob.extend(struct.pack("<BH", 1, len(label)))
        blob.extend(label)
        blob.extend(bytes(gap - 3))
    loc = probe.locate_names(bytes(blob))
    expected = reference(loc)
    actual = probe.find_runs(loc)
    assert list(actual.items()) == list(expected.items())
    return actual


if __name__ == "__main__":
    for gap in (313, 1433):
        for n in range(18):
            assert len(check([gap] * n)) == (n if n >= 5 else 0)
            for idx in range(n):
                check([gap] * n, (idx,))
    shared = check([313] * 4 + [1433] * 5)
    assert sum(value == {313, 1433} for value in shared.values()) == 1
    rng = random.Random(6107)
    for _ in range(40):
        check(rng.choices([313, 1433, 309, 1450], weights=[45, 45, 6, 4], k=200))
    print("Record layouts, minimum length, invalid names and mixed sections OK")
