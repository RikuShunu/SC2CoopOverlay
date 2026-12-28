"""纯合成脚本字段 + 真实面板链路。样例不含玩家数据和游戏存档。"""

import ctypes
from struct import pack, pack_into
from unittest.mock import patch

import engine
import live
import main
import temple_clock
import void_clock as vc
import wave_radar
import waveclock
from test_hierarch import tick


def snapshot(branch=0, t=30, pause=0, selector=None, stop=False):
    block = bytearray(512)
    offset = 96
    pack_into("<10I", block, offset, branch if selector is None else selector, *range(10, 19))
    head = 360
    for key in (b"VoidThrasherAIThink\0", b"gt_StartAI_Func\0", b"gt_AIGiveResources_Func\0"):
        block[head:head + len(key)] = key
        pack_into("<II", block, head + len(key), head, 17)
        head += len(key) + 8
    fields = b"".join(
        pack("<BH", 1, len(name)) + name + pack("<II", offset + delta, 2)
        for name, delta in (
            (b"gv_attackWavePattern", 0), (b"gv_thrasherEarlySpawn", -44),
            (b"gv_attackWaveTimers", 4), (b"gv_thrasherUnit", 40),
            (b"gv_objectiveHammersFortressMustSurvive", 216),
        )
    )
    walls = int((t - 1.4375) * 4096)
    elapsed = walls - int(pause * 4096)
    times = ((180,360,540,720,900,1080,1260,1440), (240,480,600,840,960,1200,1320,1560))
    timers = b"".join(
        pack("<6I", 0x140003, 258 if stop else 2, elapsed, s * 4096, walls, 1)
        for s in times[branch] if s * 4096 > elapsed
    )
    tick = int(t * 4096)
    game_timer = pack("<6I", 0x140001, 0, tick, 86400 * 4096, tick, 1)
    return fields + pack("<I", len(block)) + bytes(block) + game_timer + timers


def verify(tables):
    assert tables.resolve_map(vc.MAP) == vc.MAP
    rule = tables.rules[vc.MAP]
    players = [""] * rule["total"]
    for slot, opts in rule["checks"]:
        players[slot] = next(iter(opts))
    assert tables.detect(players) == vc.MAP
    for index, name in enumerate(vc.BRANCHES):
        raw = snapshot(index)
        hit = vc.sample(raw, 30)
        assert hit == vc.Sample(30, name, 28.5625, 30)
        stopped = snapshot(index, 210, 20.0625)
        # AI 计时字段可能两列同时停下。独立游戏钟仍须与传入时刻相符。
        stopped = stopped.replace(pack("<II", int(208.5625*4096),1), pack("<II",int(188.5*4096),1))
        assert vc.sample(stopped, 210).elapsed == 188.5
        assert live.read_frame(raw, set(), tables, 30).thrash == hit
        assert vc.sample(snapshot(index, 1080), 1080).branch == name
        assert not vc.sample(snapshot(index, selector=1-index), 30)
        assert not vc.sample(snapshot(index, selector=2), 30)
        assert not vc.sample(snapshot(index, stop=True), 30)
        assert not vc.sample(raw, 60)
        assert not vc.sample(raw, 0.0625)
        assert not vc.sample(raw[:-192], 30)
        assert not vc.sample(raw + raw[-192:], 30)
        assert not vc.sample(raw.replace(b"gv_thrasherUnit", b"gv_thrasherFake"), 30)
        for end in range(0, len(raw), 5):
            assert not vc.sample(raw[:end], 30)
        torn = bytearray(raw)
        torn[-100] ^= 1
        assert not vc.sample(torn, 30)
        tr = vc.Tracker()
        tr.observe(hit)
        tr.observe(vc.sample(snapshot(1-index,60),60))
        tr.observe(vc.sample(snapshot(index,15),15))
        tr.observe(vc.sample(snapshot(index,60,45),60))
        assert tr.last == hit
        tr.observe(vc.sample(snapshot(index,270),270))
        tr.observe(vc.sample(snapshot(index,330,20.0625),330))
        assert tr.offset == 22
        original = tables.schedules[name]
        shifted = tr.align(name, original)["events"]
        assert all(e["base"] == e["t"] for e in original["events"])
        assert all(e["t"] == e["base"] for e in shifted if not e["wave"])
        waves = [e for e in shifted if e["wave"]]
        assert len(waves) == 8 and all(e["estimate_only"] for e in waves)
        assert waves[0]["t"] == waves[0]["base"] + 2
        assert waves[1]["t"] == waves[1]["base"] + 22
        assert not tr.pending(waves[0]["base"]) and tr.pending(waves[1]["base"])
        assert all(waveclock.lane(e) in ("左", "右", "左＋右") for e in waves)
    print("Clock layout, two choices, stale/duplicate/partial frames, midgame and pause OK")


def run(app):
    def feed(i, t, delay=0):
        app.game_time = t
        f = live.read_frame(snapshot(i,t,delay), set(), app.data, t)
        app.apply_live(app._sync_token, f)
        return f

    def radar():
        return wave_radar.forecast(app.active_schedule()["events"], app.game_time, 15,
                                   app.current_map, app._clearance)

    app._start_game(engine.GameSnapshot(1, vc.MAP))
    assert not app.wave_view().wave and app.map_note.cget("text") == "待分支"
    assert len(app.active_schedule()["events"]) == 4
    if not app.collapsed:
        app._toggle_collapsed()
    tick(app, 20)
    assert not radar() and "待定" in str(app._speech), app._speech
    old = app._sync_token
    stale = feed(0, 30)
    app._apply_snapshot(engine.GameSnapshot(60, vc.MAP))
    assert app.current_map == vc.RIGHT and app.wave_view().wave["t"] == 182
    with patch.object(app, "_voice_enabled", return_value=True), patch.object(app._speaker, "play") as play:
        tick(app, 167)
        assert app.wave_view().lanes == "右" and app._dial_text == "00:15"
        assert radar() == (wave_radar.Signal("右", 15),)
        tick(app, 182)
        assert not radar() and app.wave_view().active
        feed(0, 190, 20.0625)
        assert app.wave_view().wave["t"] == 202 and not app.wave_view().active
        tick(app, 202)
        assert [c.args[0] for c in play.call_args_list] == ["red_near"]
    app._toggle_branch()
    feed(0, 210, 20.0625)
    assert app.manual_map and app.current_map == vc.LEFT
    app.map_var.set("自动识别")
    app._on_map_selected()
    assert app.current_map == vc.RIGHT and not app.manual_map
    app.adjust(5)
    assert app.active_schedule()["events"][0]["t"] == 207
    app._handle_snapshot(engine.GameSnapshot(1, vc.MAP), "已连接")
    assert not app._thrash.branch and app.current_map == vc.MAP
    app.apply_live(old, stale)
    assert not app.wave_view().wave
    feed(1, 30)
    app._apply_snapshot(engine.GameSnapshot(60, vc.MAP))
    assert app.current_map == vc.LEFT and app.wave_view().wave["t"] == 242
    tick(app, 227)
    assert radar() == (wave_radar.Signal("左", 15),)
    app._end_game()
    app._start_game(engine.GameSnapshot(1, vc.MAP))
    app._toggle_branch()
    feed(1, 30)
    assert app.current_map == vc.RIGHT and app.manual_map
    app.map_var.set("自动识别")
    app._on_map_selected()
    assert app.current_map == vc.LEFT
    app._end_game()
    app._start_game(engine.GameSnapshot(1))
    if app.collapsed:
        app._toggle_collapsed()
    feed(0, 30)
    assert app.current_map == vc.RIGHT
    assert app.status_label.cget("text").startswith(vc.RIGHT)
    # 同一秒先显示旧线，再收到冲突帧，顶部与下拉框都要即时撤下旧方向。
    app._apply_snapshot(engine.GameSnapshot(60, vc.MAP))
    feed(1, 60)
    assert app._thrash.checking and app.map_note.cget("text") == "复核中"
    assert app.map_var.get() == vc.MAP == app.status_label.cget("text").split()[0]
    assert not app.wave_view().wave
    feed(0, 90)
    assert not app._thrash.checking and app.wave_view().lanes == "右"
    assert app.map_var.get() == vc.RIGHT == app.status_label.cget("text").split()[0]
    feed(1, 120)
    feed(1, 150)
    assert app.current_map == vc.LEFT and app.wave_view().lanes == "左"
    app._apply_snapshot(engine.GameSnapshot(155, vc.MAP))
    assert app.current_map == vc.LEFT
    app._end_game()
    app._start_game(engine.GameSnapshot(1, "往日神庙"))
    assert app.map_var.get() == "往日神庙" == app.status_label.cget("text").split()[0]
    feed(0, 30)
    assert not app._thrash.branch
    pending = {e["base"]:e for e in app.active_schedule()["events"] if e["wave"]}
    assert 797 not in pending and 972 not in pending
    assert all(x[1] for x in wave_radar.bearings(waveclock.lane(pending[542])))
    assert waveclock.lane(pending[602]) == "左上＋右下"
    sig = temple_clock.Pattern("往日神庙-B", 1, 2, 0, 0)
    app.game_time = 60
    app.apply_live(app._sync_token, live.Frame(60,None,temple_signal=sig))
    events = {e["base"]:e for e in app.active_schedule()["events"] if e["wave"]}
    assert app.current_map == sig.branch and waveclock.lane(events[542]) == "左上"
    assert 817 in events and waveclock.lane(events[1202]) == "左下"
    for t, code, nine in ((90, "B", 2), (120, "B", 2), (150, "A", 1), (180, "A", 1)):
        app.game_time = t
        new = temple_clock.Pattern("往日神庙-"+code, nine, 1, 1, 15)
        app.apply_live(app._sync_token, live.Frame(t,None,temple_signal=new))
        events = {e["base"]:e for e in app.active_schedule()["events"] if e["wave"]}
        if t in (90,150):
            assert app._temple.checking and "或" in waveclock.lane(events[542])
            assert app.map_var.get() == "往日神庙" == app.status_label.cget("text").split()[0]
        else:
            assert not app._temple.checking and app.current_map == new.branch
            assert app.map_var.get() == new.branch == app.status_label.cget("text").split()[0]
            assert waveclock.lane(events[542]) == ("右下" if t == 120 else "左上＋右下")
    app._end_game()
    print("Tk voice, radar, game reset, manual selection, stale token and temple uncertainty OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test","--no-save","--no-hotkeys"])
    a.root.withdraw()
    a.cfg.update(sound=False,voice=False,persistent_bubble=True)
    try:
        verify(a.data)
        run(a)
    finally:
        a.shutdown()
