"""真实 Tk 按钮和游戏时钟路径。保留刷新缓存，禁用声音和外部同步。"""

import tkinter as tk

import engine
import main
from test_hierarch import labels
from test_zhcn import choose


def button(widget, title):
    for child in widget.winfo_children():
        if isinstance(child, tk.Button) and child.cget("text") == title:
            return child
        found = button(child, title)
        if found:
            return found


def review(a):
    def snapshot(t):
        # 使用实际轮询路径。手动调用 changed() 会清空缓存，掩盖小数秒失效。
        a._handle_snapshot(engine.GameSnapshot(t, a.current_map), "已连接")

    def start(mapname, t, cid="Raynor"):
        if a.in_game:
            a._end_game()
        a._start_game(engine.GameSnapshot(t, mapname))
        choose(a, cid, 2)
        if not a.collapsed:
            a._toggle_collapsed()

    first = button(a.root, "刚击杀首个敌人")
    revive = button(a.root, "重生者刚出现")
    deploy = button(a.root, "进攻部署刚落地，重新计时")
    start("虚空降临", 127.625, "Dehaka")
    first.invoke()
    assert a._revive_anchor == 137.625
    for t, seconds in (
        (136.125, 2), (136.625, 1), (137.125, 1),
        (137.625, 55), (137.9375, 55), (138.625, 54)
    ):
        snapshot(t)
        assert a.mutdetail["revive"].cget("text").endswith(f"00:{seconds:02}")
        assert ("重生者" in a._message) == (seconds <= 10)
        if seconds <= 10:
            assert labels(a, "speech_text")[0] == f"虚空重生者约 {seconds} 秒"
    snapshot(145.375)
    deploy.invoke()
    snapshot(147.75)
    revive.invoke()
    for t, key, suffix in (
        (202.25, "revive", "00:01"), (202.75, "revive", "00:55"),
        (275.125, "deploy", "00:01"), (275.375, "deploy", "02:10"),
    ):
        snapshot(t)
        assert a.mutdetail[key].cget("text").endswith(suffix)
        assert suffix in a.mutbar.cget("text")

    # 裂隙固定在 140 秒，重生者先到、后到及同时到的三种顺序。
    for target in (139, 140, 141):
        start("虚空降临", target - 10)
        a.preferences["rift"].set(True)
        first.invoke()
        snapshot(138)
        text = labels(a, "speech_text")
        rift, rebirth = "虚空裂隙×2 2 秒", f"虚空重生者约 {target - 138} 秒"
        assert text == ((rebirth, rift) if target < 140 else (rift, rebirth)), text
        assert a._message == "  ·  ".join(text)
        snapshot(140)
        assert "裂隙" not in a._message
        assert ("重生者" in a._message) == (target > 140)

    # 雷诺步兵武器 70 秒开升，230 秒完成。225 秒触发攻防，天界封锁另有红点。
    for name in ("虚空降临", "天界封锁"):
        start(name, 70)
        a._mark_upgrade("infantry_attack")
        snapshot(219)
        a.preferences["rift"].set(True)
        first.invoke()
        snapshot(225)
        assert "步兵武器" in a._message
        assert "重生者" not in a._message and "裂隙" not in a._message
        if name == "天界封锁":
            assert a._speech[0] == "red" and "15秒" in labels(a, "speech_text")[0]
        else:
            assert "步兵武器" in str(labels(a, "speech_text"))
    # 未见菜单事件而游戏时间回到开局，上一局的计时与突变都要清空。
    snapshot(2)
    assert not any(a.preferences[k].get() for k in a.mutations)
    assert a._revive_anchor is None and a._deploy_anchor is None
    assert not a.mutbar.winfo_manager()
    start("亡者之夜", 270, "Nova")
    a.preferences["deploy"].set(True)
    a.changed()
    for t, left in ((279.99, None), (280, 10), (289.5, 1), (290, None),
                    (410, 10), (420, None), (670, 10)):
        snapshot(t)
        if left is None:
            assert "进攻部署" not in a._message
        else:
            assert labels(a, "speech_text") == (f"进攻部署约 {left} 秒", "留意部队附近的空投")
    a.preferences["rift"].set(True)
    snapshot(672)
    assert set(labels(a, "speech_text")) == {"进攻部署约 8 秒", "虚空裂隙×4 8 秒"}
    a.preferences["rift"].set(False)
    snapshot(683.5)
    deploy.invoke()
    snapshot(800)
    assert "进攻部署" not in a._message
    snapshot(804)
    assert "进攻部署约 10 秒" in a._message
    snapshot(2)
    assert not a.preferences["deploy"].get() and a._deploy_anchor is None
    print("Fractional anchors, two mutation orders and tie, upgrade/red priority, reset OK")


if __name__ == "__main__":
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False, suggest_first=False)
    try:
        review(app)
    finally:
        app.shutdown()
