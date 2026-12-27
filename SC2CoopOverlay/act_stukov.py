"""斯托科夫战损按常驻作战单位重建。感染人、感染枪兵、爆炸人和所有临时单位均不入账。"""

# 这里故意不拿原始总价减去估计的人海。步兵进坦克、爆炸人生成、耗尽寿命，
# 在统计里会产生多个同源事件；反向枚举永久作战单位才能避免重复收费。
# 普通、P1 两列均为客户端实际矿气总价。先分别取整再相加。
REGULAR = {
    "StukovInfestedDiamondBack": (300, 209),
    "StukovInfestedSiegeTank": (300, 210),
    "StukovInfestedSiegeTankUprooted": (300, 210),
    "StukovInfestedBanshee": (250, 175),
    "StukovInfestedBansheeBurrowed": (250, 175),
    "SILiberator": (275, 192),
    "SIQueen": (200, 200),
    "Overseer": (200, 200),
    "OverseerSiegeMode": (200, 200),
}
FORMS = (
    ("StukovInfestedDiamondBack",),
    ("StukovInfestedSiegeTank", "StukovInfestedSiegeTankUprooted"),
    ("StukovInfestedBanshee", "StukovInfestedBansheeBurrowed"),
    ("SILiberator", "SILiberatorCloud"), ("SIQueen",), ("Overseer", "OverseerSiegeMode"),
)


def value(name, p):
    return REGULAR.get(name, (0, 0))[int(p == 1)]
