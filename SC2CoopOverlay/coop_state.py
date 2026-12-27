"""国服合作任务同步文件的脚本数据区。只取本局一份、名称和常量均吻合的区块。"""

from dataclasses import dataclass
from struct import pack, unpack_from

import probe

PREFIX = b"libCOMI_gv_cM_"
HINTS = pack("<9I", *(s * 4096 for s in (300, 360, 420, 600, 660, 720, 900, 960, 1020)))
MARK = pack("<7I", *([20] * 7))


@dataclass(frozen=True)
class Script:
    base: int
    size: int
    prophecy: int

    def addr(self, blob, name, width=4):
        offset = probe.script_offset(blob, name)
        if offset and 0 < width <= self.size - offset:
            return self.base + offset


def locate(blob):
    """用先知视野的固定时间表和菲尼克斯的七个上限核对位置，不依赖地图固定偏移。"""

    def off(name):
        return probe.script_offset(blob, PREFIX + name)

    pos = off(b"ZeratulProphecyArtifactNumber")
    mark = off(b"Fenix_ChampionAvengingProtocolBuffStackMaxCount")
    if (
        not pos
        or pos < 48
        or not mark
        or off(b"ZeratulProphecyCamera") != pos - 48
        or off(b"ZeratulProphecyHintUnit") != pos - 8
        or off(b"ZeratulPlayer") != pos + 277
    ):
        return
    result = None
    start = pos - 40
    while (at := blob.find(HINTS, start)) >= 0:
        start = at + 1
        base = at + 44 - pos
        (size,) = unpack_from("<I", blob, base - 4)
        if not max(pos + 281, mark + len(MARK)) <= size <= len(blob) - base:
            continue
        if not blob.startswith(MARK, base + mark):
            continue
        if result is not None:
            return
        result = Script(base, size, base + pos)
    return result
