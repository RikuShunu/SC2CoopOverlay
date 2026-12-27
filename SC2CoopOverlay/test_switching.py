"""在一个真实 Tk 窗口轮换十八位指挥官。仅回放合成快照，不启动游戏。"""

import ctypes
from dataclasses import replace

import army
import battle
import dialogue
import engine
import hierarch
import kerrigan
import live
import main
import petview
import raynor
import resync
from test_hierarch import labels, tick
from test_zhcn import choose

# 每组刚好 20 作战人口。用真实的兵种表和玩家槽位计数。
ARMIES = {
    "Fenix": {"AdeptFenix": 10},
    "Raynor": {"Marine": 20},
    "Zagara": {"HotSSwarmling": 40},
    "Swann": {"Goliath": 10},
    "Artanis": {"Dragoon": 10},
    "Alarak": {"Supplicant": 10},
    "Stukov": {"StukovInfestedSiegeTank": 6, "SIQueen": 1},
    "Kerrigan": {"Hydralisk": 10},
    "Vorazun": {"CorsairMP": 10},
    "Tychus": {"TychusReaper": 1, "TychusMedic": 1},
    "Karax": {"ImmortalAiur": 5},
    "Abathur": {"RoachVile": 10},
    "Nova": {"Marauder_BlackOps": 10},
    "Horner": {"HHReaper": 20},
    "Dehaka": {"DehakaRavasaur": 10},
    "Zeratul": {"ZeratulStalker": 10},
    "Mengsk": {"TrooperMengsk": 20},
    "Stetmann": {"ZerglingStetmann": 40},
}


def group(cid, slot, before):
    units = {}
    for unit, n in ARMIES[cid].items():
        # 另一槽兵力反向变化。把两人相加会抵消本人的损失。
        row = [(int(before) * n,), (int(not before) * n,)]
        units[unit] = row[::-1] if slot else row
    return army.measure(units, cid, slot)


def frame(cid, p, slot, before):
    ally = "Karax" if cid != "Karax" else "Artanis"
    return live.Frame(
        522 if before else 552,
        None,
        cid=cid,
        prestige=p,
        slot=slot,
        lines={},
        ally=ally,
        ally_p=(p + 1) % 4,
        troops=group(cid, slot, before),
        hostile={(2, "Zergling"): (1, 1 if before else 13)},
    )


def start(a):
    a._start_game(engine.GameSnapshot(522, "往日神庙-A"))
    if not a.collapsed:
        a._toggle_collapsed()
    assert not (a.skills or a.task_inputs or a.backups or a._loss.shown)
    assert not a._hover and a._hover_cell == a._hover_row == -1


def send(a, f):
    a.game_time = f.t
    a.apply_live(a._sync_token, f)


def matrix(a):
    assert set(ARMIES) == set(dialogue.LINES) == set(a.data.commander_by_id)
    assert dialogue.LOSS_TITLE == "战损 · 减员≥20人口"
    for p in range(4):
        for i, cid in enumerate(ARMIES):
            start(a)
            try:
                slot = (i + p) % 2
                before = frame(cid, p, slot, True)
                after = frame(cid, p, slot, False)
                assert sum(before.troops.supply) == 20 and sum(after.troops.supply) == 0
                send(a, before)
                assert (
                    a._current_commander()["id"] == cid
                    and a._current_prestige_index() == p
                ), (cid, p)
                assert a.data.commander_by_id[before.ally]["zh"] in a.ally_label.cget(
                    "text"
                )
                assert not a._loss.until
                send(a, after)
                expiry = (
                    556 if cid in {"Artanis", "Swann", "Stukov", "Vorazun"} else 564
                )
                assert a._loss.until == expiry, (cid, p, a._loss.until)
                assert a._speech[1:] == dialogue.alert(cid, "loss")[1:], (
                    cid,
                    p,
                    a._speech,
                )
                assert labels(a, "speech_text") == a._speech[1:], (cid, p, a._speech)
                assert (a._face == "scout") == (cid == "Artanis")
                assert (a._face == "regroup") == (
                    "regroup" in petview.REACTIONS.get(cid, ())
                )
                assert (labels(a) == hierarch.BACK) == (cid == "Artanis")
                assert tick(a, expiry)[1] != dialogue.LOSS_TITLE
                assert tick(a, 587)[0] == "red"
                a._hover, a._hover_cell, a._hover_row = True, 4, -2
            finally:
                a._end_game()
            assert not a._loss.until and a._live_owner is None
        print(
            f"P{p}: 18 commanders, both slots, 20 supply, actual speech, portraits, expiry and red warning OK",
            flush=True,
        )


def boundary():
    for cid in ARMIES:
        for lost in (19, 19.5, 20, 21):
            loss = battle.Loss()
            for t, pop, wave in [
                (510, 80, 520),
                (532, 80 - lost, 520),
                (540, 80, 550),
                (570, 55, 550),
            ]:
                f = frame(cid, 0, 0, False)
                f.t = t
                f.troops = army.Army((0, pop, 0), "", "", 0)
                loss.observe("map", f, [{"t": wave, "base": 500, "wave": True}])
                if t == 532:
                    assert bool(loss.until) == (lost >= 20)
                    first = loss.until
            # 校时后即使同一波再次满足触发条件，也不能续期。
            assert len(loss.shown) == 1
            if lost >= 20:
                assert loss.until == first
            else:
                assert loss.until > 570
    print("18 commanders: 19, 19.5, 20 and 21; no second trigger after rescheduling OK")


def army_forms():
    from math import ceil

    # 只取已核对的 CUnit。埋地和地面合并，维京、收割者等按当前形态分栏。
    burrow = {
        "Abathur": "RoachVile Roach RavagerAbathur Queen SwarmHost Brutalisk",
        "Dehaka": (
            "DehakaZerglingLevel2 DehakaRavasaur DehakaRoachLevel2 DehakaRoachLevel3 "
            "DehakaHydraliskLevel2 ImpalerDehaka DehakaSwarmHost DehakaPrimalSwarmHost "
            "DehakaUltraliskLevel2 DehakaUltraliskLevel3"
        ),
        "Kerrigan": (
            "QueenCoop Queen HotSRaptor Zergling HydraliskLurker Hydralisk Lurker "
            "Ultralisk HotSTorrasque"
        ),
        "Zagara": (
            "QueenCoop HotSSwarmling Zergling HotSSplitterlingBig HotSHunter "
            "Baneling InfestedAbomination"
        ),
        "Stukov": "SIInfestedMarine StukovInfestedBanshee",
        "Stetmann": "InfestorStetmann LurkerStetmann",
        "Horner": "HHWidowMine",
    }
    cases = [
        (cid, name, name + "Burrowed", *army.TABLE[cid][name])
        for cid, names in burrow.items()
        for name in names.split()
    ]
    cases.extend(
        [
            ("Raynor", "VikingFighter", "VikingAssault", 2, 1, "重甲"),
            ("Horner", "HHReaper", "HHReaperFlying", 1, -1, "轻甲"),
            ("Horner", "HHVikingFighter", "HHVikingAssault", 4, 0, "重甲"),
            ("Horner", "HHRaven", "HHRavenSiegeMode", 2, -1, "轻甲"),
            ("Mengsk", "ThorMengsk", "ThorMengskSieged", 8, 0, "重甲"),
            ("Mengsk", "VikingMengskFighter", "VikingMengskAssault", 4, 0, "重甲"),
            ("Mengsk", "SiegeTankMengsk", "SiegeTankMengskSieged", 6, 0, "重甲"),
        ]
    )
    for cid, name, form, weight, column, tag in cases:
        assert army.TABLE[cid][form] == [weight, column, tag], form
        n = ceil(20 / weight)
        for slot in (0, 1):
            loss = battle.Loss()
            for t, before, after in [
                (522, n, 0),
                (545, 0, n),
                (552, 1, n - 1),
                (565, 0, 0),
            ]:
                units = {name: [(before,), (15,)], form: [(after,), (7,)]}
                if slot:
                    units = {k: v[::-1] for k, v in units.items()}
                troops = army.measure(units, cid, slot, 0)
                assert sum(troops.supply) == (before + after) * weight, (form, t)
                if t == 545:
                    assert troops.supply[column] == n * weight
                f = replace(
                    frame(cid, 0, slot, True),
                    t=t,
                    troops=troops,
                    army_rows=frozenset(units),
                )
                loss.observe("map", f, [{"wave": True, "t": 540}])
                assert bool(loss.until) == (t == 565 and name != "SIInfestedMarine"), (
                    form,
                    t,
                )
    for cid in ARMIES:
        skipped = (
            "DroneBurrowed",
            "DehakaDroneBurrowed",
            "Egg",
            "Larva",
            "LocustMP",
            "HotSSplitterlingMediumBurrowed",
            "BrutaliskCocoonRoachVile",
            "SIInfestedTrooperBurrowed",
            "SIInfestedCivilianBurrowed",
        )
        assert sum(army.measure({k: [(50,)] for k in skipped}, cid, 0, 2).supply) == 0
    print(
        f"{len(cases)} form pairs, both slots, mixed forms, stable supply and real losses OK"
    )


def royal_guard(a):
    from tests071 import row

    for name, cost in {
        "MarauderMengsk": 6,
        "GhostMengsk": 6,
        "SiegeTankMengsk": 9,
        "SiegeTankMengskSieged": 9,
        "ThorMengsk": 12,
        "ThorMengskSieged": 12,
        "VikingMengskFighter": 6,
        "VikingMengskAssault": 6,
        "BattlecruiserMengsk": 15,
    }.items():
        units = {name: [(1,)]}
        assert army.measure(units, "Mengsk", 0, None) is None
        for p in range(4):
            troops = army.measure(units, "Mengsk", 0, p)
            assert sum(troops.supply) == (cost if p == 2 else cost * 2 / 3)
    units = {"TrooperMengsk": [(1,)], "MedivacMengsk": [(2,)], "ThorMengsk": [(0,)]}
    for p in (None, 0, 1, 2, 3):
        assert army.measure(units, "Mengsk", 0, p).supply == (1, 4)

    # 7 台黑色战锤，误将 P2 降成 P0 就会少 28 人口，触发虚假战损。
    def snapshot(slot, t, rooted, walking, markers=1):
        def pair(me, ally=0):
            return (ally, me, 0, 0) if slot else (me, ally, 0, 0)

        raw = b"5-S2-1-7\0Mengsk\0" + bytes(32) + b"5-S2-1-8\0Artanis\0" + bytes(100)
        for key, n in (
            ("ThorMengsk", walking),
            ("ThorMengskSieged", rooted),
            ("TrooperMengsk", 1),
            ("MedivacMengsk", 1),
            ("Pad1", 0),
        ):
            raw += row(key, pair(n, 9), unit=True)
        raw += bytes(100) + row("PlayerCommander", pair(1, 1))
        raw += row("MengskCommander", pair(1)) + row("ArtanisCommander", pair(0, 1))
        raw += row("CommanderPrestigeMengskRoyalGuard", pair(1)) * markers
        f = live.read_frame(raw + row("Pad4") + row("Pad5"), {"5-S2-1-7"}, a.data, t)
        return replace(f, hostile={"enemy": (1, 1)})

    for slot in (0, 1):
        loss = battle.Loss()
        for t, rooted, walking, conflict in [
            (522, 0, 7, False),
            (545, 7, 0, True),
            (550, 7, 0, False),
            (560, 5, 0, False),
        ]:
            f = snapshot(slot, t, rooted, walking, 2 if conflict else 1)
            if conflict:
                assert f.prestige is None and f.troops is None
            else:
                assert f.prestige == 2 and f.troops.supply == (
                    12 * (rooted + walking) + 1,
                    2,
                )
            loss.observe("map", f, [{"wave": True, "t": 540}])
            assert bool(loss.until) == (t == 560)

        known = snapshot(slot, 522, 0, 7)
        missing = snapshot(slot, 552, 7, 0, markers=0)
        assert missing.prestige == 0 and missing.troops.supply == (57, 2)
        tr = resync.Calibration()
        # 不完整的首次身份、队友槽位以及其他指挥官互不影响。
        tr.review(replace(known, lines=None))
        tr.review(replace(known, slot=1 - slot))
        assert tr.review(missing) is missing
        tr.review(known)
        for cid in ARMIES.keys() - {"Mengsk"}:
            other = frame(cid, 0, slot, True)
            assert tr.review(other) is other
        checked = tr.review(missing)
        assert checked.troops is None and checked.prestige == 2
        assert checked.hostile == missing.hostile and checked.lines == missing.lines
        for base in (
            frame("Mengsk", 0, slot, False),
            replace(frame("Mengsk", 0, slot, True), army_rows={"TrooperMengsk"}),
        ):
            assert tr.review(base).troops is base.troops

        start(a)
        try:
            token = a._sync_token
            send(a, known)
            send(a, missing)
            send(a, replace(missing, t=556))
            assert not a._loss.until and a._speech[1] != dialogue.LOSS_TITLE
            assert a._current_prestige_index() == 2 and a._army is None
            send(a, snapshot(slot, 560, 5, 0))
            assert a._loss.until == 572 and a._speech[1] == dialogue.LOSS_TITLE
        finally:
            a._end_game()
        start(a)
        try:
            # 下一局同一槽位开 P0。上一局延迟到达的 P2 帧必须被拒绝。
            a.apply_live(token, known)
            send(a, replace(missing, t=522))
            assert a._current_prestige_index() == 0 and a._army.supply == (57, 2)
            send(a, snapshot(slot, 552, 4, 0, markers=0))
            assert a._loss.until == 564
        finally:
            a._end_game()
    print(
        "Mengsk: nine P2 forms, conflicted and absent prestige, real losses and new game OK"
    )


def incomplete_roster(a):
    from test_fenix import sample

    # 与实战相同，读入双槽原始记录。三项重复曾使 91 人口误报成 37。
    keys = ("Carrier", "FenixClolarionCarrier", "ColossusPurifier")
    normal = sample(a.data)
    bad = sample(a.data, duplicate_units=keys)
    assert bad.troops is None and bad.backups["不朽者"] == 2
    assert "航母" not in bad.backups and normal.backups["航母"] == 5
    loss = battle.Loss()
    empty = army.Army((0, 0), "", "", 0)
    partial = replace(normal, troops=empty, army_rows=normal.army_rows - {"Carrier"})
    wiped = replace(normal, troops=empty)
    for t, f in [(522, normal), (552, bad), (555, partial), (582, wiped)]:
        loss.observe(
            "往日神庙-A",
            replace(f, t=t, hostile={"enemy": (1, 1)}),
            [{"t": 542, "wave": True}],
        )
        assert bool(loss.until) == (t == 582)
    print("Fenix: corrupt, missing and explicitly zero rows distinguished OK")


def ownership(a):
    start(a)
    try:
        me = frame("Fenix", 1, 0, True)
        mine = replace(me, ally="Raynor")
        send(a, mine)
        a.game_time = 552
        bad = replace(frame("Raynor", 3, 1, False), ally="Fenix")
        for wrong in (
            bad,
            replace(mine, slot=1, t=552),
            replace(bad, slot=None, lines=None),
        ):
            a.apply_live(a._sync_token, wrong)
            assert a._live_time == 522 and a._sync_commander_id == "Fenix"
            assert "雷诺" in a.ally_label.cget("text") and not a._loss.until
        # 冲突帧不能抢占同秒的有效样本。
        send(a, replace(frame("Fenix", 1, 0, False), ally="Raynor"))
        assert a._loss.until == 564
        a._hover, a._hover_row, a._hover_cell = True, -2, 7
        choose(a, "Fenix", 2)
        assert not a._hover and a._hover_cell == a._hover_row == -1
        a._hover, a._hover_row, a._hover_cell = True, -2, 7
        choose(a, "Raynor", 3)
        assert not a._hover and a._hover_cell == a._hover_row == -1
        assert a._speech[1] != dialogue.LOSS_TITLE and a._face != "regroup"
        choose(a, "Fenix", 1)
        assert a._face == "regroup" and a._loss.until == 564
    finally:
        a._end_game()
    start(a)
    try:
        send(a, live.Frame(522, None, cid="Fenix", ally="Raynor"))
        send(a, replace(frame("Raynor", 3, 1, True), t=523, ally="Fenix"))
        assert a._current_commander()["id"] == "Raynor" and a._live_owner == (
            "Raynor",
            1,
        )
    finally:
        a._end_game()
    print(
        "Owner conflict, unconfirmed name, corrected same-second sample, hover reset and return OK"
    )


def browsing(a):
    for cid in ("Kerrigan", "Raynor"):
        a.cfg["filter_supply"] = False
        start(a)
        try:
            send(a, frame(cid, 3, 0, True))
            assert a.use_limit.get()
            a.manual_player("commander")
            choose(a, "Dehaka", 1)
            assert not a.use_limit.get() and not a.cfg["filter_supply"]
            assert "我方" not in a.ally_label.cget("text")
            after = frame(cid, 3, 0, False)
            if cid == "Raynor":
                after.ray = raynor.State(8, 2, 90)
            else:
                after.queen = kerrigan.Sample(2, 0, 0, True, True, networks=(0, 1))
            send(a, after)
            assert a._current_commander()["id"] == "Dehaka"
            assert a._speech[1] != dialogue.LOSS_TITLE
            choose(a, cid, 3)
            assert a._speech[1:] == dialogue.alert(cid, "loss")[1:]
            if cid == "Raynor":
                assert raynor.visible(a) == after.ray
            else:
                assert kerrigan.visible(a).worm == "1/2" and a._kerrigan.karax
        finally:
            a._end_game()
    print(
        "Background Kerrigan/Raynor snapshots, late loss, supply preference and ally label OK"
    )


def upgrade_browsing(a):
    """同局浏览不丢本人研究进度。两个指挥官即便升级线同名也不能串撤销。"""
    key = "Horner:attack"
    seen = frozenset({1, 2, 3})

    def select(cid):
        a.commander_var.set(a.data.commander_by_id[cid]["zh"])
        a.commander_combo.event_generate("<<ComboboxSelected>>")
        assert a._manual_identity and a._current_commander()["id"] == cid

    def sample(t, line):
        return replace(frame("Horner", 2, 1, True), t=t, lines={"attack": line})

    for latest in (live.Line(2), live.Line(1, seen=seen), live.Line(1, 2, 20)):
        start(a)
        try:
            send(a, sample(522, live.Line(1, 2, 30)))
            assert a._current_commander()["id"] == "Horner"
            assert a._research[key] == 552
            select("Mengsk")
            send(a, sample(551, latest))
            assert a._current_commander()["id"] == "Mengsk"
            assert not a._bars and not a.track_levels.get("Mengsk:attack")
            select("Horner")
            assert a.track_levels[key] == latest.done
            assert a.in_progress(key) == latest.target
            assert a._research.get(key) == (571 if latest.target else None)
            assert a.track_widgets[0]["mode"].cget("text") == "自动"
            assert "快升好了" not in a._speech[1] and not a._reminders
        finally:
            a._end_game()

    start(a)
    try:
        send(a, sample(522, live.Line(0)))
        a.track_widgets[0]["button"].invoke()
        assert a.track_widgets[0]["mode"].cget("text") == "手动"
        end = a._research[key]
        select("Mengsk")
        assert str(a.undo_btn.cget("state")) == "disabled"
        a.undo()
        assert a.track_levels[key] == 1
        a.track_widgets[0]["button"].invoke()
        send(a, sample(523, live.Line(0)))
        select("Horner")
        assert a._research[key] == end and a.track_levels[key] == 1
        a.undo_btn.invoke()
        assert not a.track_levels[key] and key not in a._research
        assert a.track_levels["Mengsk:attack"] == 1
        a.track_widgets[0]["button"].invoke()
        manual_end = a._research[key]
        select("Mengsk")
        a.cfg["auto_upgrades"] = False
        try:
            send(a, sample(524, live.Line(1)))
            assert key in a._undo and a._research[key] == manual_end
        finally:
            a.cfg["auto_upgrades"] = True
        send(a, sample(525, live.Line(1)))
        assert key not in a._undo and key not in a._research
        a.undo_btn.invoke()
        assert a.track_levels[key] == 1 and not a.track_levels["Mengsk:attack"]
        select("Horner")
        assert str(a.undo_btn.cget("state")) == "disabled"
        assert a.track_widgets[0]["mode"].cget("text") == "自动"
        a.track_widgets[0]["button"].invoke()
        assert key in a._undo
    finally:
        a._end_game()
    assert not a._undo
    print(
        "Upgrade browsing: complete, cancel, retime, independent undo and auto confirm OK"
    )


def population(a):
    """关键帧驱动自动人口。切换页面不续期、手填不被自动恢复覆盖。"""
    from test_stukov import sample

    def select(cid):
        a.commander_var.set(a.data.commander_by_id[cid]["zh"])
        a.commander_combo.event_generate("<<ComboboxSelected>>")
        assert a._current_commander()["id"] == cid

    def check_clear():
        assert not a._army_active and a._army is None and not any(a.supply)
        assert all(float(v.get()) == 0 for _, _, v in a.supply_rows)
        assert "我方" not in a.ally_label.cget("text")
        assert "自动估算 ·" not in a.army_note.cget("text")
        assert not a.use_limit.get()

    def check_auto(ground):
        assert a._army_active and a.use_limit.get()
        assert a.supply == [0, ground, 15]
        assert a.ally_label.cget("text").count("我方") == 1
        assert "自动估算 ·" in a.army_note.cget("text")

    a.cfg["filter_supply"] = False
    a.preferences["sound"].set(False)
    start(a)
    try:
        f = replace(sample(a.data, 3, 1), t=522)
        send(a, f)
        check_auto(39)
        select("Fenix")
        check_clear()
        # 在别的页面收到更新的本人快照。只可恢复新一帧，不可串到当前页。
        newer = replace(sample(a.data, 3, 1, tanks=(2, 1)), t=531)
        send(a, newer)
        check_clear()
        select("Stukov")
        check_auto(33)
        for switch in (False, True):
            a.preferences["auto_army"].set(switch)
            a.apply_prefs()
            if switch:
                check_auto(33)
            else:
                check_clear()
        a._handle_snapshot(engine.GameSnapshot(576), "已连接")
        check_auto(33)
        a._handle_snapshot(engine.GameSnapshot(576.01), "已连接")
        check_clear()
        for invalid in (
            live.Frame(0, None),
            replace(newer, slot=None, lines=None, troops=None),
            replace(newer, troops=None),
        ):
            send(a, replace(f, t=a.game_time + 1))
            check_auto(39)
            send(a, replace(invalid, t=a.game_time + 1))
            check_clear()
            select("Raynor")
            select("Stukov")
            check_clear()
        send(a, replace(f, t=586))
        check_auto(39)
        for (_, _, field), n in zip(a.supply_rows, (1, 8, 4)):
            field.set(str(n))
        a.save_supply()
        send(a, replace(newer, t=588))
        for switch in (False, True):
            a.preferences["auto_army"].set(switch)
            a.apply_prefs()
            assert a._manual_supply and a.supply == [1, 8, 4]
        a._handle_snapshot(engine.GameSnapshot(634), "已连接")
        send(a, live.Frame(635, None))
        assert a._manual_supply and not a._army_active and a._army is None
        assert a.supply == [1, 8, 4] and "我方" not in a.ally_label.cget("text")
    finally:
        a._end_game()
    start(a)
    try:
        assert not a._manual_supply and a._army_sample is None
        assert not any(a.supply)
        # 模拟已框选的人口结果，不启动截屏或 OCR。
        a.manual_army()
        a.zones[1] = ((0, 0, 24, 24), 3.0)
        a.supply[1] = 12
        a.supply_rows[1][2].set("12")
        send(a, f)
        a._handle_snapshot(engine.GameSnapshot(570), "已连接")
        assert a.supply[1] == 12 and a.supply_rows[1][2].get() == "12"
        assert not a._army_active and a._army is None
    finally:
        a._end_game()
    print(
        "Auto army: browse, background update, preferences, expiry, invalid identity, manual and new game OK"
    )


def preview_switching(a):
    choose(a, "Fenix", 1)
    a.enter_demo()
    try:
        tick(a, 1388)
        for cid in ARMIES:
            choose(a, cid, 3)
            assert len(a._bars) == len(a._current_upgrade_tracks()), (cid, a._bars)
            assert a._speech[1:] == dialogue.alert(cid, "loss")[1:], (cid, a._speech)
            owners = {k.split(":")[0] for k in a.track_levels}
            assert cid in owners or not a._current_upgrade_tracks()
        tick(a, 1391)
        choose(a, "Raynor", 2)
        assert a._face == "idle" and "空转" in a._speech[1]
        choose(a, "Kerrigan", 3)
        assert tick(a, 1412)[0] == "red" and a._face == "ascended"
    finally:
        a.toggle_demo()
    print(
        "Single demo: 18 commanders, per-owner upgrade bars and loss lines, no clock restart OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False, auto_commander=True, auto_army=True)
    try:
        boundary()
        army_forms()
        royal_guard(app)
        incomplete_roster(app)
        ownership(app)
        browsing(app)
        upgrade_browsing(app)
        population(app)
        preview_switching(app)
        matrix(app)
    finally:
        app.shutdown()
