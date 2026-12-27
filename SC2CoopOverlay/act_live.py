"""局内计分只读当前关键帧。按本人、队友排列，解析失败与零值严格区分。"""

from dataclasses import dataclass, replace
from hashlib import sha256
from struct import Struct

import probe
from act_burst import MinutePeak
from act_estimate import Estimate, sample
from act_model import Match, Point, Score, counted, title_of

_VECTOR = Struct("<159q")
_EMPTY_VECTOR = (0,) * 159
_EMPTY_WINDOW = bytes(_VECTOR.size + 16)
# 这些指挥官的部队损失可能有来源不同但同名的单位或有分值的临时单位。
# 队列、峰值和在场量均不能证明阵亡时的出生来源。
MIXED = {
    "Mengsk": ("TrooperMengskImproved", "TrooperMengskAA", "TrooperMengskFlamethrower",
               "ZerglingMengsk", "HydraliskMengsk",
               "MutaliskMengsk", "UltraliskMengsk"),
    "Zagara": ("Baneling", "HotSSplitterlingBig", "Roach", "InfestedAbomination"),
    "Stukov": ("SIInfestedTrooper", "StukovApocalisk"),
    "Swann": ("VoidCoopARES",),
    "Stetmann": ("ZerglingStetmann", "HydraliskStetmann", "BanelingStetmann"),
    "Dehaka": ("CoopDehakaGlevigEggHydralisk", "CoopDehakaGlevigEggRoach",
               "CoopDehakaGlevigEggZergling", "DehakaGlevig"),
    "Zeratul": ("ZeratulSummonVoidRay", "ZeratulSummonZealot", "ZeratulDarkArchon"),
    "Tychus": ("TychusOdin",),
    "Alarak": ("VoidRayTaldarim", "MothershipTaldarim"),
    "Raynor": ("DuskWing",),
}


def tag(handle):
    """只在自动配对的内存里比对，绝不作为历史库的玩家标识。"""
    return sha256(handle.encode("ascii")).digest()


@dataclass(frozen=True, slots=True)
class Raw:
    pair: tuple[Score, Score]
    tags: tuple[bytes, bytes]
    # (部队累计生产价值、累计损失价值)，按第三、四和第五、六槽分开。
    enemy: tuple
    context: tuple = (None, None)
    # 分别保留矿、气，便于扣除同时发生的非红点击杀。只在本局内存里使用。
    components: tuple = ()
    support: tuple | None = ()


def vector(blob, end, *, player=True):
    """先验连续边界，再取唯一满足人口拆分、留空位和计分范围的记录。"""
    if type(end) is not int or end < 0:
        return
    base = end + 2489
    # 整个候选窗口都是零，九个偏移必然完全相同，空槽不必重复解包。
    if not player and blob[base:base + len(_EMPTY_WINDOW)] == _EMPTY_WINDOW:
        return _EMPTY_VECTOR
    found = None
    for pad in range(0, 18, 2):
        if base + pad + _VECTOR.size > len(blob):
            break
        w = _VECTOR.unpack_from(blob, base + pad)
        # 临时人口也属于总人口。只检查已核实字段，不能将其他有符号字段当负战损。
        if (w[0] != sum(w[3:6]) or w[6:9] != (0, 0, 0)
                or any(not 0 <= w[k] < 10_000_000 for k in
                       (9, 10, 13, 14, 25, 26, 33, 34, 38, 43, 98, 103))
                or any(not -1_000_000 < w[k] < 10_000_000 for k in (58, 60, 63, 65, 157, 158))):
            continue
        if player:
            # w[1] 可能随整局累计超过两千，不能拿人口上限去截断。
            if (not (w[0] or w[1]) or not 0 <= w[1] <= 50000*4096 or w[1] % 256
                    or max(w[25], w[26]) > 20000
                    or any(not 0 <= w[i] <= 500*4096 or w[i] % 256 for i in (0, 3, 4, 5))):
                continue
        elif not all(0 <= w[i] < 10_000_000 for i in (58, 63, 138, 143)):
            continue
        if found is not None and (player or w != found):
            return
        found = w
    # 不能跳过非零的损坏槽头，把后方一片零当成可信的空槽。
    if not player and found == _EMPTY_VECTOR and any(blob[base:base + 16]):
        return
    return found


def _enemy(blob, pos):
    # 进攻槽以外也可能计歼敌，如湮灭快车的第七槽。逐个校验第三至十五槽，
    # 只读部队生产和损失的矿气分项。遇到坏记录立即停，不将后面的槽位前移。
    if type(pos) is not int or pos < 0:
        return ()
    slots = []
    for _ in range(13):
        # 单槽实测相距 5204～5928。搜索距离小于两个最短槽，防止跳过整段缺失的标记。
        at = blob.find(probe._MARK, pos + 4300, pos + 8600)
        if at < 0 or any(not blob.startswith(probe._MARK, at + 46*j) for j in range(1, 15)):
            return ()
        w = vector(blob, at, player=False)
        # 唯一偏移确定后再核实人口，避免损坏记录被其他偏移冒充。
        if w is None or any(not 0 <= w[k] <= 50000*4096 or w[k] % 256 for k in (0, 1, 3, 4, 5)):
            return ()
        slots.append((w[138], w[143], w[58], w[63]))
        pos = at
    return tuple(slots)


def _score(w, cid, peaks, slot, prestige=None):
    loss = counted(w[58], w[63])
    kinds = MIXED.get(cid, ())
    if cid == "Mengsk" and prestige == 3:
        kinds = tuple(k for k in kinds if not k.startswith("Trooper"))
    if cid == "Alarak" and prestige == 3:
        kinds = ()
    risk = loss is None or bool(loss and (cid == "Zagara" or any(
        peaks.get(k, (0, 0))[slot] for k in kinds)))
    building = counted(w[60], w[65])
    # 局内只取得技术类计分，补给建筑、主动回收和免费建筑在录像复核时分开。
    risk |= building is None or bool(building and cid in ("Dehaka", "Mengsk", "Swann"))
    if cid == "Swann" and any(peaks.get(k, (0,0))[slot] for k in
                            ("KelMorianGrenadeTurret", "PerditionTurret", "PerditionTurretUnderground")):
        risk = True
    return Score(w[38] + w[43], loss, counted(w[157], w[158]), w[9], w[10], w[25], w[26],
                 w[0]/4096, w[98], w[103], uncertain=risk, buildings=building)


def decode(blob, frame, peaks, handles, data=None, extra_units=None, invalid=(), *, audit_waves=False):
    if (type(frame.slot) is not int or frame.slot not in (0, 1)
            or not isinstance(handles, (list, tuple)) or len(handles) != 2
            or any(not isinstance(h, str) or not h or not h.isascii() for h in handles)
            or handles[0] == handles[1]):
        return
    zones = [probe.player_zone(blob, i) for i in (0, 1)]
    if not all(zones):
        return
    words = [vector(blob, z[0]) for z in zones]
    if not all(words):
        return
    order = (frame.slot, 1 - frame.slot)
    identities = ((frame.cid, frame.prestige), (frame.ally, frame.ally_p))
    pair = tuple(_score(words[i], cid, peaks, i, p) for (cid,p), i in zip(identities, order))
    context = tuple(sample(words[i],cid,i,data) for (cid,_),i in zip(identities,order))
    tags = tuple(tag(h) for h in handles)
    # 旧版拦截算法只供离线对照。实机 ACT 不再解包额外 13 个槽。
    if not audit_waves:
        return Raw(pair, tags, (), context)
    slots = _enemy(blob, zones[-1][0])
    groups = tuple(tuple(sum(s[k] + s[k+1] for s in slots[i:i+2]) for k in (0, 2))
                   for i in (0, 2)) if slots else ()
    killed = tuple((words[i][38], words[i][43]) for i in order)
    support = _support(data, extra_units, invalid)
    return Raw(pair, tags, groups, context, (killed, slots), support)


def _support(data, extra_units, invalid):
    # 清场气泡不应为侦测单位滞留，ACT 的计分则要与录像口径一致。
    kinds = ("Observer", "Overseer", "Queen", "InfestorBurrowed", "LurkerMPBurrowed")
    if invalid is None or any(("unit", name) in invalid for name in kinds):
        return None
    if data is not None and not isinstance(data, dict):
        return None
    tables = (((data or {}).get("unit"), 0, 4), (extra_units, 4, 2))
    if any(t is not None and not isinstance(t, dict) for t, _, _ in tables):
        return None
    # 两表是独立的物理槽位。主表没有该兵种也不能把附表的第五、六槽前移。
    result = []
    for name in kinds:
        for table, start, width in tables:
            if table is None or name not in table:
                continue
            rows = table[name]
            if not isinstance(rows, (list, tuple)) or len(rows) != width:
                return None
            for i in (width - 2, width - 1):
                row = rows[i]
                if (not isinstance(row, (list, tuple)) or not row
                        or type(row[0]) is not int or not 0 <= row[0] <= 65535):
                    return None
                result.append((start + i, name, row[0]))
    return tuple(result)


class Session:
    """只接受经 SyncUI 校验过的同一局快照。缺帧不制造 0，不借用上局的计分。"""
    def __init__(self):
        self.points = []
        self.tags = self.players = None
        self.title = ""
        self.peak = MinutePeak()
        self.estimate = Estimate(), Estimate()
        self.spawns = ()

    def observe(self, frame, title, events):
        raw = getattr(frame, "act", None)
        if (not raw or frame.lines is None or frame.slot not in (0, 1)
                or not frame.cid or not frame.ally or frame.t < 0 or frame.t > 21600):
            return False
        players = ((frame.cid, frame.prestige), (frame.ally, frame.ally_p))
        if self.tags and self.tags != raw.tags:
            return False
        if self.players:
            for (c, p), (new_c, new_p) in zip(self.players, players):
                if c != new_c or (p is not None and new_p is not None and p != new_p):
                    return False
            players = tuple((c, p if p is not None else old[1])
                            for (c, p), old in zip(players, self.players))
        previous = self.points[-1] if self.points else None
        if previous and (frame.t <= previous.t or any(a.killed < b.killed
                             for a, b in zip(raw.pair, previous.pair))):
            return False
        name = title_of(title)
        if self.title and name and name != self.title:
            # 手工校正地图只影响录像配对用的波表。全图歼敌与地图无关。
            self.spawns = ()
        self.title = name or self.title
        self.players, self.tags = players, raw.tags
        if events:
            self.spawns = tuple(sorted(set(e.get("spawn", e["t"]) for e in events
                                if e.get("wave") and not e.get("window"))))
        peaks = self.peak.push(frame.t, tuple(s.killed for s in raw.pair))
        def updated(i, s):
            old = previous.pair[i] if previous else None
            s = self.estimate[i].update(players[i], s, raw.context[i], frame.t)
            corrected = old and (old.uncertain or old.raw is None or
                                 (s.raw is not None and old.raw > s.raw) or
                                 (old.buildings is not None and s.buildings is not None
                                  and old.buildings > s.buildings))
            return replace(s, stops=None, burst=peaks[i], uncertain=bool(s.uncertain or corrected))
        pair = tuple(updated(i, s) for i, s in enumerate(raw.pair))
        self.points.append(Point(frame.t, pair))
        return True

    def snapshot(self):
        if self.points:
            return Match(self.title or "未知地图", self.players, tuple(self.points))
