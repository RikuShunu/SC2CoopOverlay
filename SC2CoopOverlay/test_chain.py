"""升格之链实测时间点与最小合成帧，无需录像。"""

import ctypes
from struct import pack, pack_into
from unittest.mock import patch

import ascension as ch
import engine
import live
import main
from test_hierarch import tick
from test_zhcn import choose


def blob(s, delay=120):
    b = bytearray(128)
    pack_into("<5I", b, 8, 112, 0, 113, 180 * 4096, 114)
    pack_into(
        "<4I", b, 48, *(x * 4096 for x in (delay, delay - 30, delay - 60, delay - 60))
    )
    pack_into("<I", b, 80, s.duration * 4096)
    out = pack("<I", len(b)) + bytes(b)
    for off, name in (
        (8, "gv_attackWaveTime"),
        (20, "gv_c_AttackWavePreTime"),
        (24, "gv_attackWavePlayers"),
        (48, "gv_hybridPush_DelayAttacks"),
        (80, "auto_gf_DelayAttackandEscortWaves_lp_delayTime"),
    ):
        out += pack("<BH", 1, len(name)) + name.encode() + pack("<II", off, 2)
    return out + pack(
        "<6I",
        0x140001,
        258 if s.paused else 2,
        int(s.elapsed * 4096),
        86400 * 4096,
        int(s.wall * 4096),
        1,
    )


def check(a):
    def running(t, drift=0):
        return ch.Sample(t, t - 1.4375 - drift, t - 1.4375, False, 120 if drift else 0)

    def paused(t, elapsed):
        return ch.Sample(t, elapsed, t - 1.4375, True, 120)

    b = blob(running(30))
    assert ch.sample(b, 30) == running(30)
    easy = ch.Sample(600, 540, 599, True, 180)
    assert ch.sample(blob(easy, 180), 600) == easy
    for x in (
        b"",
        b[:-1],
        b + b[-24:],
        b + b,
        b.replace(b"gv_attack", b"gg_attack"),
        blob(ch.Sample(30, 22, 23, True, 0)),
    ):
        assert ch.sample(x, 30) is None
    assert ch.sample(b, 40) is None and ch.sample(b, 10) is None
    # 连漏 1200、1230、1260 三帧时，上次暂停只走到了 224.75 秒，
    # 但第二次暂停的完整累计时长为 240 秒。第三次暂停不应少算 15 秒。
    for skipped in range(4):
        clock = ch.Tracker()
        clock.observe(paused(1170, 943.8125))
        for t in (1200, 1230, 1260)[skipped:]:
            clock.observe(running(t, 240))
        for t in (1290, 1320, 1350):
            s = paused(t, 1019.5625)
            clock.observe(s)
            clock.observe(s)
            clock.observe(running(1170, 240))
            assert clock.last == s and clock.offset == 362
        schedule = clock.align(a.data.schedules[ch.MAP])
        assert next(e["t"] for e in schedule["events"] if e["base"] == 1320) == 1442
    choose(a, "Zagara", 1)
    a._start_game(engine.GameSnapshot(0, ch.MAP))
    if not a.collapsed:
        a._toggle_collapsed()

    def feed(s):
        a.game_time = s.t
        f = live.read_frame(blob(s), set(), a.data, s.t)
        assert f.chain == s
        a.apply_live(a._sync_token, f)

    def waves():
        return [x["t"] for x in a.active_schedule()["events"] if x["wave"]]

    assert waves()[3:5] == [1080, 1320]
    for s in (
        running(30),
        running(540),
        paused(570, 540.0625),
        paused(660, 540.0625),
        running(690, 120),
        running(930, 120),
    ):
        feed(s)
    assert waves()[:4] == [212, 422, 782, 962]
    tick(a, 947)
    assert (
        a._dial_text == "00:15"
        and a.wave_view().urgent
        and a.wave_view().wave["base"] == 1080
    )
    a.adjust(5)
    assert a.wave_view().wave["t"] == 967
    a.adjust(0)
    feed(running(960, 120))
    tick(a, 962)
    assert a.wave_view().active and a._dial_text == "+00:00"
    feed(running(1050, 120))
    feed(paused(1080, 943.8125))
    assert waves()[:5] == [212, 422, 782, 962, 1322]
    tick(a, 1081)
    assert not a.wave_view().urgent
    for s in (running(1200, 240), paused(1290, 1019.5625), paused(1320, 1019.5625)):
        feed(s)
    assert waves()[:5] == [212, 422, 782, 962, 1442]
    tick(a, 1320)
    assert not a.wave_view().urgent
    a._chain.observe(running(960, 120))
    assert waves()[4] == 1442
    assert "暂停" in a._chain.status(1320)
    a._end_game()
    assert not a._chain.last and not a._chain.fixed

    # 647 秒已预警，下一帧才发现停表。校正后应在 767 秒再次预警一次。
    a._start_game(engine.GameSnapshot(630, ch.MAP))
    alerts = []

    def record(kind, event=None, remaining=0):
        if event:
            alerts.append((a.game_time, kind, event["base"], remaining))

    with patch.object(a, "_play_alert", record):
        feed(running(630))
        tick(a, 647)
        assert a._dial_text == "00:15" and a.wave_view().urgent
        for t in (660, 690, 720, 750):
            feed(paused(t, 630.0625))
            assert not a.wave_view().urgent
        tick(a, 767)
        assert a._dial_text == "00:15" and a.wave_view().urgent
        a.adjust(5)
        tick(a, 772)
        a.adjust(0)
        feed(running(780, 120))
        tick(a, 782)
        tick(a, 783)
    assert alerts == [
        (647, "red_soon", 780, 15),
        (767, "red_soon", 780, 15),
        (782, "red_spawn", 780, 0),
    ], alerts
    a._end_game()
    # 漏掉 660 秒的停表首帧，旧预计出兵已经播过。任务钟确认未到 660，
    # 恢复后仍应播出真正的预警和出兵，各一次。
    a._start_game(engine.GameSnapshot(630, ch.MAP))
    alerts.clear()
    with patch.object(a, "_play_alert", record):
        feed(running(630))
        tick(a, 647)
        tick(a, 662)
        tick(a, 666)
        a.dismiss_guidance()
        assert a.wave_view().upcoming["base"] == 1080
        for t in (690, 720, 750):
            feed(paused(t, 630.0625))
        tick(a, 767)
        feed(running(780, 120))
        tick(a, 782)
        feed(running(810, 120))
        assert 780 in a._chain.fixed
        assert (ch.MAP, 780, "active") in a.alerted
    assert alerts == [
        (647, "red_soon", 780, 15),
        (662, "red_spawn", 780, 0),
        (767, "red_soon", 780, 15),
        (782, "red_spawn", 780, 0),
    ], alerts
    a._end_game()
    # 旧预计时刻整段跳过，只见到能手动收起的战术卡。未播过语音也要恢复。
    a._start_game(engine.GameSnapshot(630, ch.MAP))
    feed(running(630))
    tick(a, 666)
    a.dismiss_guidance()
    assert not a.alerted and a.wave_view().upcoming["base"] == 1080
    feed(paused(690, 630.0625))
    tick(a, 767)
    assert a.wave_view().upcoming["t"] == 782 and a.wave_view().urgent
    a._end_game()
    print(
        "Chain: running, pause, variable delays, stale/duplicate rejection, 15s warning, rearm, offsets and reset OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        check(a)
    finally:
        a.shutdown()
