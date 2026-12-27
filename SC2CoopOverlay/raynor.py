"""雷诺快照。入口已经过帐号、双人槽和 PlayerCommander 校验，全程使用游戏时间。"""

from dataclasses import dataclass
from struct import pack, unpack_from

# 仅在场的普通空军，排除黄昏之翼、休伯利安、队列。维京切形态时只在一行计数。
AIR = {"VikingFighter": 2, "VikingAssault": 2, "Banshee": 3, "Battlecruiser": 6}
OC = ("OrbitalCommand", "OrbitalCommandFlying")
CAP = 200 * 4096
MODS = pack("<12I", *([4096] * 6 + [0] * 3 + [4096] * 3))
STALE = 45


@dataclass(frozen=True)
class State:
    total: int | None = None
    full: int | None = None
    bonus: int | None = None

    def label(self, p):
        full = "—" if self.full is None else str(self.full)
        total = "—" if self.total is None else str(self.total)
        s = f"轨道控制基地 {total} 座    满能 {full} 座"
        if p == 3:
            s += "\n面板冷却速度 "
            s += (
                "—"
                if self.bonus is None
                else f"+{self.bonus}%   ·   {1 + self.bonus / 100:.2f} 倍"
            )
        return s


def individual_energy(blob, slot, expected):
    """地面星轨对象。名称表先给出座数，再用对象表核对，任何缺项均返回未知。

    仅匹配本机槽的重复类型标识和 5×5 建筑布局。不同版本 ID 与字段位置须成对
    出现。能量在属性倍率组前 16 字节，不把通用的 200 或单位表队列值当成满能量。
    """
    if expected == 0:
        return ()
    if not 1 <= expected <= 200 or not 0 <= slot < 16:
        return None
    owner = slot + 1
    valid = []
    for kind, at in ((155, 63), (154, 62)):
        head = pack("<HB", kind, owner) * 2 + bytes(4) + b"\x40\x49\x00\x18"
        seen = {}
        pos = 0
        while True:
            j = blob.find(head, pos)
            if j < 0:
                break
            pos = j + 1
            k = j - 8
            if k < 0 or blob[k + at : k + at + 2] != bytes([owner, owner]):
                continue
            tag = unpack_from("<I", blob, k)[0]
            if not (0 < tag >> 18 < 8192 and tag & 0x3FFFF):
                continue
            if tag in seen or len(seen) >= expected:
                return None
            # 5×5 建筑地基中心的两项定点数必须落在半格。
            xy = (
                unpack_from("<II", blob, k + at + 12)
                if k + at + 20 <= len(blob)
                else ()
            )
            if len(xy) != 2 or not all(x % 4096 == 2048 and x < 512 * 4096 for x in xy):
                return None
            mark = blob.find(MODS, k + 510, k + 1140)
            if mark < 0 or blob[mark - 12 : mark] != bytes(12):
                return None
            energy = unpack_from("<I", blob, mark - 16)[0]
            if energy > CAP:
                return None
            seen[tag] = energy
        if seen:
            if len(seen) != expected:
                return None
            valid.append(tuple(seen.values()))
    return valid[0] if len(valid) == 1 else None


def measure(blob, units, slot):
    # 本局单位名按需出现。要求有本机常规人族经济记录，避免空表误报 0。
    if slot not in (0, 1) or not units:
        return State()

    def n(key):
        return units[key][slot][0] if key in units else 0

    if not any(
        n(key) > 0 for key in (*OC, "SCV", "CommandCenter", "CommandCenterFlying")
    ):
        return State()
    total = sum(n(k) for k in OC)
    power = sum(n(k) * v for k, v in AIR.items())
    bonus = power if 0 <= power <= 200 else None
    if not 0 <= total <= 200:
        return State(bonus=bonus)
    # 飞行基地的布局未验证，保留总数，避免将缺数据当成零。
    values = None if n(OC[1]) else individual_energy(blob, slot, total)
    return State(total, values.count(CAP) if values is not None else None, bonus)


def visible(app):
    p = app._current_prestige_index()
    if not app.in_game or p == 1:
        return None
    r = app._raynor
    if not app.demo and not (-8 <= app.game_time - app._live_time <= STALE):
        r = State()

    def read(name, auto):
        v = app.task_inputs.get(("Raynor", name), "—")
        return auto if v in ("", "—") else int(v)

    total = read("orbitals", r.total)
    full = read("charged", r.full)
    if full is not None and (
        total is None
        or full > total
        or (total != r.total and app.task_inputs.get(("Raynor", "charged"), "—") == "—")
    ):
        full = None
    return State(total, full, read("starport", r.bonus) if p == 3 else None)
