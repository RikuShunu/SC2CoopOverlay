"""多帧校时与路线回归。仅合成同步字节，不启动界面或读取玩家设置。"""
from dataclasses import replace
from struct import pack, pack_into
from types import SimpleNamespace as NS

import ascension as chain
import engine
import live
import lock_stop as lock
import train_clock as train
import wave_radar
import waveclock


def field(name, offset):
    return pack("<BH", 1, len(name)) + name + pack("<II", offset, 2)


def train_blob(t, elapsed, *, broken=False):
    section = bytearray(512)
    pack_into("<11I", section, 32, *range(100, 111))
    for i, tag in enumerate((b"gt_Init01LoadData_Func", b"gt_Init02Players_Func",
                             b"gt_Init03LoadingComplete_Func", b"gt_TrainEvent01TrainTopLane5min_Func",
                             b"gt_TrainEvent08TrainDoubleSingle25min_Func")):
        pos = 80 + i * 80
        section[pos:pos+len(tag)] = tag
        pack_into("<II", section, pos+len(tag)+1, pos, i+1)
    b = pack("<I", len(section)) + section + field(b"gv_launchTrainTimers", 32)
    b += pack("<6I", 0x140001, 0, t*4096, 86400*4096, t*4096, 1)
    for duration in (300, 480, 660, 840, 1020, 1200, 1380, 1500):
        done = elapsed >= duration
        v = int(min(duration, elapsed)*4096)
        b += pack("<6I", 0x140002, 65538 if done else 2, v, duration*4096,
                  v + int(broken and duration == 480), 1)
    return b


def test_train():
    tb = engine.Tables()
    b = train_blob(810, 798.625)
    signal = train.Sample(810, 798.625)
    assert train.sample(b, 810) == signal
    assert live.read_frame(b, set(), tb, 810).train_signal == signal
    assert train.sample(b, 840) is None
    for malformed in (b[:-1], b + b[-192:], b + b, b.replace(b"TopLane", b"BadLane"),
                      train_blob(810, 798.625, broken=True), train_blob(810, 811)):
        assert train.sample(malformed, 810) is None

    def f(t, elapsed, left=None):
        return live.Frame(t, None, train_signal=train.Sample(t, elapsed),
                          cid="Vorazun", slot=0, lines={}, prestige=1,
                          eclipse=NS(stop=left, stop_period=240, p=1))

    owner = ("Vorazun", 0)
    # 没有本人的时停读数，仍能从下一帧恢复完整偏移。
    tab = train.Timetable()
    for t, v in ((780, 778.5625), (810, 798.625), (840, 818.5)):
        tab.observe(f(t, v), owner, tb, t)
    assert tab.delays[840] == tab.delays[1260] == 22
    for invalid in (f(840, 817), f(810, 800), f(870, 815), f(float("nan"), 875)):
        tab.observe(invalid, owner, tb, 870)
    assert tab.last == train.Sample(840, 818.5)
    assert tab.delays[840] == 22
    raw = tb.schedules[train.MAP]
    assert [e for e in tab.align(raw)["events"] if e["wave"]] == [
        e for e in raw["events"] if e["wave"]]
    assert train.upcoming(tab.align(raw)["events"], 847).seconds == 15

    # 晚加入，旧表的双车已过，真实任务钟表明还没发车。只补一次预报。
    late_frame = live.read_frame(train_blob(840, 818.5), set(), tb, 840)
    for now in (847, 848, 854, 861.75, 862, 864):
        tab = train.Timetable()
        tab.observe(late_frame, None, tb, now)
        calls = []
        rows = tab.align(raw)["events"]
        for tick in (now, now, now + 1, 862):
            if tick >= now:
                tab.report(train.upcoming(rows, tick), calls.append)
        assert calls == (["train_pair"] if now < 862 else [])
    tab = train.Timetable()
    tab.reported.add(840)
    tab.observe(late_frame, None, tb, 847)
    assert 840 not in tab.delays

    # 同一时停与直接时钟不可累加，已报车次和手调冻结。
    tab = train.Timetable()
    tab.reported.add(840)
    for x in (f(780, 778.5625, 0), f(810, 798.625, 230.0625), f(840, 818.5, 200.0625)):
        tab.observe(x, owner, tb, x.t)
        assert tab.delays[1020] == (2 if x.t == 780 else 22)
    assert 840 not in tab.delays
    tb.shift(train.MAP, 7)
    tab.observe(f(900, 858.5), owner, tb, 900)
    assert tab.delays[1020] == 22
    assert not train.Timetable().delays


def test_lock():
    tb = engine.Tables()
    schedule = tb.schedules[lock.MAP]
    owner = ("Raynor", 0)
    gate = NS(is_closed=lambda *args: False)
    def add(tr, t, lead=15, alerts=(), **changes):
        f = live.Frame(t, "暗影袭扰", cid="Raynor", slot=0, lines={}, prestige=0)
        tr.observe(replace(f, **changes), owner, tb, t, lead, alerts, gate)

    tr = lock.Tracker()
    for t in (30, 60, 60, 30):
        add(tr, t)
    assert not tr.extra
    add(tr, 90)
    assert (tr.extra[240], tr.extra[480], tr.extra[660], tr.extra[1140]) == (3, 5, 9, 21)
    before = dict(tr.extra)
    for t in (120, 150, 180):
        add(tr, t, eclipse=NS(p=1, stop=240, stop_period=240), ally="Vorazun")
    assert before == tr.extra
    first = tr.align(schedule)["events"][:3]
    assert [waveclock.lane(e) for e in first] == ["左", "右", "左＋右"]
    assert schedule["events"][0]["t"] == 240
    for change in (dict(slot=1), dict(prestige=1), dict(lines=None), dict(comp=None),
                   dict(comp="爆炸威胁"), dict(cid="Vorazun")):
        tr = lock.Tracker()
        add(tr, 30)
        add(tr, 60, **change)
        add(tr, 90)
        assert not tr.extra
    tr = lock.Tracker()
    for t in (165, 195, 225):
        add(tr, t)
    assert 240 not in tr.extra and 480 in tr.extra
    tr = lock.Tracker()
    for t in (30, 60, 90):
        add(tr, t, alerts={(lock.MAP, 480, "next")})
    assert min(tr.extra) == 660
    tb.shift(lock.MAP, 5)
    tr = lock.Tracker()
    for t in (30, 60, 90):
        add(tr, t)
    assert tr.align(schedule) is schedule


def test_lock_clock():
    tb = engine.Tables()
    gate = NS(is_closed=lambda *args: False)

    def feed(tr, t, pause=None, *, title="暗影袭扰", left=None, slot=0,
             warn=(), closed=gate, stale=0):
        signal = None if pause is None else NS(t=t-stale, elapsed=t-1.4375-pause)
        f = NS(t=t, cid="Vorazun" if left is not None else "Raynor",
               prestige=1, slot=slot, lines={}, comp=title, ai_clock=signal,
               eclipse=NS(p=1, stop=left, stop_period=240) if left is not None else None)
        tr.observe(f, (f.cid, 0), tb, t, 15, warn, closed)

    # 无本人技能，队友施放时停。读到半程和终值都只按实测净停顿设偏移。
    tr = lock.Tracker()
    for t, pause in ((750, 0), (780, 0), (810, 9.9375)):
        feed(tr, t, pause)
    assert tr.extra[1140] == 31
    for t in (840, 870, 870, 900):
        feed(tr, t, 20.0625)
    assert tr.extra[1140] == 41
    old = dict(tr.extra)
    feed(tr, 930, 0)  # AI 钟推进快于游戏时间，拒绝。
    feed(tr, 960, 1000)
    feed(tr, 990, 40, stale=30)
    feed(tr, 1020, 40, slot=1)
    assert tr.extra == old
    # 本人读数与 AI 钟同时命中，或先用技能估算再恢复 AI 钟，均不重叠。
    for direct in (True, False):
        tr = lock.Tracker()
        feed(tr, 780, 0, left=0)
        feed(tr, 810, 9.9375 if direct else None, left=230.0625)
        feed(tr, 840, 20.0625, left=200.0625)
        assert tr.extra[1140] == 41
    # 未知或非白名单编队只补净停顿，不猜进场耗时。后续编队确认再补一遍进场项。
    for title in (None, "爆炸威胁", "未知"):
        tr = lock.Tracker()
        feed(tr, 900, 0, title=title)
        assert not tr.extra
        feed(tr, 930, 20.0625, title=title)
        assert tr.extra[1140] == 20
        for t in (960, 990, 1020):
            feed(tr, t, 20.0625)
        assert tr.extra[1140] == 41
    # 警戒窗口、已报、已收起的任一波都不能从历史中复活。
    for t, warn, closed in ((1125, (), gate), (1080, {(lock.MAP, 1140, "next")}, gate),
                           (1080, (), NS(is_closed=lambda name, e: e["base"] == 1140))):
        tr = lock.Tracker()
        feed(tr, t, 20.0625, warn=warn, closed=closed)
        assert 1140 not in tr.extra and tr.extra[1260] == 20
    tb.shift(lock.MAP, 5)
    tr = lock.Tracker()
    feed(tr, 930, 20.0625)
    assert not tr.extra and tr.ai is None


def chain_blob(t, left):
    block = bytearray(128)
    pack_into("<5I", block, 8, 112, 0, 113, 180 * 4096, 114)
    block[28] = left
    pack_into("<4I", block, 48, *(x*4096 for x in (120, 90, 60, 60)))
    b = pack("<I", len(block)) + block
    for offset, name in ((8, b"gv_attackWaveTime"), (20, b"gv_c_AttackWavePreTime"),
                         (24, b"gv_attackWavePlayers"), (28, b"gv_attackWave_Player01First"),
                         (48, b"gv_hybridPush_DelayAttacks"),
                         (80, b"auto_gf_DelayAttackandEscortWaves_lp_delayTime")):
        b += field(name, offset)
    elapsed = int((t - 1.4375) * 4096)
    return b + pack("<6I", 0x140001, 2, elapsed, 86400 * 4096, elapsed, 1)


def test_chain():
    schedule = engine.Tables().schedules[chain.MAP]
    for first in (0, 1):
        tr = chain.Tracker()
        for t in (30, 60):
            s = chain.sample(chain_blob(t, first), t)
            assert s.first_left == bool(first)
            tr.observe(s)
        rows = [e for e in tr.align(schedule)["events"] if e["wave"]]
        for i, row in enumerate(rows):
            marks = wave_radar.bearings(waveclock.lane(row))
            assert all(guess for _, guess, _ in marks)
            expected = {"左", "右"} if i >= 4 else {"左" if i % 2 != first else "右"}
            assert {p for p, _, _ in marks} == expected | {"右下"}
        for invalid in (None, replace(s, t=float("nan")), replace(s, t=None),
                        replace(s, t=90, elapsed=87, wall=89, paused=True, duration=0)):
            tr.observe(invalid)
            assert tr.last == s
        tr.observe(chain.sample(chain_blob(90, 1-first), 90))
        assert tr.first_left is None
        tr.observe(chain.sample(chain_blob(120, 3), 120))
        assert tr.first_left is None
    # 连漏恢复读数，重复的已暂停帧不能反复追加同一段等待。
    tr = chain.Tracker()
    for t, e in ((1170, 943.8125), (1290, 1019.5625), (1320, 1019.5625), (1350, 1019.5625)):
        tr.observe(chain.Sample(t, e, t-1.4375, True, 120))
    assert tr.offset == 362 and chain.Tracker().align(schedule) is schedule
    # AI 计时器不动，游戏钟继续走。累计停表直接按时差算，重复帧不能叠加。
    tr = chain.Tracker()
    b = chain_blob(30, 1)
    tr.observe(chain.sample(b, 30))
    for t in (60, 60, 90):
        real = pack("<6I", 0x140001, 0, t*4096, 86400*4096, t*4096, 1)
        assert chain.sample(b, t) is None
        assert chain.sample(b + real * 2, t) is None
        tr.observe(chain.sample(b + real, t))
        assert tr.offset == t - 28

    # 进攻钟只走过了半段时停。预警可保留，不能在 672 秒说已经出兵。
    tr = chain.Tracker()
    before = chain.Sample(630, 628.5625, 628.5625, False, 0)
    partial = chain.Sample(660, 648.625, 648.625, False, 0, clock_checked=True)
    tr.observe(before)
    tr.observe(partial)
    tr.observe(partial)
    tr.observe(before)
    waves = {e["base"]: e for e in tr.align(schedule)["events"] if e["wave"]}
    assert waves[780]["t"] == 672 and waves[780]["estimate_only"]
    assert "停顿" in waves[780]["estimate_hint"] and "估算" in tr.status(672)
    assert not any(e.get("estimate_only") for k, e in waves.items() if k != 780)
    tr.observe(chain.Sample(690, 668.5, 668.5, False, 0, clock_checked=True))
    assert tr.fixed[780] == 682 and tr.uncertain is None
    tr.observe(chain.Sample(720, 698.5, 698.5, False, 0, clock_checked=True))
    assert tr.fixed[780] == 682 and "同步" in tr.status(720)
    # 完整停表或混合体主动暂停不触发半程保护。
    for s in (chain.Sample(660, 638.5, 638.5, False, 0, clock_checked=True),
              chain.Sample(660, 630.0625, 658.5625, True, 120)):
        tr = chain.Tracker()
        tr.observe(before)
        tr.observe(s)
        assert tr.uncertain is None


if __name__ == "__main__":
    test_train()
    test_lock()
    test_lock_clock()
    test_chain()
    print("列车钟、时停去重、集结偏移、升格候选方向与异常帧保护通过")
