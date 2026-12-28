"""不同任务对同一组双人难度的用法不同。校验保留原始采样索引和手调量。"""

from copy import deepcopy
from itertools import product

import difficulty_routes as dr
import engine
import night_clock
import paired_routes
import temple_clock


def waves(schedule):
    return {row["base"]: row for row in schedule["events"] if row["wave"]}


def check():
    d = engine.Tables()
    d.schedules["亡者之夜"] = {"events": night_clock.night_events(0, 240)}
    n = 0
    for name, schedule in d.schedules.items():
        if name != "亡者之夜":
            d.shift(name, -7)
        saved = deepcopy(schedule)
        for pair in [None, *product((1, 2, 3, 4), repeat=2)]:
            n += 1
            result = dr.apply(name, schedule, pair)
            assert saved == schedule
            original, filtered = waves(schedule), waves(result)
            assert set(filtered) <= set(original)
            assert all(filtered[k]["t"] == original[k]["t"] for k in filtered)
            assert [e for e in schedule["events"] if not e["wave"]] == [
                e for e in result["events"] if not e["wave"]
            ]
            if not pair or min(pair) >= 3:
                assert result is schedule
            assert dr.apply(name, schedule, pair[::-1] if pair else None) == result
            if name in paired_routes.MAPS:
                low = dr.alternate(name, pair)
                out = paired_routes.Tracker().align(name, schedule, 0, low=low)
                if pair == (3, 2):
                    assert min(e["t"] for e in waves(out).values()) == (
                        482 if name == "黑暗杀星" else 227
                    ) - 7
                assert schedule == saved
    def ids(name, levels):
        return set(waves(dr.apply(name, d.schedules[name], levels)))

    for name, low, casual in (
        ("虚空撕裂-左", {240}, {600, 960}),
        ("虚空撕裂-右", {180}, {540, 900}),
        ("湮灭快车", {240}, {420, 780, 1140, 1440}),
        ("克哈裂痕", {120}, set()), ("虚空降临", {180}, set()),
        ("死亡摇篮", {240, 540, 900}, set()), ("亡者之夜", {840}, set()),
        ("营救矿工", {390}, set()), ("熔火危机", {210}, set()),
    ):
        all_ids = ids(name, None)
        assert all_ids - ids(name, (3, 2)) == low
        assert all_ids - ids(name, (1, 1)) == low | casual

    for name, removed in (("往日神庙-A", {1279}), ("往日神庙-B", set()),
                          ("净网行动", {228}), ("机会渺茫", {180}), ("天界封锁", set())):
        assert ids(name, (2, 3)) == ids(name, None)
        assert ids(name, None) - ids(name, (1, 3)) == removed
    a = "往日神庙-A"
    source = temple_clock.align(d.schedules[a], temple_clock.Pattern(a, 1, 2, 0, 0))
    changed = waves(dr.apply(a, source, (2, 2)))
    assert "T2" in changed[1217]["meta"] and 1279 not in changed
    assert 1295 in changed and 1325 in changed
    chain = "升格之链"
    switched = waves(dr.apply(chain, d.schedules[chain], (2, 3)))
    assert switched[210]["label"] == "红点" and "卫队" in switched[420]["label"]
    print(n, "schedule and difficulty combinations with manual shift OK")


if __name__ == "__main__":
    check()
