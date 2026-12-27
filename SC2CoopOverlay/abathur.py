"""阿巴瑟的六个位置。关键帧只提供当时的在场数，不能推断每一只的身份或进化进度。"""

from dataclasses import dataclass
from math import isfinite

STALE = 45
LIMIT = 3
NAMES = ("莽兽", "利维坦")
# 来自本机合作数据 EvolveToBrutalisk 和 EvolveToLeviathan 的完成结果。
# 两种莽兽形态互斥。Leviathan 是另一个单位，不能按名字包含关系查找。
GROUND = ("Brutalisk", "BrutaliskBurrowed")
AIR = ("HotSLeviathan",)
ANCHORS = ("Drone", "DroneBurrowed", "Hatchery", "Lair", "Hive")


@dataclass(frozen=True)
class Roster:
    p: int
    ground: int | None = None
    air: int | None = None

    @property
    def lamps(self):
        """底栏每种最多亮三颗。保留真实数量供 P3 悬停和完整面板使用。"""
        return tuple(
            None if n is None else min(LIMIT, n) for n in (self.ground, self.air)
        )

    def label(self, i):
        n = (self.ground, self.air)[i]
        if n is None:
            return NAMES[i] + " 待同步"
        return f"{NAMES[i]} {n} 只" if self.p == 3 else f"{NAMES[i]} {n}/3"

    def hover(self, idx):
        i = -3 - idx
        if i not in (0, 1):
            return None
        n = (self.ground, self.air)[i]
        hint = (
            "等待本人单位快照"
            if n is None
            else "已计入埋地形态"
            if i == 0
            else "仅计进化完成的个体"
        )
        if self.p == 3 and n is not None and n > LIMIT:
            hint = "无限进化 · 三球已亮满"
        return "cyan", self.label(i), hint

    def detail(self):
        return self.label(0) + "　·　" + self.label(1)


def measure(units, slot, p, invalid=()):
    if slot not in (0, 1) or p not in (0, 2, 3) or not units:
        return None

    def count(key):
        if ("unit", key) in invalid:
            return None
        if key not in units:
            return 0
        rows = units[key]
        if not isinstance(rows, (tuple, list)) or len(rows) != 4:
            return None
        row = rows[slot]
        if not isinstance(row, (tuple, list)) or len(row) != 3:
            return None
        n = row[0]
        return n if type(n) is int and 0 <= n <= 400 else None

    # 单位表是稀疏表。没有本人基准单位时，空表不解读为全军阵亡。
    if not any(count(k) for k in ANCHORS):
        return None

    def group(keys):
        values = [count(k) for k in keys]
        if None in values:
            return None
        total = sum(values)
        if total > (400 if p == 3 else LIMIT):
            return None
        return total

    return Roster(p, group(GROUND), group(AIR))


def visible(app):
    p = app._current_prestige_index()
    if not app.in_game or p == 1:
        return None
    if app.demo:
        dt = app.game_time - 1378
        if dt < 7.2:
            return Roster(p, 2, 1)
        if dt < 11:
            return Roster(p, 1, 0)
        if dt < 18:
            return Roster(p, 2, 2)
        return Roster(p, 4 if p == 3 and dt >= 34 else 3, 3)
    age = app.game_time - app._live_time
    roster = app._evolutions
    if not roster or roster.p != p or not isfinite(age) or not 0 <= age <= STALE:
        return Roster(p)
    return roster
