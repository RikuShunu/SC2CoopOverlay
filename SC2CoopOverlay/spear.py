"""阿塔尼斯亚顿之矛。只接受已通过本人、双槽、指挥官校验的关键帧。
能量单位 1/4096，冷却记录是 1/65536 游戏秒。所有读数都以同一个游戏时钟外推。
"""

import re
from dataclasses import dataclass
from math import ceil, isfinite
from struct import pack, unpack_from
from probe import cooldown

RATE = 9 / 32  # 每游戏秒。无消费时相邻 30 秒实测 +8.4375。
STALE = 45
SCALE = 4096
MODIFIERS = pack("<12I", *([4096] * 6 + [0] * 3 + [4096] * 3))
ORB = b"Abil/SOAOrbitalStrikeActivate"
TARGET = b"Abil/CommanderPrestigeArtanisOrbitalStrikeShieldOverchargeTargeted"
FIELD = b"Abil/SOAPylonPower"
LABEL = {"field": "投射能量场", "shield": "护盾超载", "orb": "轨道轰炸"}


@dataclass(frozen=True)
class Sample:
    p: int
    energy: float
    maximum: int
    orbital: float | None
    shield: float | None = None
    field: float | None = 0


def _caster_positions(blob, anonymous):
    """返回单位记录起点和属性倍率组起点。沃拉尊和凯拉克斯有无名结构。"""
    pos = 0
    while True:
        pos = blob.find(b"\x01\x09\x00SOACaster", pos)
        if pos < 0:
            break
        anchor = pos + 3
        pos += 1
        j = blob.find(MODIFIERS, anchor + 60, anchor + 64 + len(MODIFIERS))
        if j - anchor in (60, 64):
            yield anchor - 226, j
    if not anonymous:
        return
    # 沃拉尊与阿塔尼斯同局时，前者的单位体不含 SOACaster 字串。
    # 从技能引用表头回推倍率组。实测开局、常态、时停中分别有不同长度。
    for mark in re.finditer(rb"   [\x05-\x18]", blob):
        j = mark.start() - 172
        if j < 258 or not blob.startswith(MODIFIERS, j):
            continue
        for distance in (258, 262, 270):
            yield j - distance, j


def caster(blob, slot, cap, min_links=8, *, anonymous=False):
    """核对单位头、四处归属、能量、属性和技能引用。调用方再核对技能归属与周期。"""
    if slot not in (0, 1):
        return None
    owner = slot + 1
    hit = None
    for start, j in _caster_positions(blob, anonymous):
        if start < 0 or j + 176 > len(blob):
            continue
        if blob[start + 63 : start + 65] != bytes((owner, owner)):
            continue
        kind = blob[start + 8 : start + 11]
        if (
            kind[2] != owner
            or kind != blob[start + 11 : start + 14]
            or blob[start + 14 : start + 20] != b"\0\0\0\0\x40\x41"
        ):
            continue
        tag = unpack_from("<I", blob, start)[0]
        if not (0 < tag >> 18 < 8192 and tag & 0x3FFFF):
            continue
        if blob[j - 12 : j] != bytes(12) or blob[j - 34 : j - 32] != b"\xff\xff":
            continue
        energy = unpack_from("<I", blob, j - 16)[0] / SCALE
        if energy > cap or blob[j + 172 : j + 175] != b"   ":
            continue
        count = blob[j + 175]
        if not min_links <= count <= 24 or j + 176 + count * 4 > len(blob):
            continue
        links = unpack_from("<" + str(count) + "I", blob, j + 176)
        if not all(links) or len(set(links)) != count or hit is not None:
            return None
        hit = energy, links
    return hit


def measure(blob, data, slot, p, invalid=()):
    if slot not in (0, 1) or p not in (0, 1, 2, 3):
        return None
    units = data["unit"].get("SoACasterArtanis", ())
    if len(units) < 2 or units[slot][0] != 1:
        return None
    entries = data["entry"]
    if ("entry", "MasteryArtanisStartingAndMaxSoAEnergy") in invalid:
        return None
    levels = entries.get("MasteryArtanisStartingAndMaxSoAEnergy", ())
    points = levels[slot][0] if len(levels) > slot else 0
    if not 0 <= points <= 30:
        return None
    cap = 200 + 3 * points
    # 两位亚顿之矛指挥官同局时，也接受有本人技能引用佐证的无名结构。
    result = caster(blob, slot, cap, anonymous=True)
    if result is None:
        return None
    energy, links = result
    orb = cooldown(blob, slot + 1, links, ORB, (0, 30))
    shield = cooldown(blob, slot + 1, links, TARGET, (90, 180)) if p == 3 else None
    # P2 的投射能量场取消常规冷却。若记录里出现短暂施法间隔，也计入。
    field = cooldown(blob, slot + 1, links, FIELD, (0, 1)) if p == 2 else None
    if orb is None and shield is None and field is None:
        return None
    if p == 2 and field is None:
        # 仅当唯一同名记录能严格归给队友时，才等同于本人没有常规冷却。
        # 残缺、重复、归属矛盾、引用重叠仍然未知。
        occurrences = blob.count(pack("<BH", 1, len(FIELD)) + FIELD)
        if not occurrences:
            field = 0
        elif occurrences == 1:
            ally = caster(blob, 1 - slot, 290, min_links=5, anonymous=True)
            if (
                ally and set(links).isdisjoint(ally[1])
                and cooldown(blob, 2 - slot, ally[1], FIELD, (0, 1)) is not None
            ):
                field = 0
    return Sample(p, energy, cap, orb, shield, field)


def clock(t):
    return f"{t // 60}:{t % 60:02d}"


@dataclass(frozen=True)
class Skill:
    key: str
    cost: int
    reason: str
    seconds: int | None

    def compact(self):
        if self.seconds is None:
            return "—"
        if not self.seconds:
            return "约可用"
        return ("回能" if self.reason == "能" else "冷却") + " " + clock(self.seconds)

    def full(self):
        title = LABEL[self.key] + f" ({self.cost})"
        if self.seconds is None:
            return title + "  待同步"
        if not self.seconds:
            return title + "  预计可用"
        return title + "  " + self.compact()


def limit(key, cost, energy, cd):
    if energy is None or cd is None or not isfinite(cd) or not isfinite(energy):
        return Skill(key, cost, "", None)
    by_energy = max(0, (cost - energy) / RATE)
    wait = max(by_energy, cd)
    return Skill(
        key, cost, ("能" if by_energy > cd else "冷") if wait else "", ceil(wait)
    )


@dataclass(frozen=True)
class Reading:
    energy: int | None
    maximum: int | None
    skills: tuple
    age: int | None

    def detail(self):
        current = (
            "待同步" if self.energy is None else f"约 {self.energy}/{self.maximum}"
        )
        rows = [f"亚顿之矛　{current}　+{RATE:.3f}/秒"]
        rows.extend(skill.full() for skill in self.skills)
        if self.age is not None:
            rows.append(f"按 {self.age} 秒前快照估算，未计此后施法。")
        return "\n".join(rows)

    def hover(self, index, *, compact=False):
        if index == -2:
            title = "回能" if compact else "亚顿之矛 · "
            note = "等待本人能量快照"
            if self.energy is not None:
                note = (
                    f"约{self.energy}/{self.maximum}·{self.age}秒前"
                    if compact
                    else f"约 {self.energy}/{self.maximum} · {self.age} 秒前同步"
                )
            return "cyan", f"{title}+{RATE:.3f}/秒", note
        if 0 <= -index - 3 < len(self.skills):
            skill = self.skills[-index - 3]
            return (
                "cyan",
                LABEL[skill.key] + (f"·{skill.cost}能" if compact else f" · {skill.cost} 能量"),
                skill.full().split("  ")[-1],
            )
        return None


def project_energy(sample, age):
    """阿塔尼斯和沃拉尊同为 200 基础上限，精通最多加 90。半帧只撤能量。"""
    if sample is None:
        return None
    cap, value = sample.maximum, sample.energy
    if type(cap) is not int or not 200 <= cap <= 290:
        return None
    if type(value) not in (int, float) or not 0 <= value <= cap:
        return None
    return min(cap, value + age * RATE)


def read(p, sample, age):
    if sample is None or sample.p != p or not 0 <= age <= STALE or not isfinite(age):
        sample = None
    energy = project_energy(sample, age)

    def left(cd):
        return max(0, cd - age) if cd is not None else None

    items = []
    if p == 2:
        items.append(limit("field", 25, energy, left(sample.field) if sample else None))
    if p == 3:
        items.append(
            limit("shield", 25, energy, left(sample.shield) if sample else None)
        )
    items.append(
        limit(
            "orb",
            50 if p == 3 else 25,
            energy,
            left(sample.orbital) if sample else None,
        )
    )
    return Reading(
        None if energy is None else int(energy),
        sample.maximum if energy is not None else None,
        tuple(items),
        int(age) if sample else None,
    )


def visible(a):
    if not a.in_game:
        return None
    p = a._current_prestige_index()
    if a.demo:
        # 仅演示。P3 开始时护盾要等冷却，轨道轰炸要等能量。
        return read(
            p,
            Sample(p, 21 if p == 2 else 22, 290, 6, 21),
            max(0, a.game_time - 1378) % 40,
        )
    return read(p, a._spear, a.game_time - a._live_time)
