"""按白名单折算已在场的战斗人口。未知兵种不猜。"""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TABLE = json.loads((Path(__file__).parent / "data/army.json").read_text("utf8"))
# 需结合指挥官区分共用的兵种标识。显示名称不参与人口计算。
COMMANDER_LABELS = {
    ("Karax", "ZealotPurifier"): "警戒者",
    ("Fenix", "ZealotPurifier"): "军团士兵",
    ("Zagara", "ZagaraCorruptor"): "腐化者",
    ("Zagara", "Corruptor"): "腐化者",
    ("Zagara", "InfestedAbomination"): "畸变体",
}
# 只合并已在 army.json 白名单内的单位。空地和护甲分类仍取当前形态。
FORMS = {
    "SiegeTankSieged": "SiegeTank",
    "VikingAssault": "VikingFighter",
    "HHReaperFlying": "HHReaper",
    "HHVikingAssault": "HHVikingFighter",
    "HHRavenSiegeMode": "HHRaven",
    "ThorMengskSieged": "ThorMengsk",
    "SiegeTankMengskSieged": "SiegeTankMengsk",
    "VikingMengskAssault": "VikingMengskFighter",
    "StukovInfestedSiegeTankUprooted": "StukovInfestedSiegeTank",
}
# P2 只增加这六种皇家卫队的人口。医疗运输机、冲锋队等沿用基础消耗。
MENGSK_P2 = {
    "MarauderMengsk": 6,
    "GhostMengsk": 6,
    "SiegeTankMengsk": 9,
    "ThorMengsk": 12,
    "VikingMengskFighter": 6,
    "BattlecruiserMengsk": 15,
}
LABELS = {
    "Brutalisk": "莽兽",
    "Roach": "蟑螂",
    "RavagerAbathur": "破坏者",
    "SwarmHost": "虫群宿主",
    "Queen": "虫后",
    "QueenCoop": "虫后",
    "HotSRaptor": "跳虫",
    "Zergling": "跳虫",
    "Hydralisk": "刺蛇",
    "HydraliskLurker": "刺蛇",
    "Ultralisk": "雷兽",
    "HotSTorrasque": "雷兽",
    "DehakaZerglingLevel2": "原始跳虫",
    "DehakaRavasaur": "掠食龙",
    "DehakaRoachLevel2": "原始蟑螂",
    "DehakaRoachLevel3": "原始点火虫",
    "DehakaHydraliskLevel2": "原始刺蛇",
    "ImpalerDehaka": "穿刺者",
    "DehakaSwarmHost": "原始宿主",
    "DehakaPrimalSwarmHost": "掘地虫宿主",
    "DehakaUltraliskLevel2": "原始雷兽",
    "DehakaUltraliskLevel3": "暴龙兽",
    "StukovInfestedDiamondBack": "被感染的响尾蛇战车",
    "StukovInfestedSiegeTank": "被感染的攻城坦克",
    "StukovInfestedBanshee": "被感染的女妖",
    "SIInfestedMarine": "被感染的陆战队员",
    "SILiberator": "被感染的解放者",
    "PhoenixPurifier": "幻影战机",
    "SentryPurifier": "激励者",
    "Dragoon": "龙骑士",
    "ZealotAiur": "狂热者",
    "Zealot": "狂热者",
    "Immortal": "不朽者",
    "ImmortalAiur": "不朽者",
    "Tempest": "风暴战舰",
    "PhoenixAiur": "凤凰",
    "ZerglingStetmann": "机械跳虫",
    "HydraliskStetmann": "机械刺蛇",
    "InfestorStetmann": "机械感染者",
    "CorruptorStetmann": "机械腐化者",
    "Marine": "陆战队员",
    "Marine_BlackOps": "精英陆战队员",
    "SiegeTank": "攻城坦克",
    "VikingFighter": "维京战机",
    "Battlecruiser": "战列巡航舰",
    "Carrier": "航母",
    "CarrierAiur": "航母",
    "Mutalisk": "异龙",
    "RoachVile": "蟑螂",
    "Goliath": "歌利亚武装机器人",
    "HHReaper": "收割者",
    "HHVikingFighter": "德摩斯维京战机",
    "HHRaven": "忒伊亚铁鸦",
    "StalkerShakuras": "追猎者",
    "DarkTemplarShakuras": "黑暗圣堂武士",
    "CorsairMP": "海盗船",
    "Oracle": "先知",
    "Stalker": "追猎者",
    "HotSSwarmling": "跳虫",
    "Supplicant": "死徒",
    "TrooperMengsk": "帝国冲锋队",
    "ThorMengsk": "黑色战锤",
    "VikingMengskFighter": "天空之怒",
    "SiegeTankMengsk": "冲击分队",
    "MarauderMengsk": "壁垒卫士",
    "GhostMengsk": "元首鬼影",
}


@dataclass(frozen=True)
class Army:
    supply: tuple
    main: str
    style: str
    fraction: float

    @property
    def label(self):
        if not self.style:
            return "混编"
        label = {
            "重装地面": "地面重甲",
            "脆皮地面": "地面轻甲",
            "重型空军": "空军重甲",
            "密集空军": "空军轻甲",
        }[self.style]
        return " ".join(filter(None, [self.main, label])) + f" {self.fraction:.0%}"


def measure(units, cid, slot, prestige=None):
    if not units or cid not in TABLE:
        return None
    supply = [0.0] * (
        3 if cid in ("Kerrigan", "Stetmann", "Nova", "Raynor", "Stukov") else 2
    )
    groups = Counter()
    kinds = Counter()
    for name, (weight, col, tag) in TABLE[cid].items():
        if name not in units:
            continue
        count = units[name][slot][0]
        if not count:
            continue
        base = FORMS.get(name, name.removesuffix("Burrowed"))
        if cid == "Mengsk" and base in MENGSK_P2:
            if prestige not in (0, 1, 2, 3):
                # 未确认时不能按 P0 低估上一帧 P2 的卫队，留待下一帧。
                return None
            if prestige == 2:
                weight = MENGSK_P2[base]
        pop = count * weight
        supply[col] += pop
        groups[(col == -1, tag)] += pop
        kinds[(base, col == -1, tag)] += pop
    total = sum(supply)
    if total > 200:
        return None
    if not total:
        return Army(tuple(supply), "", "", 0)
    (air, tag), count = groups.most_common(1)[0]
    ratio = count / total
    style = ""
    if ratio >= 0.55 and tag in ("轻甲", "重甲"):
        style = {
            ("重甲", False): "重装地面",
            ("轻甲", False): "脆皮地面",
            ("重甲", True): "重型空军",
            ("轻甲", True): "密集空军",
        }[tag, air]
    (name, flying, armor), value = kinds.most_common(1)[0]
    main = (
        COMMANDER_LABELS.get((cid, name), LABELS.get(name, ""))
        if value >= 0.45 * total and (flying, armor) == (air, tag)
        else ""
    )
    return Army(tuple(supply), main, style, ratio)
