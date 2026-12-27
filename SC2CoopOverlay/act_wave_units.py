"""ACT 快照的兵种证据。只处理战场计分，和玩家的实际造价、死亡花费分开。"""

from act_wave_replay import VALUES

# 按单位合并战斗形态。架起、埋地或切换武器不能被当成出兵或死亡。
_FORMS = {
    "BanelingBurrowed": "Baneling", "HellionTank": "Hellion", "HydraliskBurrowed": "Hydralisk",
    "InfestedAbominationBurrowed": "InfestedAbomination", "InfestorBurrowed": "Infestor",
    "LiberatorAG": "Liberator", "LurkerBurrowed": "LurkerMP", "LurkerMPBurrowed": "LurkerMP",
    "RoachBurrowed": "Roach", "SiegeTankSieged": "SiegeTank", "SwarmHostBurrowedMP": "SwarmHostMP",
    "UltraliskBurrowed": "Ultralisk", "VikingAssault": "VikingFighter",
    "WidowMineBurrowed": "WidowMine", "ZerglingBurrowed": "Zergling",
}
# 和录像 VALUES 计分一致的瓦斯分项。仅用于证明目击部队的最低减员，未知兵种忽略。
_GAS = {
    "Adept": 50, "ArbiterMP": 300, "Archon": 275, "Baneling": 15, "Banshee": 100,
    "Battlecruiser": 300, "BroodLord": 250, "Carrier": 250, "Colossus": 200,
    "Corruptor": 100, "CorsairMP": 100, "Cyclone": 150, "DarkTemplar": 125,
    "Devourer": 150, "Disruptor": 150, "Dragoon": 50, "Firebat": 25, "Ghost": 100,
    "Goliath": 50, "Guardian": 250, "Hellion": 0, "HighTemplar": 150, "Hydralisk": 50,
    "Immortal": 100, "InfestedAbomination": 75, "Infestor": 150, "Liberator": 150,
    "LurkerMP": 150, "Marauder": 25, "Marine": 0, "Medic": 50, "Medivac": 100,
    "Mutalisk": 25, "Observer": 75, "Oracle": 75, "Overseer": 50, "Phoenix": 100,
    "Queen": 50, "Ravager": 0, "Raven": 200, "Reaper": 0, "Reaver": 200, "Roach": 25,
    "ScienceVessel": 200, "Scout": 75, "Sentry": 100, "SiegeTank": 125, "Stalker": 50,
    "SwarmHostMP": 100, "Tempest": 200, "Thor": 200, "Ultralisk": 200, "VikingFighter": 75,
    "Viper": 200, "VoidRay": 150, "Vulture": 0, "WarHound": 75, "WidowMine": 25,
    "Wraith": 150, "Zealot": 0, "Zergling": 0,
}

# 仅限按兵种净减少推断的路径。自爆、合体或再次增兵时可能变形的单位不当作击杀证据。
_UNSAFE = {"Baneling", "HighTemplar", "DarkTemplar"}
_MORPH = {"Zergling", "Hydralisk", "Mutalisk", "Roach", "Corruptor"}
HYBRID_MINERALS = 600


def population(counts, support, slot):
    raw = {k: v[0] for k, v in counts.items()}
    raw.update({(s, name): n for s, name, n in support if slot <= s < slot + 2})
    result = {}
    for key, n in raw.items():
        if isinstance(key, tuple):
            side, name = key
            if name.startswith("Hybrid") and name != "HybridNemesis":
                continue
            key = side, _FORMS.get(name, name)
        result[key] = result.get(key, 0) + n
    return result


def increase(before, after):
    return {k: n - before.get(k, 0) for k, n in after.items() if n > before.get(k, 0)}


def price(counts, offset):
    """按槽位、矿气求已知兵种价值，和快照中的进攻槽顺序相同。"""
    result = [0, 0, 0, 0]
    for key, n in counts.items():
        if not isinstance(key, tuple) or key[1] not in _GAS:
            continue
        slot, name = key
        i = 2*(slot - 2 - offset)
        if i in (0, 2):
            result[i] += n*(VALUES[name] - _GAS[name])
            result[i+1] += n*_GAS[name]
    return tuple(result)


def verified_drop(counts, offset):
    """清营时的净减少，未知、自爆或合体都不能作为驻军扣减的依据。"""
    result = list(price(counts, offset))
    for key, n in counts.items():
        if not isinstance(key, tuple):
            return
        slot, name = key
        if name == "HybridNemesis":
            result[2*(slot-2-offset)] += HYBRID_MINERALS*n
        elif name not in _GAS or name in _UNSAFE:
            return
    return tuple(result)


def minimum_losses(added, alive, offset, later):
    # 原来有多少同种驻军都不重要。新增 n 只，当前剩 m 只，最少 n-m 只新增单位已消失。
    # 不使用自爆、合体和再次增兵时可能变形的单位来分配击杀。
    units = {key: max(0, n - alive[key]) for key, n in added.items()
             if key[1] in _GAS and key[1] not in _UNSAFE and not (later and key[1] in _MORPH)}
    return units, price(units, offset)
