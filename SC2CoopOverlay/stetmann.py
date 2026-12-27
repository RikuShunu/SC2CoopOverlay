"""斯台特曼的本机记录。冷却、充能、科技分别核验，任一缺失不替另一项下结论。"""

from dataclasses import dataclass
from math import ceil, isfinite
from struct import pack, unpack_from

from coop_charge import Stock, decode as _stock, project as _project

STALE = 35
DURATION = 30
POWER = "PowerFieldSuperGaryStetmann"
MASTERY = "MasteryStetmannGaryAbilityCooldown"
ACTIVE = "SuperGaryStetmannAbilities"
TOWER = b"Abil/PowerTowerOverchargeStetmann"
ZONE = b"Abil/PowerFieldSuperGaryStetmann"
RECALL = b"Abil/GaryStetmannRecall"
ORB = b"Abil/GaryOrb"
# 本机国服录到的「传送、电球」编号。只在同一机体的引用及两处归属核对后使用。
# 不同游戏版本或地图若改变编号，留空等实测。不能把旧机体的满层读成超盖的。
GARY_ABILITIES = {False: (3217, 3307), True: (3215, 3216)}
TECH = (
    ("ZerglingStetmannHardenedShield", "艾能刚毅护盾"),
    ("HydraliskStetmannDamage", "博学飞弹发射器"),
    ("HydraliskStetmannRange", "提尔级瞄准系统"),
    ("UltraliskStetmannArmor", "几丁钛合金装甲"),
    ("UltraliskStetmannMechanicalLifeLeech", "机甲揩油模组"),
)
INTRO = ("cyan", "盖瑞，地嗪又说话了！", "嘘！它快推导完了！")


@dataclass(frozen=True)
class Zone:
    active: float
    wait: float


@dataclass(frozen=True)
class Sample:
    p: int
    upgraded: bool | None
    zone: Zone | None
    recall: Stock | None
    army: tuple  # 机械跳虫、刺蛇、雷兽
    tech: tuple  # 顺序对应 TECH


def _key(name):
    return pack("<BH", 1, len(name)) + name


def _period(base, mastery):
    # 游戏先把每点精通写入 1/4096 定点数，然后逐点相减。相差一帧不等于 0。
    return (base * 4096 - round(base * 4096 / 100) * mastery) * 16


def _ability(blob, name, tag, owner, expected):
    """技能表里的引用、重复的技能编号和两处玩家号必须同时吻合。"""
    key = _key(name)
    start = 0
    seen = None
    while (i := blob.find(key, start)) >= 0:
        start = i + len(key)
        h = i - 35
        if h < 0 or unpack_from("<I", blob, h)[0] != tag:
            continue
        if (
            seen is not None
            or blob[h + 10] != owner
            or unpack_from("<H", blob, h + 8)[0] != expected
            or blob[h + 8 : h + 11] != blob[h + 19 : h + 22]
            or blob[i - 4 : i] != pack("<I", 1)
        ):
            return
        seen = start
    return seen


def _region(blob, start, points, flag):
    if start + 12 > len(blob):
        return
    left, span, flags = unpack_from("<iII", blob, start)
    if flags or not -4096 < left <= span:
        return
    if not span:
        if not left and not flag:
            return Zone(0, 0)
        return
    if span != _period(120, points):
        return
    # 需要区域生效标记与本轮计时同时成立。快照正好落在边界时，宁可等下帧。
    wait = max(0, left) / 65536
    predicted = DURATION - (span - left) / 65536
    if flag == 1 and 0 < predicted <= DURATION:
        return Zone(predicted, wait)
    if flag == 0 and predicted <= 1 / 16:
        return Zone(0, wait)


def _skills(blob, slot, upgraded, points, flag):
    """从艾星超载定位盖瑞，沿同一机体的引用表区分升级前后两组同名技能。"""
    tower = _key(TOWER)
    t = blob.find(tower)
    if (
        t < 9
        or blob.find(tower, t + len(tower)) >= 0
        or blob[t - 9 : t] != b"\xff" * 4 + b"\x01" + pack("<I", 1)
    ):
        return None, None
    cap = 2 if upgraded else 1
    tail = t + len(tower)
    if _stock(blob, tail, cap, _period(45, points)) is None:
        return None, None
    # 国服快照的区域记录紧挨同一单位的超载记录。布局不合即停。
    at = tail + 42
    key = _key(ZONE)
    if upgraded:
        if (
            not blob.startswith(key, at)
            or blob.find(key) != at
            or blob.find(key, at + 1) >= 0
        ):
            return None, None
        start = at + len(key)
        offset, step = start + 548, 4
    else:
        if blob.find(key) >= 0:
            return None, None
        offset, step = tail + 582, 16
    if offset + step + 4 > len(blob):
        return None, None
    teleport, shot = (unpack_from("<I", blob, i)[0] for i in (offset, offset + step))

    def valid_link(n):
        return 0 < n >> 18 < 8192 and n & 0x3FFFF

    if not valid_link(shot):
        return None, None
    transport_id, orb_id = GARY_ABILITIES[upgraded]
    orb = _ability(blob, ORB, shot, slot + 1, orb_id)
    if not orb or _stock(blob, orb, cap, _period(30, points)) is None:
        return None, None
    zone = _region(blob, start, points, flag) if upgraded and flag != -1 else None
    if not valid_link(teleport) or teleport == shot:
        return zone, None
    target = _ability(blob, RECALL, teleport, slot + 1, transport_id)
    if not target:
        return zone, None
    return zone, _stock(blob, target, cap, _period(180, points))


def measure(blob, data, slot, p, invalid=()):
    if slot not in (0, 1) or p not in range(4):
        return

    def row(table, name):
        raw = data.get(table, {}).get(name)
        if (table, name) in invalid or not raw or len(raw) <= slot:
            return
        r = raw[slot]
        if (
            isinstance(r, (tuple, list))
            and len(r) == 3
            and isinstance(r[0], int)
            and isinstance(r[1], int)
            and isinstance(r[2], (int, float))
            and isfinite(r[2])
        ):
            return tuple(r)

    def unit(name):
        value = row("unit", name)
        if value and 0 <= value[0] <= 500:
            return value[0]

    def tech(name):
        r = row("entry", name)
        if r == (1, 0, 0):
            return "done"
        if r == (0, 0, 0):
            return "missing"
        if r and r[:2] == (0, 1) and 0 < r[2] <= 600:
            return "research"

    def force(name):
        values = (unit(name), unit(name + "Burrowed"))
        if all(v is None for v in values):
            return None
        return sum(n or 0 for n in values)

    army = tuple(force(n + "Stetmann") for n in ("Zergling", "Hydralisk", "Ultralisk"))
    upgrades = tuple(tech(key) for key, _ in TECH)
    base, sup = unit("GaryStetmann"), unit("SuperGaryStetmann")
    unknown = Sample(p, None, None, None, army, upgrades)
    if (
        ("unit", "GaryStetmann") in invalid
        or ("unit", "SuperGaryStetmann") in invalid
        or base not in (0, 1)
        or sup not in (None, 0, 1)
        or ("SuperGaryStetmann" in data.get("unit", {}) and sup is None)
        or ("entry", ACTIVE) in invalid
        or base + (sup or 0) != 1
        or (sup and p == 1)
        or (sup and tech(ACTIVE) != "done")
        or (base and tech(ACTIVE) == "done")
    ):
        return unknown
    entry = row("entry", MASTERY)
    if not entry or not 0 <= entry[0] <= 30 or entry[1:] != (0, 0):
        return Sample(p, bool(sup), None, None, army, upgrades)
    state = row("entry", POWER)
    flag = (
        -1
        if (("entry", POWER) in invalid or state not in (None, (1, 0, 0), (0, 0, 0)))
        else (state[0] if state else None)
    )
    region, stock = _skills(blob, slot, bool(sup), entry[0], flag)
    return Sample(p, bool(sup), region, stock, army, upgrades)


@dataclass(frozen=True)
class Panel:
    p: int
    running: bool = False
    upgraded: bool | None = None
    zone: Zone | None = None
    forecast: str = ""
    stock: Stock | None = None
    lamps: tuple = ()

    def hover(self, idx):
        if not self.running:
            return
        if idx == -2 and self.p != 1:
            if self.upgraded is False:
                return "cyan", "盖瑞区域", "需要超级盖瑞"
            if self.zone is None:
                return "cyan", "盖瑞区域", "等待本人机体同步"
            z = self.zone
            head = (
                f"区域生效 · 约{ceil(z.active)}秒"
                if z.active
                else f"区域冷却 · 约{ceil(z.wait)}秒"
                if z.wait
                else "盖瑞区域 · 可开启"
            )
            detail = {
                "open": "现有区域预计能覆盖出兵",
                "ready": "预计出兵时能再开",
                "save": "现在就绪 · 按需开",
                "gap": "出兵时预计有空档",
            }.get(self.forecast, "区域持续 30 秒")
            return "cyan", head, detail
        if idx == -3:
            if not self.stock:
                return "cyan", "半稳定物质传送", "等盖瑞充能同步"
            s = self.stock
            return (
                "cyan",
                f"传送 {s.amount}/{s.cap} · 需艾星",
                f"约 {ceil(s.next_in)} 秒补一层"
                if s.next_in
                else "充能已满 · 落点需确认",
            )
        i = -4 - idx
        if 0 <= i < len(self.lamps):
            key, val = self.lamps[i]
            unit = ("机械跳虫", "机械刺蛇", "机械刺蛇", "机械雷兽", "机械雷兽")[key]
            detail = {
                "done": "已完成",
                "missing": "未研发",
                "research": "研发中",
                None: "待同步",
            }[val]
            return (
                "gold" if val == "missing" else "cyan",
                TECH[key][1],
                unit + " · " + detail,
            )


def read(s, p, age, eta, air):
    if not s or s.p != p or not isfinite(age) or not 0 <= age <= STALE:
        return Panel(p, True)
    z = s.zone if p != 1 and s.upgraded else None
    forecast = ""
    if z:
        z = Zone(max(0, z.active - age), max(0, z.wait - age))
        if eta is not None and isfinite(eta) and eta >= 0:
            if z.active > eta:
                forecast = "open"
            elif z.wait == 0:
                forecast = "save"
            else:
                forecast = "ready" if z.wait <= eta else "gap"
    dogs, hydra, ultra = s.army
    keys = []
    if p == 3 and ultra:
        keys.extend((3, 4))
    if dogs:
        keys.append(0)
    if hydra and air:
        keys.extend((1, 2))
    lamps = tuple((k, s.tech[k]) for k in keys)
    return Panel(p, True, s.upgraded, z, forecast, _project(s.recall, age), lamps)


def demo(p):
    return Sample(
        p,
        p != 1,
        None if p == 1 else Zone(18, 72) if p == 2 else Zone(0, 26),
        Stock(1, 1, None, 180) if p == 1 else Stock(1, 2, 37, 126),
        (8, 6, 2 if p == 3 else 0),
        ("done", "research", "missing", "done", "missing"),
    )


class Tracker:
    def __init__(self):
        self.at = -1
        self.sample = self.opening = None
        self.p = self.slot = None

    def observe(self, f):
        if (
            not isinstance(f.t, (int, float))
            or not isfinite(f.t)
            or f.t < 0
            or f.t <= self.at
        ):
            return
        if f.slot in (0, 1) and self.slot is not None and self.slot != f.slot:
            return
        self.at = f.t
        self.p = (
            f.prestige
            if f.cid == "Stetmann" and f.lines is not None and f.slot in (0, 1)
            else None
        )
        if self.p in (0, 1, 2, 3):
            self.slot = f.slot
        self.sample = (
            f.lab if self.p in (0, 1, 2, 3) and f.lab and f.lab.p == self.p else None
        )

    def clock_key(self, a):
        if not a.in_game or a._current_commander()["id"] != "Stetmann":
            return ()
        if a.demo:
            return (a.game_time >= a.DEMO_START + 3,)
        age = a.game_time - self.at
        intro_end = self.opening is not None and a.game_time >= self.opening + 3.5
        s = self.sample
        if not s or not 0 <= age <= STALE:
            return (intro_end,)
        z = s.zone
        stock = _project(s.recall, age)
        return (
            intro_end,
            z and ceil(max(0, z.active - age)),
            z and ceil(max(0, z.wait - age)),
            stock and stock.amount,
            stock and ceil(stock.next_in or 0),
        )

    def present(self, a, view, speech, quiet, idx, air):
        p = a._current_prestige_index()
        if not a.in_game:
            return Panel(p), speech
        t = a.game_time
        if a.demo:
            data, age, air = demo(p), max(0, t - a.DEMO_START), True
        else:
            data, age = self.sample, t - self.at
        upcoming = view.upcoming if view.active else view.wave
        eta = (upcoming["t"] - t) if upcoming and not upcoming.get("window") else None
        panel = read(data, p, age, eta, air)
        if (
            quiet
            and idx == -1
            and not a._hover
            and not a._reading
            and a._face == "normal"
        ):
            if a.demo and age < 3:
                speech = INTRO
            elif not a.demo and self.p == p and 0 <= age <= STALE:
                if self.opening is None and 0 <= t <= 60:
                    self.opening = t
                if self.opening is not None and self.opening <= t < self.opening + 3.5:
                    speech = INTRO
        return panel, speech
