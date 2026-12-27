"""升级播报和气泡的离线验证。播放设备替换为记录器，不发声。"""

from itertools import combinations
from dataclasses import replace
from unittest.mock import patch
import ctypes
import wave
import engine
import live
import main
import upgrade_alerts as alerts
import voice
from test_hierarch import labels, tick
from test_switching import send
from test_tychus_ui import begin


def verify_clips(a):
    heard = set()
    batches = 0
    for cid, rule in a.data.upgrade_rules.items():
        tracks = rule["tracks"]
        names = [t["id"] for t in tracks]
        for n in range(1, len(names) + 1):
            for group in combinations(names, n):
                msg = alerts.complete(cid, group)
                assert msg.clip.endswith("_done") and len(msg.names) <= 17, (
                    cid,
                    group,
                    msg,
                )
                heard.add(msg.clip)
                for phase in ("soon", "first", "idle"):
                    clip = alerts.reminder_clip(tracks, [(phase, k) for k in group])
                    if phase == "soon":
                        assert clip.endswith("_soon")
                    if phase == "idle":
                        assert clip == "upgrade_idle"
                    heard.add(clip)
                batches += 1
    folder = engine.DATA / "voice"
    present = {p.stem[4:] for p in folder.glob("act_*.wav")}
    # 红点的方向、关键词与列车在各自的测试中穷举。升级集合依旧严格相等。
    upgrades = {s for s in present if not s.startswith(("kw_", "red_", "dir_", "train_", "mut_"))}
    assert heard == upgrades, (heard - upgrades, upgrades - heard)
    for k in present:
        with wave.open(str(folder / f"act_{k}.wav")) as wav:
            assert wav.getparams()[0:3] == (1, 2, 24000)
            assert 0.25 < wav.getnframes() / 24000 < 4
            assert len(wav.readframes(wav.getnframes())) == 2 * wav.getnframes()
    print("All completion batches", batches, "all checked clips", len(present))


def packet(t, ids=("air_attack",), cid="Vorazun", slot=0, stage="work", cap=3):
    flags = frozenset(range(1, cap + 1))
    line = {
        "work": live.Line(cap - 1, cap, 10, flags),
        "full": live.Line(cap, seen=flags),
        "cancel": live.Line(cap - 1, seen=flags),
        "gap": live.Line(cap - 1, seen=flags - {cap}),
        "bad": live.Line(cap, seen=flags, bad=True),
        "fallback": live.Line(1, cap, 4, flags),
    }[stage]
    return live.Frame(
        t,
        None,
        cid=cid,
        slot=slot,
        prestige=0,
        lines={k: line for k in ids},
        ally="Raynor",
        ally_p=0,
    )


def check(a):
    calls = []
    a._play_alert = lambda name, *args: calls.append(name)
    for cid, ids, phrase, clip in (
        ("Artanis", ("ground_attack",), "地面攻击", "ground_attack_done"),
        ("Karax", ("ground_armor",), "地面防御", "ground_armor_done"),
        ("Vorazun", ("air_attack",), "空中攻击", "air_attack_done"),
        ("Fenix", ("air_armor",), "空中防御", "air_armor_done"),
        ("Alarak", ("shield",), "等离子护盾", "shield_done"),
        ("Vorazun", ("air_attack", "air_armor"), "空中攻防", "air_both_done"),
        ("Nova", ("vehicle_attack",), "车船武器", "vehicle_attack_done"),
        ("Mengsk", ("defense",), "帝国护甲", "imperial_armor_done"),
        ("Tychus", ("defense",), "生命护甲", "life_armor_done"),
        (
            "Stetmann",
            ("melee_attack", "missile_attack"),
            "近战攻击、远程攻击",
            "multiple_done",
        ),
    ):
        for slot in (0, 1):
            cap = 5 if cid == "Tychus" else 3
            begin(a, 30, "湮灭快车")
            calls.clear()
            send(a, packet(30, ids, cid, slot, cap=cap))
            tick(a, 35)
            assert "快升好了" in a._speech[1], (cid, a._speech)
            assert not calls, (cid, calls)
            tick(a, 40)
            assert not calls and not a._finish.message
            send(a, packet(60, ids, cid, slot, "full", cap))
            assert calls == [clip], (cid, slot, calls)
            assert a._speech == ("cyan", phrase, "升级完成 · 已满级"), (cid, a._speech)
            assert labels(a, "speech_text") == a._speech[1:], (
                cid,
                labels(a, "speech_text"),
            )
            assert phrase + "升级完成" in a.tip.cget("text")
            send(a, packet(60, ids, cid, slot, "full", cap))
            send(a, packet(61, ids, cid, slot, "full", cap))
            tick(a, 68)
            assert not a._finish.message
            tick(a, 140)
            assert calls == [clip] and not a._idle and not a._reminders
            a._end_game()
            assert not a._finish.active and a._finish.message is None
    print(
        "Both slots, all five named completions, UI, actual caps, grouping, duplicate and reset OK"
    )
    for case in (
        "join",
        "cancel",
        "bad",
        "gap",
        "no_owner",
        "partial",
        "wrong_slot",
        "mute",
        "disconnect",
        "manual",
        "long",
        "late",
        "switch",
        "missing",
    ):
        begin(a, 30, "湮灭快车")
        calls.clear()
        first = packet(30)
        end = packet(60, stage="full")
        if case != "join":
            send(a, packet(30, stage="fallback") if case == "partial" else first)
        if case in ("cancel", "gap", "bad"):
            send(a, packet(50, stage=case))
        if case == "no_owner":
            send(a, live.Frame(50, None))
        if case == "missing":
            send(a, replace(first, t=50, lines={}))
        if case == "wrong_slot":
            end = replace(end, slot=1)
        if case == "long":
            end = replace(end, t=90)
        if case == "mute":
            a._muted.add("Vorazun:air_attack")
        if case == "manual":
            a._undo["Vorazun:air_attack"] = (2, 30, False, None, None)
            a.track_levels["Vorazun:air_attack"] = 3
        if case == "disconnect":
            a._handle_snapshot(None, "未连接")
        if case == "switch":
            a.commander_var.set(a.data.commander_by_id["Swann"]["zh"])
            a._on_combo_changed()
        if case == "late":
            a.game_time = 78
            a.apply_live(a._sync_token, end)
        else:
            send(a, end)
        assert not any(x.endswith("_done") for x in calls) and not a._finish.message, (
            case,
            calls,
            a._finish.message,
        )
        a._muted.clear()
        a._end_game()
    print(
        "Late, disconnect, invalid, cancellation, silence, manual and ownership cases OK"
    )
    del a._play_alert


def priority(a):
    played = []

    def record(path, flags):
        played.append(engine.Path(path).stem[4:])

    a.cfg.update(
        sound=True, voice=True, lead_seconds=15, auto_upgrades=True, suggest_first=False
    )
    with (
        patch.object(voice.winsound, "PlaySound", record),
        patch.object(a, "_voice_enabled", return_value=True),
        patch.object(a._speaker, "enabled", return_value=True),
        patch.object(voice.time, "monotonic", return_value=123.0),
    ):
        for muted in (False, True):
            begin(a, 210, "湮灭快车")
            played.clear()
            send(a, packet(210))
            send(a, packet(240, stage="full"))
            assert played == ["red_spawn"] and a._speech[0] == "red", (
                played,
                a._speech,
            )
            assert a._finish.voice == "air_attack_done"
            if muted:
                a.preferences["sound"].set(False)
                a.apply_prefs()
                a.preferences["sound"].set(True)
                a.apply_prefs()
            a._speaker.reset()
            tick(a, 243)
            tick(a, 244)
            assert played == (
                ["red_spawn"] if muted else ["red_spawn", "air_attack_done"]
            ), played
            a._end_game()
    print(
        "Red clip first, merged completion retries only while fresh, disabling cancels it OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(auto_upgrades=True, auto_commander=True, suggest_first=False)
    try:
        verify_clips(app)
        check(app)
        priority(app)
    finally:
        app.shutdown()
