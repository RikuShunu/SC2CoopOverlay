"""用真实 WAV 与模拟播放设备验证两段式提醒。运行测试不会发声。"""

from pathlib import Path
from unittest.mock import patch
import wave

import danger
import engine
import main
from ui import risk
import voice


def assess(units=(), unseen=False, profile="通用混编", t=800):
    return danger.evaluate(
        {key: (key,) for key in units},
        "Raynor",
        (),
        profile,
        0,
        units,
        {"t": t},
        [u for u in units if risk(u, t)],
        unseen,
    )


def verify():
    folder = engine.DATA / "voice"
    names = (
        "red_soon",
        "red_near",
        "red_spawn",
        "kw_stealth",
        "kw_spread",
        "kw_both",
        "attack_due",
        "defense_due",
        "upgrade_any",
        "upgrade_both",
    )
    for n in names:
        path = folder / f"act_{n}.wav"
        assert 0.25 < voice.duration(path) < 4
        with wave.open(str(path)) as src:
            assert (src.getframerate(), src.getsampwidth(), src.getnchannels()) == (
                24000,
                2,
                1,
            )
            assert len(src.readframes(src.getnframes())) == src.getnframes() * 2

    for units, unseen, key in (
        ((), False, ""),
        ((), True, "kw_stealth"),
        (("LurkerMP",), False, "kw_stealth"),
        (("SwarmHostMP",), False, "kw_stealth"),
        (("Infestor",), False, "kw_spread"),
        (("WidowMine",), False, ""),
        (("DarkTemplar",), False, "kw_stealth"),
        (("Ghost", "SiegeTank"), False, "kw_both"),
        (("Baneling",), True, "kw_both"),
        (("Scourge",), False, "kw_spread"),
        (("Viper", "HighTemplar", "Reaver"), False, "kw_spread"),
        (("Zergling", "Mutalisk"), False, ""),
    ):
        report = assess(units, unseen)
        for k, sec, name in (
            ("red_soon", 15, "red_soon"),
            ("red_soon", 14.5, "red_soon"),
            ("red_soon", 7, "red_near"),
            ("red_soon", 30, "red_near"),
            ("red_spawn", 0, "red_spawn"),
        ):
            assert voice.wave_clips(k, sec, report) == (name, key), (units, name, key)
    assert not assess(("Banshee",), t=710).detection
    assert assess(("SiegeTank",), profile="重装地面").spread
    assert not assess(("SiegeTank",), profile="密集空军").spread
    print("10 PCM clips / red warnings / threat combinations OK")


def playback(a):
    a.root.withdraw()
    for job in a.root.tk.call("after", "info"):
        a.root.after_cancel(job)
    queue = {}
    played = []

    def later(ms, cb, arg):
        queue[ms] = (cb, arg)
        return ms

    def advance():
        _, (fn, keyword) = queue.popitem()
        fn(keyword)

    def emit(path, flags):
        assert flags & voice.winsound.SND_ASYNC and Path(path).is_file()
        played.append(Path(path).stem[4:])

    event = {"t": 120, "wave": True}
    a.cfg.update(voice=True, sound=True)
    a.in_game = True
    a.game_time = 105
    a.current_map = "往日神庙-A"
    with (
        patch.object(a.root, "after", later),
        patch.object(a.root, "after_cancel", queue.pop),
        patch.object(voice.winsound, "PlaySound", emit),
    ):
        a._play_alert("attack_due")
        assert not played
        a.args.test = False
        try:
            a.risk = lambda e, c: assess(("DarkTemplar", "HighTemplar"))
            a._consider_wave_alert("next", event, 15, 15)
            a._consider_wave_alert("next", event, 14, 15)
            a._play_alert("upgrade_any")
            assert played == ["red_soon"] and 1900 <= next(iter(queue)) <= 2200
            advance()
            a._play_alert("attack_due")
            assert played == ["red_soon", "kw_both"]
            a.game_time = 120
            a._consider_wave_alert("active", event, 0, 15)
            advance()
            assert played[2:] == ["red_spawn", "kw_both"]
            a._play_alert("red_soon", event, 6)
            a.risk = lambda e, c: assess((), True)
            a._play_alert("red_spawn", event)
            assert len(queue) == 1
            advance()
            assert played[-3:] == ["red_near", "red_spawn", "kw_stealth"]
            a._play_alert("red_spawn", event)
            a.cfg["voice"] = False
            advance()
            assert played[-1] == "red_spawn"
            a.cfg["voice"] = True
            a._play_alert("red_soon", event, 15)
            with patch.object(a, "changed"):
                a.preferences["sound"].set(False)
                a.apply_prefs()
                assert not queue and not a._voice_enabled()
                a.preferences["sound"].set(True)
                a.apply_prefs()
                assert a._voice_enabled()
            a._play_alert("red_soon", event, 15)
            a._speaker.reset()
            assert not queue
            a._play_alert("attack_due")
            assert played[-1] == "attack_due"
            a.demo = True
            a._play_alert("red_soon", event, 15)
            assert played[-1] == "attack_due"
        finally:
            a.args.test, a.demo = True, False
    print("duplicate, sequence, late join, pending cancellation, mute and demo OK")


def nearby_research():
    """沃拉尊三线相隔一至三秒，诺娃相隔四秒。按实际经过时间合并同一句。"""
    player = voice.Player(None, engine.DATA / "voice", lambda: True)
    played = []
    with (
        patch.object(voice.time, "monotonic") as clock,
        patch.object(voice.winsound, "PlaySound", lambda p, f: played.append(Path(p).stem[4:])),
    ):
        for times, name in (
            ([812, 813, 815], "upgrade_soon"),
            ([877, 878, 880], "upgrade_idle"),
            ([861, 865], "upgrade_soon"),
            ([926, 930], "upgrade_idle"),
            ([60, 63], "upgrade_any"),
        ):
            player.reset()
            played.clear()
            for sec in times:
                clock.return_value = sec
                player.play(name)
            assert played == [name], played
            clock.return_value = times[0] + 5
            player.play(name)
            assert played == [name, name]  # 被合并的语句不延长窗口
        player.reset()
        played.clear()
        for sec, name in (
            (0, "upgrade_soon"), (2, "red_spawn"), (4, "upgrade_soon"),
            (4, "air_both_done"), (7, "air_both_done"),
        ):
            clock.return_value = sec
            player.play(name)
        assert played == ["upgrade_soon", "red_spawn", "air_both_done", "air_both_done"]
        player.reset()
        played.clear()
        with patch.object(player, "_start", return_value=0):
            player.play("upgrade_idle")
        player.play("upgrade_idle")
        player.reset()
        player.play("upgrade_idle")
        assert played == ["upgrade_idle", "upgrade_idle"]
    print("Nearby reminders merge, priority, missing files and reset OK")


if __name__ == "__main__":
    verify()
    nearby_research()
    instance = main.create(["--test"])
    try:
        playback(instance)
    finally:
        instance.shutdown()
