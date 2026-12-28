import battle, raynor, kerrigan, swann, fenix
import dehaka, primal_pack
import horner, hh_systems, tychus
import zeratul
import stetmann
import mengsk
import spear as adun
import zagara, vorazun, karax, abathur, alarak, nova, stukov

"""合作任务关键帧适配。只输出玩家槽位核实过的结果，不输出帐号名。"""

import re
from dataclasses import dataclass, field
from probe import records, enemy
import mutation_watch
import army, temple, temple_clock, clearance, nuclear, ascension
import void_clock
import train_clock
import paired_routes
import night_clock
import cradle_clock
import net_clock
import ai_clock as attack_time
import route_script
import difficulty_clock

# P1、P2、P3 专属升级，不接受共享光环、天赋、技能等相似名称。
PRESTIGE = {
    "Raynor": ("Bio", "MechAfterburners", "Air"),
    "Kerrigan": ("Creep", "Abilities", "AssimilationAura"),
    "Artanis": ("CombatAbilities", "PowerField", "OrbitalStrikes"),
    "Swann": ("Drill", "Turrets", "Hercules"),
    "Zagara": ("MaxSupply", "CorruptorsAberrations", "Zagara"),
    "Vorazun": ("EmergencyRecall", "Stasis", "TimeStop"),
    "Karax": ("Structures", "Army", "TopBar"),
    "Abathur": ("Biomass", "DeepTunnel", "UltEvo"),
    "Alarak": ("Mech", "EmpowerMe", "DeathFleet"),
    "Nova": ("Bio", "Airlift", "SuperCloak"),
    "Stukov": ("Mech", "Banshees", "Bunkers"),
    "Fenix": ("SuitSwap", "DataWeb", "Avenger"),
    "Dehaka": ("Devour", "PackLeaders", "Clone"),
    "Horner": ("MagMines", "Starport", "BombingPlatforms"),
    "Tychus": ("SquadAbilities", "LoneWolf", "Odin"),
    "Zeratul": ("VoidSeeker", "ArtifactFragments", "Tornadoes"),
    "Stetmann": ("Stetellites", "Gary", "CombatBuff"),
    "Mengsk": ("Artillery", "RoyalGuard", "Troopers"),
}
PROTOSS = dict(
    ground_attack="ProtossGroundWeapons",
    ground_armor="ProtossGroundArmors",
    shield="ProtossShields",
    air_attack="ProtossAirWeapons",
    air_armor="ProtossAirArmors",
)
ZERG = dict(
    melee_attack="ZergMeleeWeapons",
    missile_attack="ZergMissileWeapons",
    ground_armor="ZergGroundArmors",
    air_attack="ZergFlyerWeapons",
    air_armor="ZergFlyerArmors",
)
TERRAN = dict(
    infantry_attack="TerranInfantryWeapons",
    infantry_armor="TerranInfantryArmors",
    vehicle_attack="TerranVehicleAndShipWeapons",
    vehicle_armor="TerranVehicleAndShipArmors",
)


def prefixes(cid, track):
    tid = track["id"]
    names = list(track["prefixes"])
    if cid in ("Artanis", "Fenix", "Karax", "Vorazun"):
        shared = PROTOSS
    elif cid in ("Raynor", "Nova", "Swann"):
        shared = TERRAN
    elif cid in ("Kerrigan", "Abathur", "Zagara"):
        shared = ZERG
    elif cid == "Alarak":
        shared = {
            "attack": "ProtossGroundWeapons",
            "armor": "ProtossGroundArmors",
            "shield": "ProtossShields",
        }
        if tid in ("attack", "armor"):
            names.append(
                "ProtossAir" + ("Weapons" if tid == "attack" else "Armors") + "Level"
            )
    else:
        shared = {}
    if tid in shared:
        names.append(shared[tid] + "Level")
    return tuple(dict.fromkeys(names))


@dataclass(frozen=True)
class Line:
    done: int
    target: int = 0
    left: float = 0
    # None 供旧测试和外部调用，空集合则表示本帧没有匹配到任何级别。
    seen: frozenset | None = field(default=None, compare=False)
    bad: bool = False
    awaiting: int = 0  # UI 跨帧留存的待核级别，不参与计时或完成判定。


@dataclass
class Frame:
    t: float
    comp: str | None
    hybrids: tuple | None = None
    cid: str = ""
    prestige: int | None = None
    ally: str = ""
    ally_p: int | None = None
    lines: dict | None = None
    troops: army.Army | None = None
    status: str = "本机身份待确认"
    hostile: dict | None = None
    backups: dict | None = None
    ray: raynor.State | None = None
    queen: kerrigan.Sample | None = None
    spear: adun.Sample | None = None
    workshop: swann.Reading | None = None
    brood: zagara.Sample | None = None
    eclipse: vorazun.Sample | None = None
    forge: karax.Sample | None = None
    evolutions: abathur.Roster | None = None
    highlord: alarak.Sample | None = None
    ghost: nova.Sample | None = None
    admiral: stukov.Sample | None = None
    contacts: tuple | None = None  # 未核实和已核实无目标要分开
    temple_signal: temple_clock.Pattern | None = None
    chain: ascension.Sample | None = None
    slot: int | None = None
    suits: fenix.Sample | None = None
    army_rows: frozenset[str] | None = None
    growth: tuple[int | None, int | None] | None = None
    pack: primal_pack.Sample | None = None
    couple: horner.Sample | None = None
    squadron: hh_systems.Sample | None = None
    outlaws: tychus.Sample | None = None
    molten_hostile: dict | None = None
    molten_contacts: tuple | None = None
    prophecy: zeratul.Sample | None = None
    lab: stetmann.Sample | None = None
    empire: mengsk.Sample | None = None
    factors: mutation_watch.Sample | None = None
    act: object | None = None
    thrash: void_clock.Sample | None = None
    train_signal: train_clock.Sample | None = None
    paired: paired_routes.Reading | None = None
    night: night_clock.Sample | None = None
    cradle: cradle_clock.Sample | None = None
    purifier: net_clock.Sample | None = None
    ai_clock: attack_time.Sample | None = None
    clock_conflict: bool = False
    difficulty: difficulty_clock.Sample | None = None


def identities(blob, handles, known, verified=None):
    # 只看开局玩家表，不把脚本中出现的指挥官名或重复帐号当成玩家。
    head = blob[:65536]
    players = {}
    matches = list(re.finditer(rb"(?<!\d)\d+-S2-\d+-\d+(?!\d)", head))
    ids = re.compile(
        rb"(?<![a-zA-Z])("
        + b"|".join(re.escape(c.encode()) for c in known)
        + rb")(?![a-zA-Z])"
    )
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(head)
        choices = set(ids.findall(head[m.end() : min(end, m.end() + 160)]))
        if len(choices) > 1:
            return None
        if choices:
            name = choices.pop().decode()
            h = m[0].decode()
            if players.setdefault(h, name) != name:
                return None
    local = handles & players.keys()
    if len(local) != 1 or len(players) != 2:
        return None
    me = local.pop()
    if verified is not None:
        verified.extend((me, next(k for k in players if k != me)))
    return players[me], next(v for k, v in players.items() if k != me)


def get_slot(entries, cid):
    vals = entries.get(cid + "Commander", ())
    found = [i for i, v in enumerate(vals) if v[0]]
    if len(found) == 1 and found[0] < 2 and vals[found[0]][0] == 1:
        return found[0]


def get_prestige(entries, cid, slot, invalid=()):
    base = "CommanderPrestige" + cid
    candidates = PRESTIGE.get(cid, ())
    # 冲突条目会被 records 移走。不能因此把任一方误判成 P0。
    # 只检查威望本身，诺娃的首建筑等附属标记另行处理。
    if any(("entry", base + suffix) in invalid for suffix in candidates if suffix):
        return
    active = {
        n[len(base) :]
        for n, row in entries.items()
        if n.startswith(base) and row[slot][0] and not n.endswith("Shared")
    }
    found = [i for i, n in enumerate(candidates, 1) if n and n in active]
    if len(found) == 1:
        return found[0]
    # 不完整的威望表不能用“没命中”猜原版。
    if not active and len(candidates) == 3 and all(candidates):
        return 0


def line(entries, slot, cid, track, invalid=()):
    names = prefixes(cid, track)
    if not names or slot not in (0, 1):
        return None
    done = 0
    pending = {}
    seen = set()
    bad = False
    for lvl in range(1, track["max_level"] + 1):
        # 同级可能同时存在普通、天赋和威望别名。空闲别名不能遮住研究。
        # 已完成和研究中互斥，倒计时相异也不能按前缀顺序择一。
        active = set()
        present = broken = False
        for prefix in names:
            name = prefix + str(lvl)
            if ("entry", name) in invalid:
                # 去重时删掉的冲突行不能再被当成「没有研究」。
                broken = True
                continue
            row = entries.get(name)
            if row is None:
                continue
            present = True
            if len(row) <= slot or len(row[slot]) != 3:
                broken = True
                continue
            count, queued, left = row[slot]
            if (
                count not in (0, 1)
                or queued not in (0, 1)
                or (count and queued)
                or (queued and not 0 < left <= 600)
                or (not queued and left != 0)
            ):
                broken = True
                continue
            if count or queued:
                active.add(left)
        if broken or len(active) > 1:
            bad = True
            continue
        if present:
            seen.add(lvl)
        if active:
            left = active.pop()
            if left:
                pending[lvl] = left
            else:
                done = max(done, lvl)
    # 二级行缺失时，三级研究本身仍有独立的倒计时。不得倒推出二级已经完成。
    target = min((n for n in pending if n > done), default=0)
    return Line(done, target, pending.get(target, 0), frozenset(seen), bad)


def route_hint(frame):
    """无关卡读数返回空串。跨时刻或冲突的关卡证据返回 None，不送入任何时钟。"""
    paired = getattr(frame, "paired", None)
    signals = (
        (void_clock.MAP, getattr(frame, "thrash", None)),
        (ascension.MAP, frame.chain),
        (train_clock.MAP, getattr(frame, "train_signal", None)),
        (cradle_clock.MAP, getattr(frame, "cradle", None)),
        (net_clock.MAP, getattr(frame, "purifier", None)),
        (night_clock.MAP, getattr(frame, "night", None)),
        (getattr(paired, "name", ""), paired),
        (getattr(frame.temple_signal, "branch", ""), frame.temple_signal),
    )
    match = ""
    for name, data in signals:
        if data is not None:
            if match or not name or getattr(data, "t", frame.t) != frame.t:
                return None
            match = name
    return match


def read_frame(blob, handles, tables, seconds, *, act=False):
    if route_script.clock_status(blob, seconds) is False:
        # 文件槽可能在换局或复制期间被另一帧替换。拒绝整帧，避免借混合体再次误判。
        return Frame(seconds, None, clock_conflict=True)
    frame = Frame(seconds, enemy(blob, tables.comps))
    frame.temple_signal = temple_clock.pattern(blob)
    frame.ai_clock = attack_time.sample(blob, seconds)
    frame.difficulty = difficulty_clock.sample(blob, seconds)
    frame.thrash = void_clock.sample(blob, seconds, frame.ai_clock)
    frame.train_signal = train_clock.sample(blob, seconds)
    frame.paired = paired_routes.sample(blob, seconds)
    frame.night = night_clock.night_sample(blob)
    frame.cradle = cradle_clock.sample(blob, seconds)
    frame.purifier = net_clock.sample(blob, seconds)
    frame.chain = ascension.sample(blob, seconds)
    verified = [] if act else None
    pair = (identities(blob, handles, tables.commander_by_id, verified)
            if act else identities(blob, handles, tables.commander_by_id))
    invalid = set()
    extra_units = {}
    data = records(blob, invalid=invalid, extra_units=extra_units)
    if data["unit"]:
        frame.factors = mutation_watch.read(blob, data, invalid)
        frame.hybrids = temple.sample(data["created"])
        frame.hostile = clearance.sample(data, tables.comps, invalid)
        # 熔火危机的进攻波归第五、六槽。沿用同一组已核实的战斗兵种。
        frame.molten_hostile = {
            (slot + 2, name): extra_units[name][slot - 2]
            for slot, name in frame.hostile if name in extra_units
        }
    if not pair:
        return frame
    frame.cid, frame.ally = pair
    entries = data["entry"]
    me, ally = (get_slot(entries, c) for c in pair)
    if set((me, ally)) != {0, 1} or [r[0] for r in entries.get("PlayerCommander", ())][
        :2
    ] != [1, 1]:
        frame.status = "槽位未确认 · 手动"
        return frame
    frame.slot = me
    frame.contacts = nuclear.sample(data, invalid)
    # 核弹独立于进攻波。此图第三、四槽也可能备弹，仍须同槽才算。
    frame.molten_contacts = nuclear.sample(data, invalid, extra_units=extra_units)
    frame.prestige = get_prestige(entries, frame.cid, me, invalid)
    frame.ally_p = get_prestige(entries, frame.ally, ally, invalid)
    if frame.cid == "Stukov":
        frame.admiral = stukov.measure(blob, data, me, frame.prestige, invalid)
    if frame.cid == "Nova":
        frame.ghost = nova.measure(
            blob, entries, me, frame.prestige, invalid, units=data["unit"], seconds=seconds
        )
    frame.lines = {}
    for track in tables.upgrade_rules[frame.cid]["tracks"]:
        state = line(entries, me, frame.cid, track, invalid)
        if state is not None:
            frame.lines[track["id"]] = state
    if frame.cid == "Raynor":
        frame.ray = raynor.measure(blob, data["unit"], me)
    if frame.cid == "Kerrigan":
        frame.queen = kerrigan.measure(data, me, blob)
    if frame.cid == "Artanis":
        frame.spear = adun.measure(blob, data, me, frame.prestige, invalid)
    if frame.cid == "Karax":
        frame.forge = karax.measure(blob, data, me, frame.prestige, seconds, invalid)
    if frame.cid == "Abathur":
        frame.evolutions = abathur.measure(data["unit"], me, frame.prestige, invalid)
    if frame.cid == "Alarak":
        frame.highlord = alarak.measure(blob, data, me, frame.prestige, frame.ally, invalid)
    if frame.cid == "Vorazun":
        frame.eclipse = vorazun.measure(blob, data, me, frame.prestige, frame.ally, frame.ally_p, invalid)
    if frame.cid == "Swann":
        frame.workshop = swann.measure(data, me)
    if frame.cid == "Tychus" and frame.prestige in (0, 1, 2, 3):
        frame.outlaws = tychus.measure(blob, data, me, frame.prestige, invalid)
    if frame.cid == "Zeratul" and frame.prestige in (0, 1, 2, 3):
        frame.prophecy = zeratul.measure(blob, data, me, frame.prestige, invalid)
    if frame.cid == "Stetmann" and frame.prestige in (0, 1, 2, 3):
        frame.lab = stetmann.measure(blob, data, me, frame.prestige, invalid)
    if frame.cid == "Mengsk" and frame.prestige in (0, 1, 2, 3):
        frame.empire = mengsk.measure(blob, data, me, frame.prestige, invalid)
    if frame.cid == "Horner" and frame.prestige in (0, 1, 2, 3):
        frame.couple = horner.measure({**data, "blob": blob}, me, frame.prestige, invalid)
        frame.squadron = hh_systems.measure(blob, data, me, frame.prestige, invalid)
    if frame.cid == "Dehaka" and frame.prestige in (0, 1, 2, 3):
        frame.growth = dehaka.growth(data, me, frame.prestige, invalid)
        if frame.prestige == 2:
            frame.pack = primal_pack.measure(blob, data, me, frame.prestige, invalid)
    if frame.cid == "Fenix":
        frame.backups = battle.reserves(data["unit"], me)
        frame.suits = fenix.measure(blob, data, me, frame.prestige, invalid)
    # 记录冲突时 probe 会删掉该兵种。不能把“数量未知”当成该兵种已全灭。
    roster = army.TABLE.get(frame.cid, {})
    if not any(("unit", key) in invalid for key in roster) and (
        frame.cid != "Stukov" or frame.admiral
    ):
        frame.troops = army.measure(data["unit"], frame.cid, me, frame.prestige)
        frame.army_rows = frozenset(roster.keys() & data["unit"].keys())
    if frame.cid == "Zagara":
        frame.brood = zagara.measure(blob, data, me, frame.prestige, frame.troops)
    frame.status = "已核对本机 · %d 条升级线" % len(frame.lines)
    if act:
        import act_live
        frame.act = act_live.decode(blob, frame, data["created"], verified, data, extra_units, invalid)
    return frame


def finish(t, state, prev):
    """left 是基础研究量。用两帧的差分补偿加速，校时不能跨级或跨局。"""
    speed = 1
    if prev and prev[1].target == state.target and 0 < t - prev[0] <= 90:
        rate = (prev[1].left - state.left) / (t - prev[0])
        if 0.5 <= rate <= 3:
            speed = rate
    return t + state.left / speed
