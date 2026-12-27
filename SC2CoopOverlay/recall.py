"""P1 紧急召回的实验读数。只看当前槽的常隐主力，单位与状态必须相互指向。

版本 98370 的单位类型核对方式为将 SSelectionDeltaEvent 的 unitLink 与出生事件按 tag 对照。
瞬时隐形、临时卫队和被精神控制的单位没有可靠名册，不能拿全部人口当分母。
"""

from dataclasses import dataclass
from math import ceil
from struct import pack, unpack_from

DURATION = 240
TYPES = {"CorsairMP": 2797, "DarkTemplarShakuras": 2909, "Oracle": 185}
LABELS = ("海盗船", "隐刀", "先知")


@dataclass(frozen=True)
class Snapshot:
    counts: tuple
    # (单位标签, 兵种下标, 剩余游戏秒)。None 表示无法核对，不等同于空表。
    units: tuple | None
    marker: int | None = None
    reason: str = ""


@dataclass(frozen=True)
class Ready:
    counts: tuple
    ready: tuple | None
    next_in: int | None = None
    batch: int = 0
    by_wave: int | None = None
    note: str = ""

    @property
    def fraction(self):
        number = "—" if self.ready is None else str(sum(self.ready))
        return f"{number}/{sum(self.counts)}"

    def split(self):
        return [
            f"{s} {self.ready[i] if self.ready is not None else '—'}/{n}"
            for i, (s, n) in enumerate(zip(LABELS, self.counts))
            if n
        ]


def objects(blob, slot, counts, types=TYPES):
    """只把通过双重归属、标签及名册数量校验的单位交给计时层。"""
    seen = {}
    owner = slot + 1
    for i, (kind, count) in enumerate(zip(types.values(), counts)):
        if not count:
            continue
        head = pack("<HB", kind, owner) * 2 + bytes(4)
        pos = 0
        before = len(seen)
        while True:
            pos = blob.find(head, pos)
            if pos < 0:
                break
            start = pos - 8
            pos += 1
            if start < 0 or start + 520 > len(blob):
                continue
            if blob[start + 63 : start + 65] != bytes((owner, owner)):
                continue
            tag = unpack_from("<I", blob, start)[0]
            if not (0 < tag >> 18 < 8192 and tag & 0x3FFFF):
                continue
            if tag in seen or len(seen) - before >= count:
                return None
            seen[tag] = i, start
        if len(seen) - before != count:
            return None
    return seen


def timers(blob, slot, roster, duration=DURATION):
    """单层有时限状态的布局。+68 是总时长，+85 是剩余，两者均为 16.16。

    先定位总时长，在状态头、重复类型、持有者、目标标签和单位反向引用
    全部相符时才采用。参数 duration 可用于离线回放同结构的其他计时状态。
    """
    owner = slot + 1
    key = pack("<I", duration * 65536)
    found = {}
    kinds = set()
    pos = 0
    while True:
        pos = blob.find(key, pos)
        if pos < 0:
            break
        at = pos - 68
        pos += 1
        if at < 0 or at + 108 > len(blob):
            continue
        tag = unpack_from("<I", blob, at + 77)[0]
        if tag not in roster:
            continue
        ident = blob[at + 8 : at + 10]
        ref = blob[at : at + 4]
        left = unpack_from("<I", blob, at + 85)[0] / 65536
        start = roster[tag][1]
        if (
            not int.from_bytes(ident, "little")
            or ident != blob[at + 45 : at + 47]
            or blob[at + 47] != owner
            or blob[at + 56] != owner
            or blob[at + 76] != 1
            or blob[at + 105 : at + 107] != bytes([owner, owner])
            or not 0 < left <= duration
            or tag in found
            or ref == bytes(4)
            or blob.find(ref, start + 500, start + 1250) < 0
        ):
            return None, None
        kinds.add(int.from_bytes(ident, "little"))
        found[tag] = left
    if len(kinds) > 1:
        return None, None
    return tuple((t, i, found.get(t, 0)) for t, (i, _) in roster.items()), next(
        iter(kinds), None
    )


def sample(blob, slot, counts, enabled, home, ally, ally_p):
    if not enabled:
        return Snapshot(counts, None, reason="紧急召回未确认解锁")
    if not home:
        return Snapshot(counts, None, reason="召回落点待确认")
    # 守护之壳和统一屏障也有 240 秒的单位状态。尚不能在实战中分开它们。
    if ally == "Karax" or (ally == "Artanis" and ally_p != 3):
        return Snapshot(counts, None, reason="队友同周期效果待区分")
    roster = objects(blob, slot, counts)
    if roster is None:
        return Snapshot(counts, None, reason="单位名册待核对")
    rows, marker = timers(blob, slot, roster)
    if rows is None:
        return Snapshot(counts, None, reason="状态记录不完整")
    return Snapshot(counts, rows, marker)


class Tracker:
    """同局首次见到正样本之前不报满。换人、失去可靠数据时重新校验。"""

    def __init__(self):
        self.kind = None
        self.last = {}
        self.checked = False

    def observe(self, now, snap):
        self.checked = False
        if snap is None or snap.units is None:
            self.kind = None
            self.last = {}
            return
        # 同单位的冷却不能在两帧之间凭空消失。死亡换标签则正常移出。
        if (self.kind and snap.marker and self.kind != snap.marker) or any(
            self.last.get(t, 0) > now + 2 and abs(self.last[t] - now - cd) > 2
            for t, _, cd in snap.units
        ):
            self.kind = None
            self.last = {}
            return
        self.kind = snap.marker or self.kind
        self.checked = self.kind is not None
        self.last = {t: now + cd for t, _, cd in snap.units if cd > 0}


def read(snap, checked, age, sec):
    if not snap:
        return None
    if snap.units is None or not checked:
        return Ready(snap.counts, None, note=snap.reason or "待首次召回校验")
    ready = list(snap.counts)
    pending = []
    for _, i, cd in snap.units:
        if cd > age:
            ready[i] -= 1
            pending.append(ceil(cd - age))
    first = min(pending, default=None)
    eta = None if sec is None else sum(ready) + sum(t <= sec for t in pending)
    return Ready(snap.counts, tuple(ready), first, pending.count(first), eta)
