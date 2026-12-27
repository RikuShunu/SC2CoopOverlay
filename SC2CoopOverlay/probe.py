"""关键帧离线实验。传入本地字节，返回各槽的候选值，不改写游戏或插件。"""

import re
import struct

HEADER = re.compile(
    rb'StandardTooltipHeaderSub">([^<\0]{1,60})</s><n/>'
    rb'<s val="@@StandardTooltipHeader">([^<\0]{1,80})</s>'
)
NAME = re.compile(rb"\x01([\x01-\x7f])\x00(?=[A-Za-z_])")
SAFE = re.compile(rb"[A-Za-z_][A-Za-z_0-9.:-]*")


def script_offset(blob, name):
    key = struct.pack("<BH", 1, len(name)) + name
    found = blob.find(key)
    end = found + len(key)
    if found < 0 or end + 8 > len(blob) or blob.find(key, end) >= 0:
        return
    offset, kind = struct.unpack_from("<II", blob, end)
    if kind == 2 and 0 < offset < len(blob):
        return offset


def enemy(blob, comps):
    """完整标题必须唯一、种族和名称必须同时匹配。缺失或冲突时返回 None。"""
    # 人类合成部队、星灵舰队、异虫合成虫巢等前缀不同，仍须同时匹配种族和完整标题。
    headers = set()
    for a, b in HEADER.findall(blob):
        try:
            race = a.decode("utf8").strip()
            title = b.decode("utf8").strip()
        except UnicodeDecodeError:
            continue
        if race.startswith(("星灵", "人类", "异虫")):
            headers.add((race[:2], title))
    if len(headers) == 1:
        race, title = headers.pop()
        matches = [c["zh"] for c in comps if c["race_zh"] == race and c["zh"] == title]
        if len(matches) == 1:
            return matches[0]
    return None


def locate_names(blob):
    """名称后可以紧跟字母，因此必须按声明长度取名。"""
    # -309 是单位记录的标志，不用它截断升级区。只从 PlayerCommander
    # 连续可达的记录中取已知升级名，保持固定间距与身份双重约束。
    loc = {}
    for match in NAME.finditer(blob):
        i = match.end()
        size = match[1][0]
        if i < 309 or i + size + 4 > len(blob):
            continue
        name = blob[i : i + size]
        if SAFE.fullmatch(name):
            loc[i] = name
    return loc


def find_runs(loc):
    """按原始偏移找相邻记录。仅核验连续至少五条的区段。"""
    valid = {}
    for stride in (313, 1433):
        # locate_names 按字节位置递增。合法名字不能包含下条记录的二进制头，
        # 所以每个位置至多有一个前驱。跳过孤立名字，不为它们建前、后缀两张表。
        visited = set()
        hits = []
        for i, name in loc.items():
            j = i + len(name) + stride
            if j not in loc or i in visited:
                continue
            chain = [i]
            while j in loc:
                visited.add(j)
                chain.append(j)
                j += len(loc[j]) + stride
            if len(chain) >= 5:
                hits.extend(chain)
        for i in sorted(hits, reverse=True):
            valid.setdefault(i, set()).add(stride)
    return valid


def records(blob, *, invalid=None, extra_units=None):
    """返回前四个槽位的 (已生效数, 队列数, 剩余基础研究量) 候选。

    entry 包含升级、技能等多类条目。调用方应只选择已验证的精确名称。
    unit 只核验第一项。其余字段不用于计算人口。
    extra_units 可选，单列第五、六槽的在场数和峰值，不扩展四槽的玩家表。
    """
    loc = locate_names(blob)
    out = {"unit": {}, "entry": {}, "created": {}}
    if invalid is None:
        invalid = set()
    runs = find_runs(loc)
    # 技能表和升级表可能出现完全相同的威望名。只读 PlayerCommander 所在连续区段。
    anchors = [
        i for i, n in loc.items() if n == b"PlayerCommander" and runs.get(i) == {313}
    ]
    if len(anchors) != 1:
        return out
    root = anchors[0]
    prev = {i + len(n) + 313: i for i, n in loc.items()}
    start = root
    while start in prev:
        start = prev[start]
    end = root
    while end + len(loc[end]) + 313 in loc:
        end += len(loc[end]) + 313
    for i, strides in runs.items():
        if 313 in strides and not start <= i <= end:
            continue
        if 1433 in strides and (i > start or blob[i - 309] != 1):
            continue
        if len(strides) != 1:
            # 同时跨两个表的边界项不可靠，向调用方标记单位数未知。
            invalid.add(("unit", loc[i].decode("ascii")))
            continue
        table = "unit" if 1433 in strides else "entry"
        name = loc[i].decode("ascii")
        if name in out[table]:
            invalid.add((table, name))

        # i 为名称首字节。本局样本的相对位置，游戏版本变化后应重新核验。
        active = struct.unpack_from("<4H", blob, i - 113)
        if table == "unit":
            out["created"][name] = struct.unpack_from("<4H", blob, i - 81)
            if extra_units is not None:
                extra_units[name] = tuple(zip(
                    struct.unpack_from("<2H", blob, i - 113 + 8),
                    struct.unpack_from("<2H", blob, i - 81 + 8),
                ))
        pending = struct.unpack_from("<4H", blob, i - 273)
        remaining = struct.unpack_from("<4I", blob, i - 239)
        out[table][name] = [
            (k, q, d / 65536) for k, q, d in zip(active, pending, remaining)
        ]
    for table, name in invalid:
        out[table].pop(name, None)
        if table == "unit":
            out["created"].pop(name, None)
            if extra_units is not None:
                extra_units.pop(name, None)
    return out


_ANCHOR = b"\x01\x05\x00Spray"
_MARK = b"\xff\xff\x10\0"


def player_zone(blob, slot):
    """校验双人局玩家区段边界，返回结束偏移和本槽的技能表。"""
    if slot not in (0, 1):
        return
    a = blob.find(_ANCHOR)
    b = blob.find(_ANCHOR, a + 1)
    if a < 0 or not 4500 < b - a < 9500:
        return
    start = (a, b)[slot]
    pos = blob.find(_MARK, start, start + 2500)
    if pos < 0 or pos + 2561 + 16 + 216 > len(blob):
        return
    if any(blob[pos + j * 46 : pos + j * 46 + 4] != _MARK for j in range(15)):
        return
    return pos, blob[start:pos]


def player_timers(blob, slot, spec):
    """连续的玩家技能记录。逐项校验唯一性、周期和保留位，不跨玩家拼接。"""
    zone = player_zone(blob, slot)
    if not zone:
        return
    region = zone[1]
    previous = None
    out = []
    for name, allowed in spec:
        key = struct.pack("<BH", 1, len(name)) + name
        i = region.find(key)
        j = i + len(key)
        if (i < 0 or (previous is not None and previous != i)
                or j + 12 > len(region) or region.find(key, j) >= 0):
            return
        left, period, flags = struct.unpack_from("<III", region, j)
        if flags or left > period or period not in {s * 65536 for s in allowed}:
            return
        out.append((left / 65536, period // 65536))
        previous = j + 12
    return tuple(out)


def cooldown(blob, owner, links, key, allowed):
    """按冷却键、双重归属、周期核对。传入 links 时再核对施法单位的技能表。"""
    waits = cooldowns(blob, owner, links, key, allowed)
    return waits[0] if waits and len(waits) == 1 else None


def cooldowns(blob, owner, links, key, allowed):
    """同一技能可有多座建筑，按唯一引用收集。调用方再核对在场数。"""
    found = {}
    periods = {x * 65536 for x in allowed}
    pos = 0
    needle = struct.pack("<BH", 1, len(key)) + key
    while True:
        pos = blob.find(needle, pos)
        if pos < 0:
            return tuple(found.values())
        h = pos - 36
        tail = pos + len(needle)
        pos += 1
        if h < 0 or tail + 8 > len(blob):
            continue
        tag = struct.unpack_from("<I", blob, h)[0]
        if (
            not tag or (links is not None and tag not in links)
            or blob[h + 10] != owner
            or blob[h + 8 : h + 11] != blob[h + 19 : h + 22]
        ):
            continue
        remaining, period = struct.unpack_from("<II", blob, tail)
        if period not in periods or remaining > period or tag in found:
            return None
        found[tag] = remaining / 65536
