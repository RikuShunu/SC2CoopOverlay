"""录像拦截复核。按出兵时刻、阵营和单位标签溯源，全图歼敌始终用游戏累计值。"""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import replace

from act_model import Point, title_of

# 单一兵种击杀区间的矿气记分，非面板造价。用于相对贡献；混合体、列车和固定建筑不参加。
# 不识别的兵种不猜。增加条目需用同名单位的独立计分窗口验证。
VALUES = {
    "Adept":175, "ArbiterMP":450, "Archon":450, "Baneling":65, "Banshee":250,
    "Battlecruiser":700, "BroodLord":500, "Carrier":600, "Colossus":500,
    "Corruptor":250, "CorsairMP":250, "Cyclone":300, "DarkTemplar":250,
    "Devourer":400, "Disruptor":300, "Dragoon":175, "Firebat":125,
    "Ghost":300, "Goliath":200, "Guardian":500, "Hellion":100, "HellionTank":100,
    "HighTemplar":200, "Hydralisk":150, "HydraliskBurrowed":150, "Immortal":350,
    "InfestedAbomination":275, "InfestedAbominationBurrowed":275, "Infestor":250,
    "InfestorBurrowed":250, "Liberator":300, "LiberatorAG":300, "LurkerBurrowed":300,
    "LurkerMP":300, "LurkerMPBurrowed":300, "Marauder":125, "Marine":50, "Medic":125,
    "Medivac":200, "Mutalisk":125, "Observer":100, "Oracle":175, "Overseer":200,
    "Phoenix":250, "Queen":200, "Ravager":100, "Raven":300, "Reaper":50,
    "Reaver":500, "Roach":100, "RoachBurrowed":100, "ScienceVessel":300, "Scout":325,
    "Sentry":150, "SiegeTank":275, "SiegeTankSieged":275, "Stalker":175,
    "SwarmHostBurrowedMP":300, "SwarmHostMP":300, "Tempest":500, "Thor":500,
    "Ultralisk":500, "UltraliskBurrowed":500, "VikingAssault":225, "VikingFighter":225,
    "Viper":300, "VoidRay":400, "Vulture":75, "WarHound":225, "WidowMine":100,
    "WidowMineBurrowed":100, "Wraith":300, "Zealot":100, "Zergling":25, "ZerglingBurrowed":25,
}


def schedule(tables, title, session=None):
    if session and getattr(session, "spawns", ()):
        return session.spawns
    choices = []
    for name, config in tables.schedules.items():
        if title_of(name) == title:
            choices.extend(e.get("base",e["t"]) for e in config["events"]
                           if e.get("wave") and not e.get("window"))
    return tuple(sorted(set(choices)))


def _tag(e):
    return e["m_unitTagIndex"], e["m_unitTagRecycle"]


class Waves:
    """同一时刻多路合并一波。敌方换主、自爆、NPC 抢尾刀均作为归属未知处理。"""
    def __init__(self, title, times, order):
        self.times = tuple(sorted(set(times)))
        self.slots = (5,6) if title == "熔火危机" else (3,4)
        self.order = order
        self.members = {}
        self.groups = defaultdict(list)

    def target(self, time):
        pos = bisect_left(self.times, time)
        nearby = self.times[max(pos-1,0):pos+1]
        if nearby:
            wave = min(nearby, key=lambda t: abs(t-time))
            if abs(time-wave) <= 4:
                return wave

    def observe(self, tick, group):
        if not self.times:
            return
        t = tick / 16
        at = self.target(t)
        births = []
        for e in group:
            n = e["_eventid"]
            if n == 1 and at and e["m_controlPlayerId"] in self.slots:
                value = VALUES.get(e["m_unitTypeName"].decode("ascii", "ignore"))
                if value:
                    births.append((_tag(e), value))
            elif n in (2, 3) and self.members and _tag(e) in self.members:
                member = self.members.pop(_tag(e))
                who = e.get("m_killerPlayerId")
                member[1] = t
                if n == 2 and who in (1, 2):
                    member[2] = self.order.index(who-1)
        # 同帧成组出生，排除野外零星补兵和单个驻军。
        if len(births) >= 2:
            for key, v in births:
                member = [v, None, 2]
                self.members[key] = member
                self.groups[at].append(member)

    def result(self, points):
        verdicts = []
        for at, members in self.groups.items():
            if any(d is None or d-at > 150 for _, d, _ in members):
                continue
            totals = [0,0,0]
            for value, end, index in members:
                totals[index] += value
            a,b,unknown = totals
            # 全部归属不明的价值都给落后方也改变不了胜负时才计一波。
            if abs(a-b) > unknown:
                verdicts.append((at,max(r[1] for r in members),a,b))
        verdicts.sort(key=lambda r:r[1])
        score, i = [0,0], 0
        output = []
        for pt in points:
            while i < len(verdicts) and verdicts[i][1] < pt.t:
                a,b = verdicts[i][2:]
                score[int(b>a)] += 1
                i += 1
            if i:
                pt = Point(pt.t,tuple(replace(s,stops=score[j]) for j,s in enumerate(pt.pair)))
            output.append(pt)
        return tuple(output), tuple(verdicts[:i])
