"""虚空撕裂晚加入。末段记录为合成帧，未将其当作实战亮灯证据。"""

from struct import pack, pack_into

import ai_clock
import engine
import void_clock as vc
import waveclock
from test_ai_clock import synthetic
from test_void_clock import snapshot


def make(index, elapsed, delay=1.4375, reset=None):
    t = elapsed + delay
    starts = vc.STARTS[vc.BRANCHES[index]]
    # 沿用旧测试中的地图结构，只保留到脚本区结尾，分开构造游戏钟与 AI 钟。
    core = snapshot(index, t, delay - 1.4375)
    block = core[: vc._layout(core)[1]]
    rows = []
    for pos, duration in enumerate(starts):
        if pos >= 6 and reset is not None:
            flag, part, duration, wall = 2, elapsed - reset, 180, elapsed
        elif elapsed < duration:
            flag, part, wall = 2, elapsed, elapsed
        else:
            flag, part, wall = 65538, duration, duration
        rows.append(
            pack(
                "<6I",
                0x140003,
                flag,
                int(part * 4096),
                duration * 4096,
                int(wall * 4096),
                1,
            )
        )
    return block + bytes(synthetic(t, elapsed)) + b"".join(rows)


def sample(index, elapsed, delay=1.4375, reset=None):
    return vc.sample(make(index, elapsed, delay, reset), elapsed + delay)


def waves(tr, schedule, manual=False):
    return {
        e["base"]: e
        for e in tr.align(tr.branch, schedule, manual)["events"]
        if e["wave"]
    }


def test_late():
    data = engine.Tables()
    for i, name in enumerate(vc.BRANCHES):
        starts = vc.STARTS[name]
        seven, eight = starts[-2:]
        t = seven + 1.4375
        raw = make(i, seven)
        sig = vc.sample(raw, t)
        assert sig == vc.Sample(t, name, seven, t)
        assert vc.sample(raw, t, ai_clock.sample(raw, t)) == sig
        assert not vc.sample(raw, t, None)
        assert not vc.sample(raw, t, ai_clock.Sample(t, seven - 20.0625))
        assert not vc.sample(raw, t, ai_clock.Sample(t - 1, seven))
        assert not vc.sample(raw, t + 1)
        assert not vc.sample(raw[:-1], t)
        assert not vc.sample(raw + raw[-24:], t)
        assert not vc.sample(raw + raw[-192:], t)
        assert not vc.sample(raw[:-192] + raw[-24:], t)
        assert not vc.sample(
            raw.replace(pack("<9I", *range(10, 19)), pack("<9I", *range(10, 18), 27)), t
        )
        for k in range(8):
            for j in range(6):
                bad = bytearray(raw)
                bad[-192 + k * 24 + 4 * j] ^= 1
                assert not vc.sample(bad, t)
        before = seven - 1 / 16
        assert sample(i, before)
        assert not vc.sample(
            make(i, before),
            before + 1.4375,
            ai_clock.Sample(before + 1.4375, before - 20.0625),
        )
        assert sample(i, eight - 1 / 16)
        assert not sample(i, eight)

        tr = vc.Tracker()
        tr.observe(sig)
        schedule = data.schedules[name]
        assert tr.pending(eight) and not tr.pending(seven)
        w = waves(tr, schedule)
        assert list(w) == list(starts)
        assert w[eight]["t"] == eight + 2
        assert all(
            e.get("estimate_only") and e.get("estimated") and e.get("ping_slack")
            for e in w.values()
        )
        tr.observe(sample(i, seven, 11.5))
        assert tr.offset == 12
        tr.observe(sample(i, seven + 40, 21.5))
        tr.observe(sig)
        assert tr.offset == 22 and waves(tr, schedule)[eight]["t"] == eight + 22
        assert waves(tr, schedule)[seven]["t"] == w[seven]["t"]
        assert waves(tr, schedule, True)[eight]["t"] == eight
        shifted = dict(
            schedule, events=[dict(e, t=e["t"] + 5) for e in schedule["events"]]
        )
        assert waves(tr, shifted)[eight]["t"] == eight + 27
        assert waves(tr, shifted, True)[eight]["t"] == eight + 5


def test_repeats():
    data = engine.Tables()
    for i, name in enumerate(vc.BRANCHES):
        schedule = data.schedules[name]
        end = vc.STARTS[name][-1]
        key = end + 180
        # 模拟第八波集结耗时 4.75 秒，两路实测的下一轮都在 180 AI 秒后。
        restart = end + 4.75
        t = end + 30 + 1.4375
        raw = make(i, end + 30, reset=restart)
        sig = vc.sample(raw, t)
        assert sig and sig.repeat == restart + 180
        assert not vc.sample(raw + raw[-24:], t)
        assert not vc.sample(raw[:-24], t)
        assert not vc.sample(raw, t, None)
        assert not sample(i, end + 30, reset=end - 1)
        assert not sample(i, end + 30, reset=end + 30 - 1 / 4096)
        for offset in (-48, -24):
            bad = bytearray(raw)
            pack_into("<I", bad, offset + 8, 4 * 4096)
            assert not vc.sample(bad, t)
        tr = vc.Tracker()
        tr.observe(sig)
        w = waves(tr, schedule)
        assert max(w) == key and w[key]["t"] == key + 7
        assert waveclock.lane(w[key]) == "左＋右" and tr.pending(key)
        assert max(waves(tr, schedule, manual=True)) == end
        tr.observe(sample(i, end + 60, reset=restart + 1))
        assert tr.last == sig
        tr.observe(sample(i, end + 60, 21.5, restart))
        assert waves(tr, schedule)[key]["t"] == key + 27
        tr.observe(sample(i, end + 210, 21.5, restart + 184))
        w = waves(tr, schedule)
        assert max(w) == key + 180 and w[key + 180]["t"] == key + 211
        assert not tr.pending(key) and tr.pending(key + 180)
        # 同一局冲突需复核。重建跟踪器时，旧局的延长波不参与本局。
        alt_end = vc.STARTS[vc.BRANCHES[1 - i]][-1]
        since = max(end, alt_end) + 240
        tr.observe(sample(1 - i, since, 21.5, since - 15))
        assert tr.checking
        tr.observe(sample(1 - i, since + 30, 21.5, since - 15))
        assert not tr.checking and tr.branch != name
        assert len(tr.repeats) == 1 and sig.repeat not in tr.repeats.values()
        clean = vc.Tracker()
        clean.observe(sample(i, 28.5625))
        assert not clean.repeats and not clean.fixed and clean.offset == 2


if __name__ == "__main__":
    test_late()
    test_repeats()
    print("Void Thrashing late joins, paired timers, pauses and resets OK")
