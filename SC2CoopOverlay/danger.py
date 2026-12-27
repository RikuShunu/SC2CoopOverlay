"""Transparent triage rules for possible enemies. Scores are priorities, not probabilities."""

from dataclasses import dataclass

PROFILES = ["按人口判断", "通用混编", "脆皮地面", "重装地面", "密集空军", "重型空军"]
# base priority, applicable targets, mechanic, actionable response
RULES = {
    "DarkTemplar": (9, "G", "隐形", "侦测跟前排，先集火隐刀"),
    "LurkerMP": (10, "G", "埋地", "带反隐，从侧面绕过刺线"),
    "Banshee": (8, "G", "隐形", "反隐跟上，后排别落单"),
    "ArbiterMP": (9, "GA", "隐形", "带反隐，优先击落仲裁者"),
    "Ghost": (7, "GA", "隐形", "带反隐，分散施法单位"),
    "Wraith": (7, "GA", "隐形", "让反隐覆盖对空部队"),
    "Infestor": (8, "GA", "控制", "分队接战，先杀感染者"),
    "SwarmHostMP": (7, "G", "埋地", "绕过蝗虫，反隐找本体"),
    "HighTemplar": (9, "GA", "范围", "分两队拉开，躲开风暴"),
    "Disruptor": (10, "G", "范围", "横向散开，躲净化新星"),
    "SiegeTank": (9, "G", "范围", "先引坦克架起，再绕侧翼"),
    "Reaver": (10, "G", "范围", "散开前排，优先杀掠夺者"),
    "Colossus": (9, "G", "范围", "别挤在坡口，先杀巨像"),
    "Baneling": (10, "G", "范围", "拉开脆兵，前排单独引爆"),
    "Ravager": (7, "GA", "范围", "别停在胆汁落点"),
    "Hellion": (6, "G", "范围", "轻甲分散，别排成长线"),
    "HellionTank": (7, "G", "范围", "远程拉开，别让恶蝠贴近"),
    "Firebat": (6, "G", "范围", "前排挡住，轻甲保持距离"),
    "Viper": (10, "GA", "控制", "空军分散，优先点掉飞蛇"),
    "Scourge": (10, "A", "自爆", "分开空军，先拦截爆蚊"),
    "Liberator": (8, "GA", "范围", "空军散开，地面绕开炮圈"),
    "Thor": (8, "GA", "对空", "轻型空军保持间距"),
    "Raven": (8, "GA", "范围", "被锁定的单位单独拉走"),
    "Battlecruiser": (8, "GA", "重火力", "注意大和炮，残血主力后撤"),
    "Carrier": (8, "GA", "空军", "集火航母本体，别追小飞机"),
    "BroodLord": (9, "G", "空军", "绕过巢虫，优先击落巢虫领主"),
    "Tempest": (8, "GA", "射程", "贴近风暴战舰，别原地消耗"),
    "Marauder": (6, "G", "重甲克制", "用轻甲挡住劫掠者，重甲后撤"),
    "Immortal": (7, "G", "重甲克制", "重甲别硬顶，先集火不朽者"),
    "VikingFighter": (7, "A", "对空", "让地面对空掩护重型空军"),
    "Corruptor": (7, "A", "对空", "保护大型空中单位"),
    "Devourer": (9, "A", "范围", "空军拉开，先点吞噬者"),
    "Phoenix": (7, "GA", "控制", "保护可被抬起的后排"),
    "Archon": (8, "GA", "范围", "不要抱团贴近执政官"),
    "Ultralisk": (8, "G", "范围", "前排挡路，远程后撤"),
    "Zergling": (3, "G", "包围", "堵住路口，别让跳虫包围"),
    "Mutalisk": (5, "GA", "空军", "留好对空，护住后排"),
    "ScienceVessel": (9, "GA", "支援", "先打科学船，生物部队分散"),
}


@dataclass(frozen=True)
class Risk:
    profile: str
    level: str
    targets: tuple
    advice: str
    reasons: str
    detection: bool
    warning: str = ""
    spread: bool = False

    def short(self):
        names = {
            "黑暗圣堂武士": "隐刀",
            "高阶圣堂武士": "高阶圣堂",
            "战列巡航舰": "战巡",
            "攻城坦克": "坦克",
            "歌利亚武装机器人": "歌利亚",
        }
        return (
            ("留意 " + "、".join(names.get(x, x) for x in self.targets))
            if self.targets
            else ""
        )


def profile(cid, pop, override, prestige):
    if override in PROFILES[1:]:
        return override
    if not sum(pop):
        return "通用混编"
    if pop[-1] > 0.60 * sum(pop):
        return "密集空军"
    if sum(pop[:-1]) <= 0.60 * sum(pop):
        return "通用混编"
    if (
        cid in ("Raynor", "Stukov")
        and pop[0] > 0.55 * sum(pop)
        and not (cid == "Raynor" and prestige == 1)
    ):
        return "脆皮地面"
    if cid in ("Kerrigan", "Stetmann") and pop[1] > 0.55 * sum(pop):
        return "脆皮地面"
    if cid == "Zagara":
        return "脆皮地面"
    return "地面主力"


def evaluate(
    stats, cid, pop, override, prestige, units, ev, hidden, all_cloak, army=None
):
    """候选单位 → 筛除打不到主力的兵种 → 按脆弱性加分 → 取前两名。无概率或伤害承诺。"""
    style = profile(cid, pop, override, prestige)
    matched = army and army.style and override == PROFILES[0]
    if matched:
        style = army.style
    air = "空军" in style
    side = "GA" if style == "通用混编" else "A" if air else "G"
    # 分开显示反隐和普通威胁，混合体只供神庙分线使用。
    ids = {n for n in units if not n.lower().startswith("hybrid")}
    priority_units = {
        "SiegeTank",
        "Thor",
        "Raven",
        "ScienceVessel",
        "Viper",
        "Infestor",
        "HighTemplar",
        "Reaver",
    }
    buried = {"LurkerMP", "SwarmHostMP"}
    hidden = set(hidden) - {"Infestor", "WidowMine"}
    warning = (
        "全隐"
        if all_cloak
        else "隐形+埋地"
        if hidden - buried and hidden & buried
        else "埋地"
        if hidden & buried
        else "隐形"
        if hidden
        else ""
    )
    if "Ghost" in ids:
        # 有幽灵时仍须区分全隐突变和普通隐形。防核不能覆盖全队反隐需求。
        warning = "全隐·幽灵防核" if all_cloak else "隐形·防核"
        if hidden & buried:
            warning += "/埋地"
    scored = []
    for name in ids:
        if name not in RULES or (name in hidden and name not in priority_units):
            continue
        score, targets, kind, tip = RULES[name]
        if not set(side) & set(targets):
            continue
        if name == "Thor" and not air:
            tip = "拉开前排，集中火力打雷神"
        if name == "Banshee" and ev and ev["t"] < 720:
            score = 5
            kind = "空军"
            tip = "保护后排，优先击落女妖"
        if style == "脆皮地面" and kind in ("范围", "埋地"):
            score += 5
        if air and name in (
            "Viper",
            "Scourge",
            "Devourer",
            "Liberator",
            "Corruptor",
            "VikingFighter",
        ):
            score += 4
        if style == "重装地面" and name in ("Immortal", "SiegeTank", "Marauder"):
            score += {"Immortal": 9, "SiegeTank": 6, "Marauder": 5}[name]
            kind = "克制地面重甲"
            if matched and army.main == "龙骑士":
                tip = {
                    "Immortal": "龙骑后撤，狂热者贴住不朽者",
                    "SiegeTank": "龙骑散开，狂热者绕侧切坦克",
                    "Marauder": "龙骑别顶前排，先集火劫掠者",
                }[name]
        if style == "脆皮地面" and name in (
            "Hellion",
            "HellionTank",
            "Firebat",
            "Baneling",
        ):
            score += 4
        if style == "重型空军" and name == "VikingFighter":
            score += 4
        if style == "重型空军" and name in (
            "Battlecruiser",
            "Corruptor",
            "VikingFighter",
        ):
            score += 5
        if style == "密集空军" and name == "Thor":
            score += 5
        if name in hidden:
            score += 2
        if name == "Viper" and side == "G":
            tip = "前后排拉开，留意绑架和蔽目毒云"
        if name == "Thor" and side == "G":
            tip = "拉走残血前排，避免逐个损失"
        scored.append((-score, name, kind, tip))
    scored.sort(key=lambda x: (x[1] not in priority_units, x[0], x[1]))
    detector = bool(hidden or all_cloak)
    names = tuple(stats[i[1]][0] for i in scored[:2])
    priority = max((-x[0] for x in scored), default=0)
    level = (
        "极高"
        if priority >= 13
        else "高"
        if priority >= 9 or detector
        else "注意"
        if priority
        else "待判定"
        if not units
        else "常规"
    )
    tip = (
        scored[0][3]
        if scored
        else ("先确认敌方编队与波次" if not units else "保持阵型，留意额外守军")
    )
    if (
        matched
        and army.main == "龙骑士"
        and any(v[1] == "Immortal" for v in scored[:2])
    ):
        tip = "龙骑后撤，狂热者贴住不朽者"
    if "Ghost" in ids:
        tip = "幽灵可能潜入，基地留反隐防核弹"
    if detector and "反隐" not in tip and "侦测" not in tip:
        tip = "带反隐，" + tip
    return Risk(
        army.label if matched else style,
        level,
        names,
        tip,
        " / ".join(dict.fromkeys(x[2] for x in scored[:3])),
        detector,
        warning,
        # 直接按单位机制判定。即使坦克在战术卡上标为克制重甲，也保留溅射提醒。
        any(RULES[u][2] in {"范围", "自爆", "控制"} for _, u, _, _ in scored),
    )
