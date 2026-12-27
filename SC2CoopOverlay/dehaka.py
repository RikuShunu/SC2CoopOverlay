"""德哈卡的成长阶段与本波吞食候选。只处理当前帧，不缓存跨局状态。"""

from dataclasses import dataclass

_BAD = object()


def _flag(rows, key, slot):
    # 阶段是瞬时升级。缺行可保留另一条已证实的下限，异常行则不能。
    if key not in rows:
        return None
    row = rows[key]
    if not isinstance(row, (list, tuple)) or len(row) <= slot:
        return _BAD
    cell = row[slot]
    if not isinstance(cell, (list, tuple)) or len(cell) != 3:
        return _BAD
    active, queued, left = cell
    if (
        type(active) is not int
        or active not in (0, 1)
        or type(queued) is not int
        or queued != 0
        or type(left) not in (float, int)
        or left != 0
    ):
        return _BAD
    return active


def growth(data, slot, p, invalid=()) -> tuple[int | None, int | None]:
    """已确认本人的槽位和威望后，分开判读本体与分身的成长下限。"""
    if (
        type(slot) is not int
        or slot not in (0, 1)
        or type(p) is not int
        or p not in (0, 1, 2, 3)
        or not isinstance(data, dict)
        or not isinstance(data.get("unit"), dict)
        or not isinstance(data.get("entry"), dict)
    ):
        return None, None

    def stage(hero):
        second, third = hero + "Stage2", hero + "Stage3"
        if (
            ("unit", hero) in invalid
            or ("entry", second) in invalid
            or ("entry", third) in invalid
        ):
            return None
        # probe 的单位行只有第一项可用于判断在场数量。
        row = data["unit"].get(hero)
        if not isinstance(row, (list, tuple)) or len(row) <= slot:
            return None
        cell = row[slot]
        if (
            not isinstance(cell, (list, tuple))
            or not cell
            or type(cell[0]) is not int
            or cell[0] != 1
        ):
            return None
        a = _flag(data["entry"], second, slot)
        b = _flag(data["entry"], third, slot)
        if a is _BAD or b is _BAD or (a == 0 and b == 1):
            return None
        if b == 1:
            return 3
        if a == 1:
            return 2
        return 1 if a == b == 0 else None

    return stage("DehakaCoop"), stage("DehakaCoopClone") if p == 3 else None


@dataclass(frozen=True)
class Target:
    uid: str
    name: str
    benefit: str
    detail: str
    team: str = ""


# 仅列本波候选表中可确认的目标。先选灵能单位，同类优先易吞食的目标。
# 吞食机制与 P1 对友军的效果见 https://starcraft2coop.com/commanders/dehaka
_PSIONIC = {
    "HighTemplar": "高阶圣堂武士",
    "Sentry": "机械哨兵",
    "Infestor": "感染者",
    "Ghost": "幽灵",
    "DarkTemplar": "黑暗圣堂武士",
    "QueenClassic": "虫巢女王",
    "Raven": "铁鸦",
    "Viper": "飞蛇",
    "Oracle": "先知",
    "ScienceVessel": "科学船",
    "Archon": "执政官",
    "ArbiterMP": "仲裁者",
}
_FLYING_PSIONIC = {
    "QueenClassic",
    "Raven",
    "Viper",
    "Oracle",
    "ScienceVessel",
    "ArbiterMP",
}
_AIR = {
    "Scourge": "爆蚊",
    "Mutalisk": "异龙",
    "VikingFighter": "维京战机",
    "Banshee": "女妖",
    "Wraith": "怨灵战机",
    "Guardian": "守护者",
    "Medivac": "医疗运输机",
    "CorsairMP": "海盗船",
    "Phoenix": "凤凰",
    "Liberator": "解放者",
    "Corruptor": "腐化者",
    "BroodLord": "巢虫领主",
    "Devourer": "吞噬者",
    "Scout": "侦察机",
    "VoidRay": "虚空辉光舰",
    "Carrier": "航母",
    "Tempest": "风暴战舰",
    "Battlecruiser": "战列巡航舰",
}


def prey(units, tier, p) -> Target | None:
    """只看带明确科技等级的候选。没有等级时 pool 会返回所有等级的并集。"""
    if (
        type(p) is not int
        or p not in (0, 1, 2, 3)
        or tier not in ("T1", "T2", "T3", "T4", "T5", "T6", "T7")
        or not units
    ):
        return None
    choices = {u for u in units if isinstance(u, str)}
    for uid, name in _PSIONIC.items():
        if uid not in choices:
            continue
        detail = "自身引爆灵能，技能冷却减半"
        if p == 1:
            # 灵爆只在德哈卡自身触发，空中目标另给附近友军远程射程。
            detail = (
                "附近友军减冷却，远程射程+2"
                if uid in _FLYING_PSIONIC
                else "附近友军仅共享灵能的减冷却效果"
            )
        team = ""
        if p == 1:
            team = "减冷却+射程" if uid in _FLYING_PSIONIC else "友军减冷却"
        return Target(uid, name, "灵能爆发", detail, team)
    for uid, name in _AIR.items():
        if uid in choices:
            if p == 1:
                return Target(uid, name, "射程+2", "附近友军远程武器射程+2")
            return Target(uid, name, "远程攻击", "德哈卡暂时获得远程攻击")
    return None
