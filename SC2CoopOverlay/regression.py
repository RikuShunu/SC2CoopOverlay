from ui import *
import engine as o, engine as config, main, os, tempfile, json
from overlay import checked_config

a = main.create(["--test"])
a.root.attributes("-alpha", 0)
a.cfg["suggest_first"] = True  # 旧版首升建议仍可选，验证 20/21 临界值。
a._start_game(o.GameSnapshot(100, "往日神庙-A"))
d = a.data
errors = []
a.root.report_callback_exception = lambda *e: errors.append(e)
for job in a.root.tk.call("after", "info"):
    a.root.after_cancel(job)
a._play_alert = lambda k, *args: alerts.append(k)
alerts = []


def tick(t):
    a.game_time = t
    a._refresh_status()
    a._refresh_wave()
    a._refresh_upgrade_controls()


def change(cid):
    a.commander_var.set(d.commander_by_id[cid]["zh"])
    a._on_combo_changed()


def supply(*values):
    for v, row in zip(values, a.supply_rows):
        row[2].set(str(v))
    a.save_supply()


def active():
    return [
        r["id"]
        for r in a.track_widgets
        if r["id"] and r["elapsed"].cget("text") not in ("未达标", "已静音", "已满")
    ]


def mapselect(name):
    a.map_var.set(name)
    a._on_map_selected()


tick(1393)
supply(20, 20)
assert not active(), active()
supply(20, 21)
assert active() == ["shield", "air_attack", "air_armor"], active()
supply(21, 20)
assert active() == ["ground_attack", "ground_armor", "shield"]
supply(21, 21)
assert len(active()) == 5
a.track_widgets[2]["button"].invoke()
assert a.track_levels["Artanis:shield"] == 1
a.undo_btn.invoke()
assert not a.track_levels["Artanis:shield"]
a.track_widgets[2]["mute"].invoke()
assert len(active()) == 4
a.track_widgets[2]["mute"].invoke()
assert len(active()) == 5
a.prestige_combo.current(2)
a._on_combo_changed()
change("Nova")
assert a._current_prestige_index() == 0
assert not active()
supply(21, 0, 21)
assert len(active()) == 4
change("Artanis")
assert a._current_prestige_index() == 2
change("Stetmann")
supply(20, 1, 0)
assert len(active()) == 3
a._handle_sync_state(a._sync_token, "Stetmann", {"melee_attack": 1})
a._mark_upgrade("melee_attack")
assert a.track_levels["Stetmann:melee_attack"] == 1
tick(1413)
a._mark_upgrade("melee_attack")
assert a.track_levels["Stetmann:melee_attack"] == 2
a.undo()
assert a.track_levels["Stetmann:melee_attack"] == 1
# 三路压轴波时间由地图表决定，预告和出兵后的接敌期都使用新斯台特曼接敌图。
last_wave = max(e["t"] for e in a.active_schedule()["events"] if e.get("wave"))
tick(last_wave - 2)
assert a.wave_view().urgent and a.art_key[1] == "wave", a.art_key
tick(last_wave + 10)
assert a.wave_view().active and a.art_key[1] == "wave", a.art_key
tick(last_wave + 48)
assert not a.wave_view().active and a.art_key[1] == "normal", a.art_key
tick(1613)
assert a.art_key[1] == "idle", a.art_key
for cid in d.commander_by_id:
    change(cid)
    tracks = a._current_upgrade_tracks()
    assert len(tracks) == len([r for r in a.track_widgets if r["id"]])
    for i, t in enumerate(tracks):
        key = cid + ":" + t["id"]
        for j in range(7):
            a.track_widgets[i]["button"].invoke()
        assert a.track_levels[key] == t["max_level"], (cid, key, a.track_levels)
    # 手动标记末级后，倒计时结束才退出待研究状态。
    if tracks:
        tick(a.game_time+300)
    assert not active(),(cid,active())
for c in d.comps:
    for t in range(1, 8):
        event = dict(t=900, meta=f"T{t}")
        pool_ids, tier = pool(a, event, c)
        assert tier == f"T{t}" and all(x in a.stats for x in pool_ids)
        lines, alert = prediction(a, event, c)
        assert len(lines.splitlines()) == 1 + len(pool_ids)
assert threats(a, dict(t=600, meta="T4"), d.comps[5]) == ["黑暗圣堂武士"]
assert not threats(a, dict(t=600, meta="T4"), d.comps[9])
assert threats(a, dict(t=600, meta="T4"), d.comps[14]) == ["潜伏者"]
assert not threats(a, dict(t=700, meta="T4"), d.comps[11])
assert threats(a, dict(t=720, meta="T4"), d.comps[11]) == ["女妖"]
assert mutator("prop", 207) == ("×1", 1)
assert mutator("prop", 747) == ("×2", 1)
assert mutator("prop", 1107) == ("×4", 1)
assert mutator("prop", 1427) == ("×5", 1)
assert mutator("prop", 1428) == ("×5", 50)
assert mutator("deploy", 289) == ("约", 1)
assert mutator("deploy", 295, 291) == ("约", 126)
assert mutator("hero", 299) == ("池 +2", 1)
assert mutator("hero", 1200) == ("池 +1", 30)
mapselect("亡者之夜")
tick(209)
assert a.timer.cget("text") == "00:01"
tick(210)
assert "第 1 夜" in a.headline.cget("text")
tick(449)
assert a.timer.cget("text") == "00:01"
tick(450)
assert "第 2 天" in a.headline.cget("text")
tick(839)
assert a.current_wave_event["t"] == 840
tick(2655)
assert a.current_wave_event["t"] == 2655
a.preferences["prop"].set(True)
a._handle_snapshot(o.GameSnapshot(2656, in_game=False), "已连接")
a._handle_snapshot(o.GameSnapshot(2656, in_game=False), "已连接")
assert not a.in_game and not a.track_levels and not a.preferences["prop"].get()
a._handle_snapshot(o.GameSnapshot(2656), "已连接")
assert not a.in_game
a._handle_snapshot(o.GameSnapshot(5, map_hint="天界封锁"), "已连接")
print(a.in_game, a.current_map, a.manual_map, a.game_time, d.resolve_map("天界封锁"))
assert a.in_game and a.current_map == "天界封锁"
assert not any(a.supply)
for i in range(6):
    a.page(i)
a._toggle_collapsed()
a._toggle_collapsed()
a.root.update_idletasks()
assert not errors, errors
print(
    "18 commanders, 133 composition tiers, thresholds, cap, undo, detection, prestige, mutators, cycles, reset and 6 tabs OK"
)
a.shutdown()
with tempfile.TemporaryDirectory(dir=".") as temp:
    old = config.config_path
    config.config_path = lambda: os.path.join(temp, "test.json")
    with open(config.config_path(), "w", encoding="utf-8-sig") as f:
        json.dump(
            dict(
                alpha=None,
                ocr_interval=[],
                prestige="2",
                sound="false",
                upgrade_interval=0,
            ),
            f,
        )
    r = checked_config()
    assert (
        r["alpha"] == 0.96
        and r["upgrade_interval"] == 240
        and r["ocr_interval"] == 3
        and r["prestige"] == 2
        and not r["sound"]
    )
    with open(config.config_path(), "w", encoding="utf-8") as f:
        json.dump({"sound": True, "voice": False}, f)
    muted = checked_config()
    assert not muted["sound"] and muted["voice"]
    config.config_path = old
    print("config guard OK")
