"""德哈卡离线逻辑回归。无需窗口、玩家配置和录像文件。"""

import json
from itertools import product
from pathlib import Path

from dehaka import growth, prey

MAIN = "DehakaCoop"
CLONE = "DehakaCoopClone"


def sample(slot, main, clone):
    def cells(me, other):
        pair = (other, me) if slot else (me, other)
        return [(n, 0, 0.0) for n in (*pair, 0, 0)]

    data = {"unit": {}, "entry": {}}
    for hero, stage in ((MAIN, main), (CLONE, clone)):
        data["unit"][hero] = cells(1, 0)
        for n in (2, 3):
            data["entry"][hero + f"Stage{n}"] = cells(int(stage >= n), 1)
    return data


def test_growth():
    for slot, a, b in product((0, 1), (1, 2, 3), (1, 2, 3)):
        data = sample(slot, a, b)
        for p in (3, 2, 1, 0, 3):
            assert growth(data, slot, p) == (a, b if p == 3 else None)
        assert growth(data, 1 - slot, 3) == (None, None)
        for bad in (True, False, 0.0, -1, 4, None, "1"):
            assert growth(data, bad, 3) == (None, None)
            assert growth(data, slot, bad) == (None, None)
        data["unit"][MAIN][slot] = (0, 0, 0)
        assert growth(data, slot, 3) == (None, b)
        data["unit"][MAIN][slot] = (1, 0, 0)
        assert growth(data, slot, 3) == (a, b)


def test_partial():
    for a, b, expected in (
        (None, None, None),
        (0, None, None),
        (None, 0, None),
        (0, 1, None),
        (1, None, 2),
        (None, 1, 3),
    ):
        data = sample(1, 2, 3)
        for n, flag in ((2, a), (3, b)):
            key = CLONE + f"Stage{n}"
            if flag is None:
                del data["entry"][key]
            else:
                data["entry"][key][1] = (flag, 0, 0)
        assert growth(data, 1, 3) == (2, expected)

    for hero, expected in ((MAIN, (None, 3)), (CLONE, (2, None))):
        for table, key in (
            ("unit", hero),
            ("entry", hero + "Stage2"),
            ("entry", hero + "Stage3"),
        ):
            data = sample(1, 2, 3)
            assert growth(data, 1, 3, {(table, key)}) == expected
            for bad in (None, [], [None], [None, ()], [None, (2, 0, 0)]):
                data[table][key] = bad
                assert growth(data, 1, 3) == expected
            if table == "entry":
                for cell in ((1, 1, 0), (0, 1, 3), (1, 0, 1), (True, 0, 0), (1,)):
                    data[table][key] = [None, cell]
                    assert growth(data, 1, 3) == expected
    for data in (None, {}, {"unit": {}, "entry": None}):
        assert growth(data, 0, 3) == (None, None)


def test_prey():
    for tier in ("", None, "T0", "T8", "T10", "1", 1):
        assert prey(["HighTemplar"], tier, 1) is None
    for p in (None, -1, 4, False):
        assert prey(["Viper"], "T5", p) is None
    assert prey([], "T2", 1) is None
    assert prey(["Unknown", "Marine", "Disruptor"], "T2", 3) is None
    target = prey(["Scourge", "Viper", "Viper"], "T7", 1)
    assert target.uid == "Viper" and "冷却" in target.detail and "+2" in target.detail
    target = prey(["Archon", "HighTemplar"], "T6", 1)
    assert target.uid == "HighTemplar" and "仅共享" in target.detail
    assert "远程武器射程+2" in prey(["Mutalisk"], "T6", 1).detail
    assert "远程攻击" in prey(["Mutalisk"], "T6", 0).detail
    assert "冷却减半" in prey(["Raven"], "T6", 3).detail

    root = Path(__file__).with_name("data")
    units = json.loads((root / "field.json").read_text("utf8"))["units"]
    comps = json.loads((root / "enemy_comp_weights.json").read_text("utf8"))
    for comp in comps["compositions"].values():
        for tier, row in comp["tiers"].items():
            ids = row["possible_units"]
            for p in range(4):
                t = prey(ids, tier, p)
                assert prey(ids[::-1], tier, p) == t
                if t:
                    assert t.uid in ids and units[t.uid][0] == t.name
                    assert 0 < len(t.benefit) <= 4
                    assert 0 < len(t.detail) <= 15 and "\n" not in t.detail


if __name__ == "__main__":
    test_growth()
    test_partial()
    test_prey()
    print("Dehaka growth, independent clones and wave candidates OK")
