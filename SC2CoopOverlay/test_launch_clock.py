"""虚空降临调度、奖励降级和原有波次功能的离线回归。"""

from copy import deepcopy

import clearance
import engine
import launch_clock as lc
import waveclock
from ai_clock import Sample


def times(tracker, schedule):
    return {e["base"]: e["t"] for e in tracker.align(schedule, 0)["events"]}


def test_schedule():
    original = engine.Tables().schedules[lc.MAP]
    snapshot = deepcopy(original)
    clock = lc.Tracker()
    aligned = clock.align(original, 980)
    waves = [e for e in aligned["events"] if e["wave"]]
    assert [e["t"] for e in waves] == [
        180,
        300,
        450,
        600,
        660,
        840,
        1005,
        1155,
        1305,
        1455,
    ]
    assert all(e["estimate_only"] and e["ping_slack"] for e in waves)
    assert all(waveclock.lane(waves[i]) == "左或右" for i in (2, 5))
    assert [e["base"] for e in waves[-4:]] == [1008, 1158, 1308, 1458]
    assert "研究船" in waves[3]["estimate_hint"]
    assert "右" in aligned["advisory"][1]
    assert "左" in clock.align(original, 1300)["advisory"][1]
    for base in (980, 1300):
        bonus = next(e for e in aligned["events"] if e["base"] == base)
        assert not bonus["wave"] and not bonus["meta"] and bonus["kind"] == "event"
    assert original == snapshot


def test_pause_and_shift():
    original = engine.Tables().schedules[lc.MAP]
    clock = lc.Tracker()
    for t, elapsed in ((120, 118.5625), (480, 478.5625), (600, 578.5), (960, 938.5)):
        clock.observe(Sample(t, elapsed))
    first = times(clock, original)
    assert [first[b] for b in (180, 300, 450, 600, 660, 840, 1008)] == [
        182,
        302,
        452,
        622,
        682,
        862,
        1027,
    ]
    clock.observe(Sample(1020, 988.6875))
    assert clock.pending(1008) and not clock.pending(980)
    assert times(clock, original)[1008] == 1037
    clock.observe(Sample(1021, 988.6875))
    assert times(clock, original)[1008] == 1038
    clock.observe(Sample(1050, 1008.4375))
    assert not clock.pending(1008)
    fixed = times(clock, original)
    assert [fixed[b] for b in (840, 980, 1008, 1158, 1308, 1458)] == [
        862,
        1012,
        1047,
        1197,
        1347,
        1497,
    ]
    for bad in (
        None,
        1,
        Sample(1049, 1008),
        Sample(1050, 1009),
        Sample(1051, 1011),
        Sample(1052, 1003),
        Sample(1070, float("nan")),
        Sample(1060, 1010.02),
    ):
        clock.observe(bad)
        assert clock.last == Sample(1050, 1008.4375)
    for t, elapsed in ((1500, 1458.4375), (1530, 1472.8125), (1620, 1515.0625)):
        clock.observe(Sample(t, elapsed))
        assert times(clock, original) == fixed
    shifted = dict(original, events=[dict(e, t=e["t"] - 5) for e in original["events"]])
    assert times(clock, shifted) == {k: v - 5 for k, v in fixed.items()}
    assert times(lc.Tracker(), original)[1008] == 1005


def test_focus():
    schedule = engine.Tables().schedules[lc.MAP]
    clock = lc.Tracker()
    tracker = clearance.Tracker()

    def view(now):
        return waveclock.select(
            clock.align(schedule, now)["events"], now, 15, tracker, lc.MAP
        )

    clock.observe(Sample(960, 938.5))
    assert view(1002).upcoming["base"] == 1008 and not view(1002).urgent
    assert view(1012).urgent and view(1012).seconds == 15
    clock.observe(Sample(1020, 988.6875))
    assert view(1020).seconds == 17 and not view(1020).urgent
    clock.observe(Sample(1030, 988.6875))
    assert view(1032).seconds == 15 and view(1032).urgent
    clock.observe(Sample(1050, 1008.4375))
    current = view(1050)
    assert current.active and current.gathering and "已出" not in current.header
    tracker.dismiss((lc.MAP, current.wave["t"]), clock.align(schedule, 1050)["events"])
    assert view(1050).wave["base"] == 1158
    clock.observe(Sample(1070, 1008.4375))
    assert view(1070).wave["base"] == 1158


if __name__ == "__main__":
    test_schedule()
    test_pause_and_shift()
    test_focus()
    print("Void Launch clock OK")
