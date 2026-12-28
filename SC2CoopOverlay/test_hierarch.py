"""真实 Tk 挂件回归。合成关键帧，只测读数和显示，不访问游戏。"""

import ctypes
from types import SimpleNamespace as NS

import army
import engine
import hierarch
import live
import main
import petview
from test_zhcn import choose


def start_for_alert(a, t):
    """用固定的合成亮灯时刻测人物逻辑，不把神庙出兵时间当作亮灯。"""
    name = "指挥官演练"
    a.data.schedules[name] = dict(
        a.data.schedules["往日神庙-A"],
        events=[dict(e) for e in a.data.schedules["往日神庙-A"]["events"]],
    )
    a._start_game(engine.GameSnapshot(t, name))


def tick(a, t):
    a.game_time = t
    a.changed()
    return a._speech


def labels(a, tag="inscription"):
    return tuple(a.pet.itemcget(x, "text") for x in a.pet.find_withtag(tag))


def glowing(a):
    return tuple(
        a.pet.itemcget(item, "text")
        for item in a.pet.find_withtag("inscription")
        if a.pet.itemcget(item, "fill") == "#c6ffff"
    )


def frame(a, t, pop=100, created=1, ally="", p=3, unit="龙骑士", lines=None):
    a.game_time = t
    a.apply_live(
        a._sync_token,
        live.Frame(
            t,
            None,
            cid="Artanis",
            ally=ally,
            prestige=p,
            lines=lines if lines is not None else {},
            troops=army.Army((pop, 0), unit, "重装地面", 1),
            hostile={(2, "Zergling"): (1, created)},
        ),
    )


def check_demo(a):
    for p in range(4):
        choose(a, "Artanis", p)
        a.enter_demo()
        assert a.collapsed
        try:
            for idx, msg in enumerate(hierarch.BOAST):
                title = tick(a, 1378 + idx * 2)
                assert title[0] == "medal" and msg == title[-1], title
                assert labels(a) == hierarch.FRONT and "左上" in title[1]
                assert a._face == "normal"
                assert labels(a, "speech_text") == title[1:]
            assert "一票" in tick(a, 1386)[2] and a._face == "normal"
            assert tick(a, 1388)[1:] == ("战损 · 减员≥20人口", "我要为我的护盾提供战士")
            assert a._face == "scout"
            assert labels(a) == hierarch.BACK
            assert "空转" in tick(a, 1392)[1] and a._face == "idle"
            assert "快升好了" in tick(a, 1394)[1]
            assert "反隐" in tick(a, 1397)[2] and a._dial_text == "00:15"
            assert labels(a) == hierarch.FRONT and a._face == "wave"
            assert glowing(a) == ("手刃",)
            assert "右下" in tick(a, 1412)[1] and "左上" in a._speech[1]
            assert a._dial_text == "+00:00"
            if p == 3:
                for combo in [
                    (50, 50, 50, 50),
                    (200, 200, 200, 200),
                    (125, 170, 60, 150),
                    (150, 50, 175, 125),
                    (100, 100, 100, 100),
                ]:
                    for k, v in zip(petview.SIZES, combo):
                        a.zoom_vars[k].set(v)
                    a.resize_pet()
                    for t in [1378, 1388, 1397]:
                        tick(a, t)
                        L = a.pet_layout()
                        for tag in [
                            "dial",
                            "time",
                            "medals",
                            "speech",
                            "speech_text",
                            "inscription",
                            "avatar",
                            "adun",
                            "adun_skill",
                            "adun_rate",
                            "adun_energy",
                        ]:
                            bounds = a.pet.bbox(tag)
                            if bounds:
                                x, y, X, Y = bounds
                                assert (
                                    x >= -1
                                    and y >= -1
                                    and X <= L.w + 1
                                    and Y <= L.h + 1
                                ), (tag, bounds, L)
                        if t != 1397:
                            assert labels(a, "speech_text") == a._speech[1:]
                    tick(a, 1378)
                    a.on_pointer(NS(x=L.gx + round(46 * L.g), y=L.gy + round(42 * L.g)))
                    assert a._hover and a._speech[0] != "medal"
                    a.hover_pet(False)
                a.preferences["artanis_medals"].set(False)
                a.apply_prefs()
                assert not a.pet.find_withtag("medals") and a._speech[0] != "medal"
                a.preferences["artanis_medals"].set(True)
                a.apply_prefs()
                assert a.pet.find_withtag("medals")
        finally:
            a.toggle_demo()
    print(
        "P0-P3, four calls, 1 vote, flip, upgrades, red warning, double lanes, hover, 5 sizes, switch OK"
    )


def net(a):
    for delta in (19, 20, 54):
        start_for_alert(a, 522)
        if not a.collapsed:
            a._toggle_collapsed()
        try:
            assert not labels(a)
            frame(a, 522, ally="Kerrigan")
            assert labels(a) == hierarch.FRONT and glowing(a) == ("重创",)
            assert a._hierarch.start is None  # 红点只剩 20 秒，推迟开场演说
            assert tick(a, 527)[0] == "red"
            assert labels(a) == hierarch.FRONT and glowing(a) == ("重创",)
            assert tick(a, 542)[0] == "red"
            frame(a, 552, pop=100 - delta, created=15)
            assert a._dial_text == "00:50"
            if delta < 20:
                assert not a._loss.until and labels(a) != hierarch.BACK
            else:
                assert a._loss.until == 556 and a._face == "scout"
                assert labels(a) == hierarch.BACK and hierarch.LOSS == a._speech[1:], (
                    a._speech
                )
                assert tick(a, 555.95)[1:] == hierarch.LOSS and not glowing(a)
                assert "提供战士" not in tick(a, 556)[2]
                assert labels(a) == hierarch.FRONT and a._face != "scout"
                assert tick(a, 568)[1:] != hierarch.LOSS and glowing(a) == ("重创",)
                frame(a, 577, pop=49, created=15)
                assert a._loss.until == 556
                a._loss.until = 596
                assert tick(a, 587)[0] == "red" and labels(a) == hierarch.FRONT
                assert a._face == "wave" and glowing(a) == ("重创",)
        finally:
            a._end_game()
        assert (
            not a._loss.until
            and a._hierarch.start is None
            and not a.pet.find_withtag("medals")
        )
        assert not a._hierarch.ally and not a._hierarch.done
    print(
        "Temple 19/20/54, four-second loss, return to ally badge, same wave once, preemption, reset OK"
    )


def automatic(a):
    for ally, (mark, first, last) in hierarch.REPLIES.items():
        a._start_game(engine.GameSnapshot(5, "往日神庙-A"))
        try:
            assert a._speech[0] != "medal"  # 默认选项不能冒充识别结果
            frame(a, 6, ally=ally)
            assert a._speech[2] == hierarch.BOAST[0], a._speech
            for t, txt in [
                (8, hierarch.BOAST[1]),
                (10, hierarch.BOAST[2]),
                (12, hierarch.BOAST[3]),
                (31, first),
                (34, last),
            ]:
                a._apply_snapshot(engine.GameSnapshot(t, "往日神庙-A"))
                assert a._speech[2] == txt, (t, a._speech)
            assert tick(a, 38)[0] != "medal"
            assert labels(a) == hierarch.FRONT and glowing(a) == (hierarch.FRONT[mark],)
            assert a._hierarch.done == {"ally"}
        finally:
            a._end_game()
    a._start_game(engine.GameSnapshot(5, "往日神庙-A"))
    try:
        frame(a, 6, ally="Karax")
        tick(a, 18)
        assert labels(a) == hierarch.FRONT and not glowing(a)
        frame(a, 19, ally="Zeratul")
        assert glowing(a) == ("手刃",)
    finally:
        a._end_game()
    for p, (q, r) in hierarch.PRESTIGE.items():
        a._start_game(engine.GameSnapshot(5, "往日神庙-A"))
        try:
            frame(a, 6, p=p, unit="不朽者")
            tick(a, 31)
            if p == 1:
                assert a._speech[0] != "medal"
                frame(a, 32, p=1)
            assert a._speech[2] == q, (p, a._speech, a._hierarch.done)
            assert tick(a, 35)[2] == r
            if p == 1:
                frame(a, 96, p=1)
                assert "狂热者" in a._speech[2], a._speech
                assert "龙骑士" in tick(a, 99)[2]
                assert "还是刚才那位" in tick(a, 102)[2]
                assert tick(a, 106)[0] != "medal"
        finally:
            a._end_game()
    a._start_game(engine.GameSnapshot(4, "往日神庙-A"))
    try:
        frame(a, 6, p=1, unit="不朽者")
        frame(a, 32, p=1, unit="不朽者", lines={"shield": live.Line(1)})
        assert "护盾" in a._speech[2], a._speech
        assert tick(a, 35)[2] == "战士呢？"
        assert tick(a, 40)[0] != "medal"
        choose(a, "Karax")
        assert not a.pet.find_withtag("medals")
    finally:
        a._end_game()
    print(
        "Five identified allies, one-shot replies, actual P1 Dragoon gate, P0-P3, shield and commander switch OK"
    )


def switching(a):
    choose(a, "Artanis", 0)
    a._start_game(engine.GameSnapshot(5, "往日神庙-A"))
    if not a.collapsed:
        a._toggle_collapsed()
    try:
        frame(a, 6, ally="Kerrigan", p=0)
        tick(a, 18)
        assert glowing(a) == ("重创",)
        a.game_time = 19
        a.apply_live(a._sync_token, live.Frame(19, None))
        assert glowing(a) == ("重创",) and labels(a) == hierarch.FRONT
        a.manual_player("commander")
        choose(a, "Swann")
        frame(a, 20, ally="Zeratul", p=0)
        assert not labels(a)
        for cid in ("Karax", "Swann", "Fenix"):
            choose(a, cid)
            assert not labels(a)
            choose(a, "Artanis")
            assert glowing(a) == ("手刃",) and a._hierarch.start == 6
        assert tick(a, 31)[2] == hierarch.REPLIES["Zeratul"][1]
        frame(a, 32, ally="Kerrigan", p=0)
        assert glowing(a) == ("重创",) and not a._hierarch.current
        assert tick(a, 34)[2] != hierarch.REPLIES["Zeratul"][2]
        assert tick(a, 91)[2] == hierarch.PRESTIGE[0][0]
        a.manual_player("prestige")
        choose(a, "Artanis", 3)
        assert not a._hierarch.current
        assert tick(a, 94)[2] != hierarch.PRESTIGE[0][1]
        assert tick(a, 178)[0] != "red"
        assert tick(a, 179)[0] == "red" and glowing(a) == ("重创",)
    finally:
        a._end_game()
    assert not a._hierarch.ally and not a._hierarch.done and not labels(a)
    print("Artanis: transient identity gap, late ally, switch back, corrected lines, red priority OK")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False)
    try:
        check_demo(app)
        net(app)
        automatic(app)
        switching(app)
    finally:
        app.shutdown()
