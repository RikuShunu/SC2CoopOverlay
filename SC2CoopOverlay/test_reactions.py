"""两位指挥官的挂件回归。只用合成数据，检查真实的 Tk 画布和波次选择。"""
import ctypes

import army
import engine
import live
import main
from test_hierarch import start_for_alert


def tick(app, now):
    app.game_time = now
    app.changed()
    return app._face


def demo(app, cid, prestige):
    app.commander_var.set(app.data.commander_by_id[cid]["zh"])
    app._on_combo_changed()
    app.prestige_combo.current(prestige)
    app._on_combo_changed()
    app.enter_demo()
    try:
        assert app._current_prestige_index() == prestige
        assert tick(app, 1378) == "normal"
        assert tick(app, 1380) == "normal" and "快升好了" in app._speech[1]
        assert tick(app, 1386) == "regroup" and "战损" in app._speech[1]
        assert tick(app, 1389) == "idle" and "60 秒" in app._speech[1]
        assert tick(app, 1396.99) == "idle"

        # 空转和集结不能盖住紧急反隐提醒，凯瑞甘 P1 没有欧米茄虫。
        app._loss.until = 1416
        app._nag.clear()
        assert tick(app, 1397) == "wave" and app._dial_text == "00:15"
        need = "留扫描" if cid == "Raynor" else "带眼虫" if prestige == 1 else "带反隐"
        assert app._speech[0] == "red" and need in app._speech[2], app._speech
        assert tick(app, 1411.99) == "wave"
        on_spawn = "ascended" if cid == "Kerrigan" else "wave"
        assert tick(app, 1412) == on_spawn and app._dial_text == "+00:00"
        assert "右下" in app._speech[1] and "左上" in app._speech[1]
        assert tick(app, 1416) == "wave" and app._dial_text == "00:06"
        assert tick(app, 1422) == on_spawn
    finally:
        app.toggle_demo()


def net_loss(app, cid, delta):
    # 542 秒出兵。模拟前后相隔 30 秒的两帧，新增敌军已清空。
    start_for_alert(app, 522)
    if not app.collapsed:
        app._toggle_collapsed()

    def observe(t, supply, created):
        app.game_time = t
        frame = live.Frame(
            t, None, cid=cid, prestige=3, lines={},
            troops=army.Army((supply, 0, 0), "", "", 0),
            hostile={(2, "Zergling"): (1, created)},
        )
        app.apply_live(app._sync_token, frame)

    try:
        observe(522, 100, 1)
        assert app._face == "normal" and tick(app, 527) == "wave"
        assert tick(app, 542) == ("ascended" if cid == "Kerrigan" else "wave")
        if cid == "Kerrigan":
            assert tick(app, 549) == "ascended"
        observe(552, 100 - delta, 13)
        assert not app.wave_view().active and app._dial_text == "00:50"
        if delta < 20:
            assert app._face == "normal" and not app._loss.until
        else:
            assert app._face == "regroup" and app._loss.until == 564
            assert tick(app, 563.99) == "regroup"
            assert tick(app, 564) == "normal"
        assert tick(app, 587) == "wave"
        if cid == "Kerrigan":
            assert tick(app, 602) == "ascended"
            assert tick(app, 641.9) == "ascended"
            assert tick(app, 642) == "normal"
    finally:
        app._end_game()
    assert app._face == "normal" and app._loss.until == 0


def check():
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg["sound"] = False
    try:
        for cid in ("Raynor", "Kerrigan"):
            for p in range(4):
                demo(app, cid, p)
            for delta in (19, 20):
                net_loss(app, cid, delta)
            print(cid, "P0-P3, -15/0, overlapping warnings, 19/20, +12, clear and reset OK")
    finally:
        app.shutdown()


if __name__ == "__main__":
    check()
