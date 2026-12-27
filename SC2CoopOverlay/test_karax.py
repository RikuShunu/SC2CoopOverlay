"""本机合成双槽关键帧、回能边界和真实 Tk 挂件。不访问游戏目录。"""

import ctypes
from math import isclose
from types import SimpleNamespace as Event

import engine
import karax
import live
import main
import petview
import solar_ui
from test_hierarch import labels, tick
from test_spear import cd, obj
from test_zhcn import choose
from tests071 import row


def snapshot(
    tables,
    slot=0,
    p=0,
    *,
    level=2,
    ally="Artanis",
    t=720,
    energy=270,
    mastery=30,
    chrono=0,
    damaged=False,
    progress=True,
    duplicate=False,
    skip=False,
    corrupt=False,
    rank=15,
    foreign=False,
):
    def own(n):
        return (n, 0, 0, 0) if slot == 0 else (0, n, 0, 0)

    def other(n):
        return (0, n, 0, 0) if slot == 0 else (n, 0, 0, 0)

    prefix = b"5-S2-1-1\0Karax\0" + bytes(22) + b"5-S2-1-2\0" + ally.encode() + b"\0"
    units = b"".join(
        row(k, own(1), unit=True)
        for k in (
            "SoACasterKarax",
            "Forge",
            "Nexus",
            "CyberneticsCore",
            "TwilightCouncil",
            "PhotonCannon",
            "ShieldBattery",
            "RoboticsBay",
            "DamagedSolarForge" if damaged else "SolarForge",
            "Probe",  # 紧邻升级表的双重间距项会被共用解析器保守忽略。
        )
    )
    records = {
        "KaraxCommander": own(1),
        ally + "Commander": other(1),
        "PlayerCommander": (1, 1, 0, 0),
        "MasteryKaraxStartingAndMaxSoAEnergy": own(mastery),
        "MasteryKaraxSoAChronoRegen": own(30),
        "CommanderLevel": own(rank),
        "KaraxTurretRange": own(1),
        "KaraxTurretAttackSpeed": other(1),
        "KaraxEnergyRegenUpgrade": own(1),
        "SOARepairBeamExtraTarget": own(1),
    }
    if p:
        records["CommanderPrestigeKarax" + live.PRESTIGE["Karax"][p - 1]] = own(1)
    for i in range(1, level + 1):
        if not skip or i != 1:
            records[f"SolarEfficiencyLevel{i}"] = own(1)
    b = prefix + units + b"".join(row(k, v) for k, v in records.items())
    if progress:
        b += row("ShieldBatteryStructureBarrier", other(1), own(1), own(17))
        if level < 3:
            b += row(f"SolarEfficiencyLevel{level + 1}", other(1), own(1), own(34))
    if corrupt:
        b += row("KaraxTurretRange", own(1))
    b += obj(1 - slot, 188, 110) + cd(1 - slot, 117, karax.CHRONO, 240, 240)
    b += obj(slot, energy, 10, slot == 1)
    if duplicate:
        b += obj(slot, 22, 60)
    if not foreign:
        b += cd(slot, 17, karax.CHRONO, chrono, 240)
    return live.read_frame(b, {"5-S2-1-1"}, tables, t)


def data_checks(tables):
    def sample(**kw):
        return snapshot(tables, **kw).forge

    for slot in (0, 1):
        for p in range(4):
            for ally in ("Vorazun", "Artanis"):
                f = snapshot(tables, slot, p, ally=ally)
                assert f.cid == "Karax" and f.ally == ally and f.prestige == p, f
                s = f.forge
                assert s and s.states == (2, 0, 1, 2, 1, 2, 0, 0) and s.level == 2, s
                assert s.power == karax.Power(270, 290, 3), s
                assert (1 in s.focus) == (p != 2)
                assert (6 in s.focus) == (p == 3)
                r = karax.read(p, s, 0, 45)
                assert (r.eta, r.rate, r.hot, r.waste) == (
                    "25–29s",
                    "+0.76/s",
                    True,
                    "下波前预计溢出13–17点",
                ), r
                assert not karax.read(p, s, 0, 18).hot
                assert karax.read(p, s, 10, 35).waste == r.waste
                assert karax.read(p, s, 45).age == 45
                for age in (-0.01, 45.01, float("nan"), float("inf")):
                    assert karax.read(p, s, age).energy is None
                assert karax.read((p + 1) % 4, s, 0).age is None
    s = sample(progress=False)
    assert s.states[2] == 0 and s.states[4] == 2
    assert sample(corrupt=True).states[0] == karax.UNKNOWN
    assert sample(duplicate=True).power is None
    # 同一槽一个有名、一个无名时也属多解；队友的无名结构不影响本人。
    for slot in (0, 1):
        data = {
            "entry": {"CommanderLevel": [(15, 0, 0)] * 4},
            "unit": {"SoACasterKarax": [(int(i == slot), 0, 0) for i in range(4)]},
        }
        for other in (0, 1):
            hidden = bytearray(obj(other, 10, 70))
            hidden[223:235] = bytes(12)
            del hidden[206:226]
            raw = obj(slot, 150, 10) + hidden + cd(other, 76, karax.CHRONO, 30, 240)
            power = karax.measure(raw, data, slot, 0, 550).power
            if slot == other:
                assert power is None
            else:
                assert power.energy == 150
    assert sample(skip=True).level is None and sample(skip=True).power is None
    assert sample(mastery=31).power is None
    assert sample(mastery=0, energy=200).power.maximum == 200
    assert sample(mastery=0, energy=201).power is None
    assert sample(t=70, chrono=230).power.remaining == 0
    assert sample(p=3, chrono=239).power.remaining == 0
    assert sample(foreign=True).power.uncertain
    assert karax.read(0, sample(foreign=True), 0, 70).hot is False
    assert not sample(p=3, foreign=True).power.uncertain
    assert sample(p=3, progress=False, rank=3).focus == (1,)
    assert 6 in sample(p=3, progress=False, rank=3).blocked
    assert sample(damaged=True).power.pulse == 0
    # 神庙 840 秒，真实能量 208.845703125。以前表芯四舍五入、完整页向上取整。
    reading = karax.read(3, sample(p=3, energy=208.845703125), 0)
    assert reading.eta == reading.interval == "≈1:48", reading
    assert karax.read(0, sample(energy=290), 0).eta == "已满"
    assert karax.read(0, sample(energy=290), 5).eta == "约满"
    for level, rate in enumerate(("+0.28/s", "+0.44/s", "+0.76/s", "+1.23/s")):
        s = sample(level=level)
        assert karax.read(0, s, 0).rate == rate
        boost = sample(level=level, chrono=227, energy=100)
        assert karax.read(0, boost, 7).rate == rate
        assert karax.read(0, boost, 6).rate == f"+{float(rate[1:-2]) + 4.5:.2f}/s"
        assert isclose(boost.power.gain(40, False) - s.power.gain(40, False), 7 * 4.5)
        for e in (0, 120, 270, 283, 289.99, 290):
            power = karax.Power(e, 290, karax.PULSES[level], 4.5, 7)
            assert power.full(True) <= power.full(False)
            for early in (True, False):
                deadline = power.full(early)
                assert e + power.gain(deadline, early) >= 290 - 1e-6
                if deadline > 0.001:
                    assert e + power.gain(deadline - 0.001, early) < 290
    print("Karax: owner, prestige, level, cancellation, damage, energy and chrono OK")


def check(a):
    for p in range(4):
        choose(a, "Karax", p)
        a.enter_demo()
        try:
            for sizes in [
                (100,) * 4,
                (145,) * 4,
                (50,) * 4,
                (200,) * 4,
                (125, 170, 60, 150),
                (150, 50, 175, 125),
            ]:
                for k, n in zip(petview.SIZES, sizes):
                    a.zoom_vars[k].set(n)
                a.resize_pet()
                for t, face in [
                    (1378, "normal"),
                    (1386, "regroup"),
                    (1390.3, "idle"),
                    (1397, "wave"),
                    (1412, "wave"),
                ]:
                    speech = tick(a, t)
                    assert a._face == face, (p, t, a._face)
                    if face == "idle":
                        assert speech[2] == "我没睡。你看我眼睛。", speech
                    if face == "regroup":
                        assert "战损" in speech[1] and "坐起来" in speech[2], speech
                    if t == 1397:
                        assert "反隐" in speech[2], speech
                    l = a.pet_layout()
                    tiny = solar_ui.origin(l)[2] < 0.5
                    for tag in (
                        "avatar",
                        "dial",
                        "forge",
                        "speech",
                        "time",
                        "rate",
                        "full",
                        *(("cap_note",) if not tiny else ()),
                    ):
                        x, y, w, h = a.pet.bbox(tag)
                        assert x >= -1 and y >= -1 and w <= l.w + 1 and h <= l.h + 1, (
                            tag,
                            sizes,
                            a.pet.bbox(tag),
                            l,
                        )
                    assert labels(a, "rate") == (("0.76" if tiny else "+0.76/s"),), (
                        sizes,
                        t,
                        labels(a, "rate"),
                        l,
                    )
                    assert labels(a, "speech_text") == speech[1:], (
                        sizes,
                        speech,
                        labels(a, "speech_text"),
                    )
                tick(a, 1378)
                x, y, s = solar_ui.origin(l)
                assert labels(a, "full") == (("29" if tiny else "25–29s"),)
                for i, cx in solar_ui.slots(p):
                    a.on_pointer(Event(x=x + cx * s, y=y + 41.6 * s))
                    assert karax.TECH[i][1] in a._speech[1], (i, sizes, a._speech)
                a.on_pointer(Event(x=x + 157 * s, y=y + 41 * s))
                assert "270/290" in a._speech[1]
                assert "反隐" in tick(a, 1397)[2]
                a.hover_pet(False)
        finally:
            a.toggle_demo()
    choose(a, "Karax", 2)
    a._start_game(engine.GameSnapshot(720, "往日神庙-A"))
    a.apply_live(a._sync_token, snapshot(a.data, 1, 2))
    assert karax.visible(a).energy == 270
    detail = a.plan("Karax", 2, None, None, None)[1]
    assert "太阳能利用率" in detail and "射程" in detail and "修理" in detail
    assert "攻速" not in detail
    a.apply_live(a._sync_token + 1, snapshot(a.data, 1, 2, t=721, energy=44))
    assert karax.visible(a).energy == 270
    a.game_time = 721
    a.apply_live(a._sync_token, snapshot(a.data, 1, 2, t=721, energy=44))
    assert karax.visible(a).energy == 44
    a._end_game()
    assert a._forge is None and karax.visible(a) is None
    print(
        "Tk: 4 poses, 4 prestiges, 6 scales, hover, warning priority, consumption and reset OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    a = main.create(["--test"])
    a.root.withdraw()
    a.cfg.update(sound=False, voice=False)
    try:
        data_checks(a.data)
        check(a)
    finally:
        a.shutdown()
