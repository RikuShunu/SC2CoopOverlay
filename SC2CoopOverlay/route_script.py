"""只读本局同步帧的关卡变量。用三个初始化触发器相互校验脚本段边界。"""

from dataclasses import dataclass, field
from struct import pack, unpack_from

from probe import script_offset

_REQUIRED = (b"gt_Init01LoadData_Func", b"gt_Init02Players_Func", b"gt_Init03LoadingComplete_Func")


_DAY = pack("<I", 86400 * 4096)


def clock_status(blob, t):
    """独立游戏钟不跟随 AI 停表。无法识别的旧帧与内部时钟冲突的帧分开处理。"""
    cursor = 0
    found = None
    while (pos := blob.find(_DAY, cursor)) >= 0:
        cursor = pos + 1
        if pos < 12 or pos + 12 > len(blob):
            continue
        tag, flags, tick, _, wall, tail = unpack_from("<6I", blob, pos - 12)
        if (tag, flags, tail) != (0x140001, 0, 1):
            continue
        if (found or type(t) not in (int, float) or not 0 < t < 86400
                or tick != wall or tick % 256 or tick != t * 4096):
            return False
        found = True
    return found


def game_time_matches(blob, t):
    return clock_status(blob, t) is True


@dataclass(frozen=True)
class Section:
    blob: bytes = field(repr=False)
    start: int
    size: int

    def offset(self, name):
        pos = script_offset(self.blob, name)
        return pos if pos and pos < self.size else None

    def _value(self, name, delta, fmt, width):
        pos = self.offset(name)
        if pos is not None and 0 <= pos + delta <= self.size - width:
            return unpack_from(fmt, self.blob, self.start + pos + delta)[0]

    def u32(self, name, delta=0):
        return self._value(name, delta, "<I", 4)

    def u8(self, name, delta=0):
        return self._value(name, delta, "<B", 1)

    def has(self, marker):
        key = marker + b"\0"
        end = self.start + self.size
        at = self.blob.find(key, self.start, end)
        if at < 0 or at + len(key) + 8 > end:
            return False
        rel, ref = unpack_from("<II", self.blob, at + len(key))
        return bool(ref and self.start + rel == at)


def locate(blob, *markers):
    """先查地图专属触发器。只有全部引用都指向同一个本局变量区才允许读取。"""
    if not markers or not all(markers):
        return
    key = markers[0] + b"\0"
    found = None
    at = 0
    while (hit := blob.find(key, at)) >= 0:
        at = hit + len(key)
        if at + 8 > len(blob):
            break
        rel, ref = unpack_from("<II", blob, at)
        start = hit - rel
        if start < 4 or not rel or not ref:
            continue
        size = unpack_from("<I", blob, start - 4)[0]
        if not at + 8 <= start + size <= len(blob):
            continue
        section = Section(blob, start, size)
        if not all(section.has(tag) for tag in _REQUIRED + markers[1:]):
            continue
        if found is not None:
            return
        found = section
    return found
