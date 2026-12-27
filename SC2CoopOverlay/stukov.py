"""斯托科夫。只接受本人在场数，供弹是可持续火力估算，和实际弹仓分开。"""

from dataclasses import dataclass, replace
from math import ceil, isfinite

from probe import cooldown

STALE = 45
TANK = "StukovInfestedSiegeTank"
BANSHEE = "StukovInfestedBanshee"
BUNKER = "SIInfestedBunker"
FLEET = (
    ("snake", "响尾蛇战车", ("StukovInfestedDiamondBack",)),
    ("tank", "攻城坦克", (TANK, TANK + "Uprooted")),
    ("liberator", "解放者", ("SILiberator",)),
    ("banshee", "女妖", (BANSHEE, BANSHEE + "Burrowed")),
)
# 每组从左至右。逻辑与悬停共用同一顺序。
TECH = (
    (
        ("SIDiamondbackSnailTrail", "腐蚀黏液"),
        ("SIDiamondbackImprovedEnsnare", "浸水培育"),
    ),
    (
        ("InfestedSiegeTankAmmo", "自行裂生"),
        ("InfestedSiegeTankArmoredDamage", "酸性酶"),
    ),
    (
        ("SILiberatorImprovedAoeAttack", "病毒播洒"),
        ("LiberatorInfestedBecomeSwarm", "云状散化"),
    ),
    (
        ("StukovInfestedBansheeBurrowRegeneration", "快速潜伏"),
        ("StukovInfestedBansheeInfestedLife", "支撑性机械外骨骼"),
    ),
    (("SIBunkerArmor", "钙化装甲"), ("SIBunkerLifeRegen", "再生型钢板")),
    (
        ("StukovInfestedInfestedCivilianLeapAttack", "厌氧强化"),
        ("StukovInfestedCivilianSpawnBroodlingOnDeath", "巢虫育生"),
    ),
    (("SIMarineTrooperRange", "视网增强"), ("SIMarinePlaguedMunitions", "染疫弹药")),
    tuple(
        (f"SIBarracksTrainInfestedCivilianLevel{i + 1}", f"{i}级感染")
        for i in range(1, 4)
    ),
)
UNKNOWN = tuple("?" * len(g) for g in TECH)


@dataclass(frozen=True)
class Sample:
    p: int
    mech: tuple = (None,) * 4
    root: int | None = None
    walk: int | None = None
    sieged: int | None = None
    buried: int | None = None
    tech: tuple = UNKNOWN
    period: int | None = None
    mastery: int | None = None
    magazine: int | None = None
    spawn: float | None = None

    @property
    def tanks(self):
        return self.mech[1]

    @property
    def bunkers(self):
        return None if None in (self.root, self.walk) else self.root + self.walk

    @property
    def capacity(self):
        return None if self.p != 2 or self.mech[3] is None else self.mech[3] * 16

    @property
    def regen(self):
        if self.tech[1][0] == "?":
            return None
        if self.tech[1][0] != "1":
            return 0
        return 6 if self.p == 1 else 2

    def budget(self):
        if self.p != 3:
            return None
        return estimate(self.root, self.tanks, self.period, self.mastery, self.regen)

    def detail(self):
        fleet = "　".join(
            f"{label.replace('战车', '').replace('攻城', '')} {num(n)}"
            for (_, label, _), n in zip(FLEET, self.mech)
        )
        bases = f"地堡 {num(self.bunkers)} 座 · 扎根 {num(self.root)} / 移动 {num(self.walk)}"
        if self.p == 3:
            b = self.budget()
            return (
                f"{bases} · 约 {span(b.rate)} 人/分\n"
                f"坦克 {num(self.tanks)} 辆（架起 {num(self.sieged)}）· 建议 {span(b.support)} 辆\n"
                f"按现有坦克需扎根 {span(b.need)} 座 · {b.shortage(self.root)}\n"
                f"响尾蛇 {num(self.mech[0])}　解放者 {num(self.mech[2])}　女妖 {num(self.mech[3])}"
            )
        if self.p == 1:
            auto = (
                "待核对"
                if self.regen is None
                else "每 10 秒 1 发"
                if self.regen
                else "未生效"
            )
            return f"{fleet}\n架起 {num(self.sieged)} 辆 · 单车弹仓上限 {num(self.magazine)} 发\n自行裂生 {auto} · 地堡 {num(self.bunkers)} 座"
        if self.p == 2:
            return f"{fleet}\n潜地女妖 {num(self.buried)} 架 · 全队运力上限 {num(self.capacity)} 人\n{bases}"
        return f"{fleet}\n{bases}\n感染进度 {self.tech[7].count('1') if '?' not in self.tech[7] else '—'}/3 · 平民集结倒计时 {timer(self.spawn)}"


def measure(blob, data, slot, p, invalid=()):
    if slot not in (0, 1) or p not in range(4):
        return None

    def row(table, key):
        if (table, key) in invalid:
            return None
        rows = data[table].get(key)
        if rows is None:
            return (0, 0, 0) if table == "unit" else None
        if not isinstance(rows, (list, tuple)) or len(rows) != 4:
            return None
        r = rows[slot]
        if not isinstance(r, (list, tuple)) or len(r) != 3 or type(r[0]) is not int:
            return None
        return r

    def count(*keys, limit=66):
        total = 0
        for key in keys:
            v = row("unit", key)
            if not v or not 0 <= v[0] <= limit:
                return None
            total += v[0]
        return total if total <= limit else None

    # 单位表是稀疏表。先确认同一槽位的基地或工人，再把缺席的机型算成 0。
    if not any(
        count(key, limit=200)
        for key in ("SICommandCenter", "SICommandCenterFlying", "SISCV")
    ):
        return None

    def upgrade(key, limit=1):
        r = row("entry", key)
        if not r or not 0 <= r[0] <= limit or r[1] not in (0, 1) or (r[0] and r[1]):
            return None
        if r[1]:
            return (
                -1
                if isinstance(r[2], (float, int)) and isfinite(r[2]) and 0 < r[2] <= 600
                else None
            )
        return r[0]

    tech = tuple(
        "".join({1: "1", 0: "0", -1: "~"}.get(upgrade(k), "?") for k, _ in pair)
        for pair in TECH
    )
    mech = tuple(count(*keys) for _, _, keys in FLEET)
    root, walk = count(BUNKER, limit=50), count(BUNKER + "Uprooted", limit=50)
    if root is not None and walk is not None and root + walk > 50:
        root = walk = None
    period = spawn = None
    if p == 3:
        # 基础 30，P3 -20，14 级地堡 -6，P3 配套修正 +4。矛盾记录只给范围。
        perk = upgrade("CommanderPrestigeStukovBunkersPerk")
        improved = upgrade("SIInfestedBunkerUpgraded")
        period = {(1, 1): 8, (0, 0): 10}.get((perk, improved))
    if (
        p == 0
        and count("SICivilianStructure") == 1
        and count("SICivilianStructureFlying") == 0
    ):
        spawn = cooldown(
            blob, slot + 1, None, b"Abil/SICivilianStructureSpawnCivilian", (60,)
        )
    mastery = upgrade("MasteryStukovMechAttackSpeed", 30)
    magazine = {1: 8, 0: 4}.get(upgrade("SISiegeTankAmmoCapacity"))
    return Sample(
        p,
        mech,
        root,
        walk,
        count(TANK),
        count(BANSHEE + "Burrowed"),
        tech,
        period,
        None if mastery == -1 else mastery,
        magazine,
        spawn,
    )


def num(v):
    return "—" if v is None else str(v)


def timer(v):
    return "—" if v is None else f"{ceil(v)}秒"


def span(bounds):
    if bounds is None:
        return "—"
    lo, hi = bounds
    return f"{lo:g}" if lo == hi else f"{lo:g}~{hi:g}"


@dataclass(frozen=True)
class Budget:
    rate: tuple | None
    support: tuple | None
    need: tuple | None

    def shortage(self, root):
        if root is None or self.need is None:
            return "待同步"
        low, high = (max(0, k - root) for k in self.need)
        if high == 0:
            return "产量足够" if self.need[1] else "暂无坦克"
        return f"差 {span((low, high))} 座" if low else f"最多差 {high} 座"


def estimate(root, tanks, period, mastery, regen):
    """只把扎根地堡产量的一半留作供弹。用整数计算阈值，避免浮点数刚好少算一辆。"""
    periods = (8, 10) if period is None else (period, period)
    min_pts, max_pts = (0, 30) if mastery is None else (mastery, mastery)
    min_auto, max_auto = (0, 2) if regen is None else (regen, regen)
    # 炮击每 3 秒一次。每分钟外部需求 = 20 * (1 + 精通/100) - 自行裂生。
    # 两边乘 5，单座每分钟可用于供弹的份额变为 150 / period。
    lo = periods[0] * (100 + min_pts - 5 * max_auto)
    hi = periods[1] * (100 + max_pts - 5 * min_auto)
    rate = support = need = None
    if root is not None:
        rate = (60 * root / periods[1], 60 * root / periods[0])
        support = (150 * root // hi, 150 * root // lo)
    if tanks is not None:
        need = tuple((tanks * k + 149) // 150 for k in (lo, hi))
    return Budget(rate, support, need)


def hint(p):
    if p == 3:
        return "仅算扎根地堡，留一半兵力推进。按持续开炮估算，未计平民、距离和临时加速。资料不足显示区间。"
    if p == 2:
        return (
            "每架女妖最多运 16 人。显示全队容量上限，潜地也计入。实际装载量请看游戏。"
        )
    return "绿灯完成，半黄在研，空心未研，? 待核对。悬停看科技名称。" + (
        "弹仓显示单车容量上限。" if p == 1 else "平民计时只用实测冷却。"
    )


def visible(app, p):
    if app.in_game and app.demo:
        return Sample(
            p,
            (8, 5, 2, 0 if p == 1 else 3),
            20,
            2,
            4,
            0 if p == 1 else 1,
            ("11", "1~", "10", "00", "11", "1~", "10", "11~"),
            8,
            0,
            8,
            60 - (app.game_time - 1360) % 60 if p == 0 else None,
        )
    s = app._admiral if app.in_game else None
    age = app.game_time - app._live_time
    if not s or s.p != p or not 0 <= age <= STALE:
        return Sample(p)
    if s.spawn is not None:
        # 冷却走完以后等下一帧，不自行循环。
        left = s.spawn - age
        s = replace(s, spawn=ceil(left) if left > 0 else None)
    return s
