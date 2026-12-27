"""用录像出生来源核算免费部队。只修正已进入 LostArmy 的分值，不把所有死亡都算钱。"""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import act_buildings
import act_stukov
from act_mengsk import Recoveries
from act_outlaws import Outlaws

# 键为内部单位类型，值为这个计分项所记的矿、气。与实际建造消费可能不同。
SWARM = {"ZerglingMengsk": (25, 0), "HydraliskMengsk": (100, 50),
         "MutaliskMengsk": (100, 100), "UltraliskMengsk": (300, 200)}
LEGION = {"ZeratulSummonZealot": (100, 0), "ZeratulSummonVoidRay": (250, 150),
          "ZeratulDarkArchon": (175, 275)}
EGGS = {"CoopDehakaGlevigEggZergling": (50, 0), "CoopDehakaGlevigEggHydralisk": (100, 50),
        "CoopDehakaGlevigEggRoach": (75, 25)}
RECYCLED = {"ZerglingStetmann": (25, 0), "HydraliskStetmann": (100, 50),
            "CorruptorStetmann": (150, 100), "UltraliskStetmann": (300, 200),
            "InfestorStetmann": (100, 150)}
BANES = {"Baneling", "HotSSplitterlingBig"}
ABOMINATIONS = {"InfestedAbomination","InfestedAbominationBurrowed"}


@dataclass(frozen=True, slots=True)
class Death:
    name: str
    root: str
    parent: str
    ability: str
    cause: str
    switched: bool = False


@lru_cache(maxsize=256)
def _temporary(cid, prestige, d):
    """只认可精确类型或明确的出生链。武器升级、形态切换不改变原始来源。"""
    if d.switched or d.cause != "enemy":
        return None
    root, parent, what = d.root, d.parent, d.ability
    if cid == "Mengsk":
        if root in SWARM:
            return SWARM[root]
    if cid == "Zagara" and root == "Roach" and what == "ZagaraVoidCoopMassRoachDrop":
        return (68, 23)
    if cid == "Raynor" and root == "DuskWing" and what == "BansheeAirstrike":
        return (150, 100)
    if cid == "Swann" and root == "VoidCoopARES" and what == "SpecialDelivery":
        return (200, 100)
    if cid == "Dehaka" and parent == "CoopCasterDehaka" and root in EGGS:
        return EGGS[root]
    if cid == "Stetmann" and root in RECYCLED and what == root+"Respawn":
        return RECYCLED[root]  # 若随后变形，只减免费底胚
    if cid == "Zeratul" and root in LEGION:
        return LEGION[root]  # 临时军团。并非返还或估算实际召唤费。
    if cid == "Alarak" and root == "VoidRayTaldarim" and prestige in (0, 1):
        # P3 的毁灭者可购买，P2 禁用死亡舰队。P1 的计分单位价格减半。
        return (125, 75) if prestige == 1 else (250, 150)


def _banelings(rows, m, g, prestige):
    """在单一统计区间内解算计分爆虫。自爆时只计入一部分，不能拿死亡总数乘单价。"""
    free = paid = forced_free = forced_paid = 0
    for d, n in rows.items():
        if d.root in BANES and not d.switched:
            if d.parent in ABOMINATIONS or (
                    d.parent == "BanelingNest" and d.ability == "ZagaraVoidCoopBanelingSpawnerTrain"):
                free += n
                if d.cause == "enemy":
                    forced_free += n
            else:
                paid += n  # 变形、来源不明都不作为免费
                if d.cause == "enemy":
                    forced_paid += n
        elif d.cause == "enemy" and not d.switched:
            # 已知付费兵必须保留。已扣过的召唤蟑螂不会被这里再次扣除。
            if d.name in ("Zergling", "HotSSwarmling"):
                m -= 23*n
            elif d.name == "QueenCoop":
                m -= 150*n
            elif d.name in ABOMINATIONS:
                # 母体和它爆出的免费爆虫可能在同一计分段内全部死亡。
                body = (135,51) if prestige == 2 else (225,85) if prestige == 3 else (180,68)
                m -= body[0]*n
                g -= body[1]*n
    if not free:
        return 0, False
    if m < 0 or g < 0:
        return 0, True
    # 混有其他兵的战损时只认能对上的强证据，不用零气的跳虫损失凑爆虫。
    if g % 14 or m != g//14*45 or g//14 > free + paid:
        forced = forced_free if forced_free*45 <= m and forced_free*14 <= g else 0
        return forced, forced != free
    included = g//14
    if forced_paid + forced_free > included:
        # 同一帧可能存在自爆与敌人尾刀，不能把事件数硬塞进计分。
        forced_paid = forced_free = 0
    minimum = max(forced_free, included-paid, 0)
    maximum = min(free, included-forced_paid)
    return minimum, minimum != maximum


def adjust(cid, prestige, deaths, minerals, gas):
    """每个计分窗口返回能扣的下界和歧义。矿、气各自封顶，不能从别的区间借分。"""
    if minerals < 0 or gas < 0:
        return 0, True
    if not (minerals or gas) or not deaths:
        return 0, False
    m = v = 0
    uncertain = False
    for d, n in deaths.items():
        pair = _temporary(cid, prestige, d)
        if pair:
            m += pair[0] * n
            v += pair[1] * n
        if d.switched and d.cause == "enemy":
            uncertain = True
    if m > minerals or v > gas:
        return 0, True
    if cid == "Zagara":
        count, unclear = _banelings(deaths, minerals-m, gas-v, prestige)
        m += 45 * count
        v += 14 * count
        uncertain |= unclear
    # 小爆虫、巢穴自爆蝠、猎杀者等通常不计 LostArmy，绝不能按商店价再扣一次。
    return m + v, uncertain


def _text(value):
    if isinstance(value, bytes) and len(value) <= 120:
        return value.decode("ascii", "ignore")
    return ""


class Tracker:
    """跟踪两个玩家的活单位。统计快照按时间边界先结算，再处理同帧死亡。"""
    def __init__(self, players):
        self.players = players
        self.units = {}
        self.parents = {}
        self.losses = (Counter(), Counter())
        self.previous = [None, None]
        self.free = [0, 0]
        self.unclear = [False, False]
        self.buildings = [0, 0]
        self.cheaper = [False, False]
        self.paid = [0, 0]
        self.outlaws = [Outlaws(p) if c == "Tychus" else None for c,p in players]
        self.weapons = [Recoveries(i+1) if cid == "Mengsk" and p in (0, 1, 2) else None
                        for i, (cid, p) in enumerate(players)]

    def group(self, tick, events):
        for ledger in self.weapons:
            if ledger:
                ledger.observe(tick, events, self.units)
        for event in events:
            self.observe(event)

    def observe(self, e):
        kind = e["_eventid"]
        if kind == 5:
            if e.get("m_playerId") in (1, 2):
                i = e["m_playerId"] - 1
                name = _text(e.get("m_upgradeTypeName"))
                if name == act_buildings.BETTY_UPGRADE:
                    self.cheaper[i] = e["m_count"] > 0
                if self.outlaws[i]:
                    self.outlaws[i].upgrade(name, e["m_count"], e["_gameloop"])
            return
        if kind not in (1, 2, 3, 4, 6, 7):
            return
        key = e["m_unitTagIndex"], e["m_unitTagRecycle"]
        t = e["_gameloop"]
        if kind in (1, 6):
            p = e["m_controlPlayerId"]
            if p not in (1, 2):
                return
            name = _text(e["m_unitTypeName"])
            source = (e.get("m_creatorUnitTagIndex"), e.get("m_creatorUnitTagRecycle"))
            origin = self.units.get(source) or self.parents.get(source)
            parent = origin[1] if origin and origin[0] == p and not origin[5] else ""
            ability = _text(e.get("m_creatorAbilityName"))
            self.units[key] = [p, name, name, parent, ability, False, t, kind == 1]
            return
        item = self.units.get(key)
        if item is None:
            return
        p, name, root, parent, ability, changed, born, finished = item
        if kind == 7:
            item[7] = True
        elif kind == 3:
            owner = e["m_controlPlayerId"]
            if owner != p:
                item[0], item[5] = owner, True
        elif kind == 4:
            item[1] = _text(e["m_unitTypeName"])
        elif kind == 2:
            del self.units[key]
            # 死亡事件可能排在子代出生之前。仅保留会产生子代的母体，必须同时匹配复用序号。
            if name in ABOMINATIONS or name == "BanelingNest":
                self.parents[key] = item
            if p not in (1, 2):
                return
            killer = e.get("m_killerPlayerId")
            cause = "enemy" if killer and killer not in (1, 2) else ("self" if killer == p else "other")
            self.losses[p-1][Death(name, root, parent, ability, cause, changed)] += 1
            if finished and not changed and self.outlaws[p-1]:
                self.outlaws[p-1].death(name, t, key, cause)
            if finished and not changed and cause == "enemy":
                i = p-1
                cid, prestige = self.players[i]
                self.buildings[i] += act_buildings.value(cid, prestige, name, root, self.cheaper[i])
                if cid == "Stukov":
                    self.paid[i] += act_stukov.value(name, prestige)

    def settle(self, i, raw, tick=None):
        prev = self.previous[i]
        pending = False
        cid, prestige = self.players[i]
        if cid in ("Tychus", "Stukov"):
            replacement = self.paid[i]
            if self.outlaws[i]:
                delta = (raw[0] - prev[0], raw[1] - prev[1]) if prev else (0, 0)
                odin = sum(n for d,n in self.losses[i].items() if d.root == "TychusOdin"
                           and d.cause == "enemy" and not d.switched)
                replacement, pending = self.outlaws[i].settle(delta, odin, tick)
            self.previous[i] = raw
            self.losses[i].clear()
            excluded = sum(raw) if cid == "Tychus" else sum(raw) - replacement
            return max(0, excluded), pending, replacement
        if prev:
            # 净战损可能因召唤或返还而倒退。保留该局其他指标，异常区间不借用之前的战损。
            if min(*raw, *prev) < 0:
                deducted, uncertain = 0, True
            else:
                deducted, uncertain = adjust(*self.players[i], self.losses[i],
                                             raw[0]-prev[0], raw[1]-prev[1])
            self.free[i] += deducted
            self.unclear[i] |= uncertain
            if self.weapons[i]:
                credit, pending = self.weapons[i].settle(raw[0]-prev[0])
                if credit <= sum(raw) - self.free[i]:
                    self.free[i] += credit
                else:
                    self.unclear[i] = True
        self.previous[i] = raw
        self.losses[i].clear()
        if min(raw) < 0 or sum(raw) < self.free[i]:
            self.unclear[i] = True
            self.free[i] = 0
        return self.free[i], self.unclear[i] or pending, None
