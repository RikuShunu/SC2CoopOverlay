import ctypes, time, os, tempfile, json
import main, engine as o, overlay, danger
from ui import *

ctypes.windll.user32.SetProcessDPIAware()


def new():
    app = main.create(["--test"])
    app.root.attributes("-alpha", 0)
    app._start_game(o.GameSnapshot(100, "往日神庙-A"))
    app.root.update()
    return app


a = new()
d = a.data


def select(cid, p=0):
    a.commander_var.set(d.commander_by_id[cid]["zh"])
    a._on_combo_changed()
    a.prestige_combo.current(p)
    a._on_combo_changed()


def tick(t):
    a.game_time = t
    a._refresh_wave()
    a._refresh_upgrade_controls()
    a._refresh_status()


def frames(blob, handles={"5-S2-1-1"}):
    return o.frame_evidence(blob, handles, d.commander_by_id, d.upgrade_rules)


owner = b"5-S2-1-1\0Nova\0"
friend = b"5-S2-1-2\0Artanis\0"
car = b" TerranVehicleAndShipWeaponsLevel2 TerranInfantryWeaponsLevel3 ProtossShieldsLevel3"
# 全局出现升级名字不能说明完成，更不能证明归属。
assert frames(owner + friend + car)[1] == {}
assert frames(friend + owner + car)[1] == {}
assert not frames(owner + friend + car, {"5-S2-1-1", "5-S2-1-2"})[0]
assert not frames(owner.replace(b"-1\0", b"-11\0") + friend + car)[0]
assert not frames(owner + car)[1]
assert not frames(owner + friend.replace(b"Artanis", b"Nova") + car)[1]
for cid, rule in d.upgrade_rules.items():
    for t in rule["tracks"]:
        for prefix in t["prefixes"]:
            assert not frames(owner + friend + prefix.encode() + b"2")[1]
a._handle_sync_state(a._sync_token - 1, "Nova", {"vehicle_attack": 2})
assert not a.track_levels
a._handle_sync_state(a._sync_token, "Nova", {"vehicle_attack": 2})
a._mark_upgrade("vehicle_attack")
assert a.track_levels["Nova:vehicle_attack"] == 2
a._handle_sync_state(a._sync_token, "Nova", {"infantry_attack": 3})
assert not a.track_levels.get("Nova:infantry_attack")
print("ownership, bare names, ambiguous & NPC cases OK")
for k, v in d.rules.items():
    players = [dict(name="") for j in range(v["total"])]
    for idx, options in v["checks"]:
        players[idx] = {"name": options[0]}
    assert d.detect(players).split("-")[0] == d.resolve_map(k).split("-")[0]
for cid in d.commander_by_id:
    select(cid)
    for s in ("normal", "wave", "idle"):
        assert a.avatar(cid, s)
    for p in range(4):
        select(cid, p)
        for i in range(6):
            a.page(i)
        for c in d.comps:
            for j in range(1, 8):
                e = dict(t=900, meta="T" + str(j), wave=True)
                r = a.risk(e, c)
                assert len(r.targets) <= 2
                assert len(pool(a, e, c)[0])
print("17 map cases, 18 x 4 prestige pages, 54 sprites, 9576 risk cases OK")
select("Kerrigan")
a.supply = [0, 50, 0]
e = dict(t=900, meta="T5", wave=True)
c = d.comps[16]
rg = a.risk(e, c)
a.supply = [0, 0, 50]
ra = a.risk(e, c)
print("ground", rg, "air", ra)
assert (
    rg.level == "极高"
    and "爆虫" in rg.targets and rg.targets[0] == "飞蛇"
    and "爆虫" not in ra.targets
    and ra.targets[0] in ("爆蚊", "飞蛇")
)
a.army_choice.set("重装地面")
assert a.risk(e, c).profile == "重装地面"
select("Vorazun", 3)
tick(1378)
a.quick_skill()
assert "04:00" in a.note.cget("text"), a.note.cget("text")
a.cast("guard")
assert "已记卫队" in a.note.cget("text")
select("Nova", 3)
a.quick_skill()
assert "03:30" in a.note.cget("text")
select("Alarak")
a.task_inputs.update({("Alarak", "s"): "3", ("Alarak", "a"): "2"})
assert a.plan("Alarak", 0, 30, e, c)[2] == "死徒缺 3 名"
select("Stukov", 3)
a.task_inputs["Stukov", "walk"] = "30"
_, summary, alarm = a.plan("Stukov", 3, 35, e, c)
assert "转场" not in alarm and "扎根" in summary and "赶路" not in summary
select("Fenix")
a.task_inputs["Fenix", "航母"] = "0"
assert "航母" in a.plan("Fenix", 0, 31, e, c)[2]
assert len(a.cells) == 6
select("Artanis")
tick(1411)
old = a.estimate(a.current_wave_event, c)
a.adjust(5)
assert a.current_wave_event["t"] == 1434 and a.estimate(a.current_wave_event, c) == old
a.adjust(0)
tick(1414)
assert a._face == "wave"
tick(1431)
a.adjust("now")
assert a.data.shifts[a.current_map] == 2
a._handle_snapshot(o.GameSnapshot(1431, in_game=False), "menu")
assert not a.in_game and not a.track_levels and not a.data.shifts and not a.skills
a._handle_snapshot(o.GameSnapshot(1431), "stale")
assert not a.in_game
a._handle_snapshot(o.GameSnapshot(4, "天界封锁"), "ok")
assert a.in_game and a.current_map == "天界封锁"
a._handle_snapshot(o.GameSnapshot(float("nan")), "bad")
assert a.game_time == 4
print("calibration/reset, roster, resource, skill and timer cases OK")
a._play_alert = lambda k, *args: hits.append((now, k))
total = 0
for name, s in d.schedules.items():
    if name == "亡者之夜":
        continue
    hits = []
    a.current_map = name
    a.alerted.clear()
    a._ocr_token += 1
    events = [e for e in a.active_schedule()["events"] if e["wave"]]
    waves = [e["t"] for e in events]
    confirmed = [e["t"] for e in events if not (e.get("estimate_only") or e.get("window"))]
    total += sum(e["wave"] for e in s["events"])
    for now in sorted(set(t + off for t in waves for off in range(-18, 7))):
        a.game_time = now
        a._refresh_wave()
        a._refresh_wave()
    leads = [t for t, k in hits if k == "red_soon"]
    spawns = [t for t, k in hits if k == "red_spawn"]
    assert spawns == confirmed, (name, spawns, confirmed)
    assert len(leads) == len(waves) and all(
        13 <= t - u <= 15 for t, u in zip(waves, leads)
    ), (name, leads, waves)
assert total == 217, total
print("all", total, "wave alerts OK")
a.shutdown()
