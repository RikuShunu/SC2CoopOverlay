"""国服简中显示回归。不依赖客户端、网络或个人配置。"""

import ctypes
from types import SimpleNamespace
from tkinter import font

import army
import battle
import engine
import main
import ui


def choose(app, cid, prestige=0):
    app.commander_var.set(app.data.commander_by_id[cid]["zh"])
    app._on_combo_changed()
    app.prestige_combo.current(prestige)
    app._on_combo_changed()
    app.changed()


def hover_champion(app, index):
    box = app.pet.bbox(app.pet.find_withtag("reserve_icon")[index])
    x, y, x2, y2 = box
    app.on_pointer(SimpleNamespace(x=(x + x2) // 2, y=(y + y2) // 2))
    return app._speech[1]


def check(app):
    d = app.data
    assert len(d.commanders) == 18 and len(d.comps) == 19
    assert len({c["zh"] for c in d.comps}) == 19
    app._start_game(engine.GameSnapshot(100, "往日神庙-A"))
    longest = 0
    for c in d.commanders:
        choose(app, c["id"])
        assert app._current_commander()["id"] == c["id"]
        assert len(c["prestiges"]) == 4
        titles = app.prestige_combo.cget("values")
        app.root.update_idletasks()
        face = font.Font(root=app.root, font=app.prestige_combo.cget("font"))
        for p, val in enumerate(c["prestiges"]):
            assert val["name"] and not val["name"].startswith("威望")
            assert titles[p] == f"P{p} {val['name']}"
            longest = max(longest, face.measure(titles[p]))
            assert (
                face.measure(titles[p]) + app.px(25) <= app.prestige_combo.winfo_width()
            ), (titles[p], face.measure(titles[p]), app.prestige_combo.winfo_width())
    assert d.commander_by_id["Vorazun"]["prestiges"][3]["name"] == "暗影守护者"
    assert d.commander_by_id["Stukov"]["zh"] == "斯托科夫"
    assert app.mutations["unseen"] == "来去无踪"
    assert ui.DETECT["Stetmann"] == "机械眼虫"
    assert ui.DETECT["Nova"] == "铁鸦II型" and ui.DETECT["Horner"] == "忒伊亚铁鸦"
    for unit, title in (
        ("Reaver", "掠夺者"),
        ("Marauder", "劫掠者"),
        ("Raven", "铁鸦"),
    ):
        assert app.stats[unit][0] == title
    for p in range(4):
        choose(app, "Karax", p)
        c = d.commander_by_id["Karax"]
        assert "幻影战机" in c["core"] and "幻影战机" in c["aa"]
        app.comp_var.set(engine.pretty_comp_name(d.comps[4]))
        app._on_combo_changed()
        app._refresh_recommendation()
        rec = app.reco_label.cget("text")
        assert rec.count("幻影战机") == 1 and "警戒者" in rec, rec
        assert "米拉奇" not in rec
    for cid, unit, expected in (
        ("Karax", "PhoenixPurifier", "幻影战机"),
        ("Karax", "SentryPurifier", "激励者"),
        ("Karax", "ZealotPurifier", "警戒者"),
        ("Fenix", "ZealotPurifier", "军团士兵"),
    ):
        assert army.measure({unit: [(6, 0, 0)]}, cid, 0).main == expected
    choose(app, "Fenix")
    app._toggle_collapsed()
    app.root.update_idletasks()
    heroes = ("卡尔达利斯", "塔里斯", "塔尔达林", "战争使者", "摩约", "科罗拉里昂")
    for i, (hero, unit) in enumerate(zip(heroes, battle.RESERVES, strict=True)):
        assert hover_champion(app, i) == f"{hero} · {unit}", app._speech
    print(
        "zhCN OK: 18 commanders, 72 menu labels, 19 comps, Karax P0-3, 6 hero hovers",
        "max title width",
        longest,
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.attributes("-alpha", 0)
    app.cfg["sound"] = False
    try:
        check(app)
    finally:
        app.shutdown()
