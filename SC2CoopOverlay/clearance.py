"""仅估计是否收起战术气泡，不改变红点预警、游戏时钟或攻防。"""

from collections import deque

from balance import GUIDANCE_LIMIT

# 编队表中的名称与关键帧的单位 ID 不总是相同。只补已知战斗形态，
# 不把菌毯肿瘤等非作战单位纳入清场判断。
FORMS = {
    "Aberration": ("InfestedAbomination", "InfestedAbominationBurrowed"),
    "Arbiter": ("ArbiterMP",),
    "Baneling": ("BanelingBurrowed",),
    "BroodQueen": ("QueenClassic",),
    "Corsair": ("CorsairMP",),
    "Hellbat": ("HellionTank",),
    "Hydralisk": ("HydraliskBurrowed",),
    "Liberator": ("LiberatorAG",),
    "Lurker": ("LurkerMP", "LurkerBurrowed"),
    "Roach": ("RoachBurrowed",),
    "SiegeTank": ("SiegeTankSieged",),
    "SwarmHost": ("SwarmHostMP", "SwarmHostBurrowedMP", "SwarmHostBurrowed"),
    "Ultralisk": ("UltraliskBurrowed",),
    "Viking": ("VikingFighter", "VikingAssault"),
    "Warhound": ("WarHound",),
    "WidowMine": ("WidowMineBurrowed",),
    "Zergling": ("ZerglingBurrowed",),
}


def sample(data, comps, invalid=()):
    # 常规进攻槽位分别取当前数量和历史峰值，不把我方、队友算进去。
    names = {name for c in comps for name in c["units"]}
    names.update(form for name, forms in FORMS.items() if name in names for form in forms)
    # records 会删除冲突行。若该兵种是本波首次出现，比较前后键集合
    # 也看不出缺失。空表让 observe 跳过此帧，不能把它当作在场数为零。
    if any(
        kind == "unit" and (name in names or name.startswith("Hybrid"))
        for kind, name in invalid
    ):
        return {}
    names.update(k for k in data["unit"] if k.startswith("Hybrid"))
    return {
        (i, k): (data["unit"][k][i][0], data["created"][k][i])
        for k in names
        if k in data["created"] and k in data["unit"]
        for i in (2, 3)
    }


class Tracker:
    def __init__(self):
        self.samples = deque(maxlen=5)
        self.closed = None
        self._closed_bases = set()
        self._closed_times = set()

    def observe(self, name, t, counts):
        if counts and (not self.samples or t > self.samples[-1][1]):
            self.samples.append((name, t, counts))

    def dismiss(self, key, events=()):
        """记录同一张卡上的各路和已被它取代的旧波，校时不能翻回更早的红点。"""
        self.closed = key
        name, start = key
        group = {
            (name, e.get("base", e["t"])) for e in events
            if e.get("wave", True) and e["t"] <= start
        }
        if group:
            self._closed_bases.update(group)
        else:
            # 兼容只提供时刻的调用，不把显示秒数误当成别的原始波次。
            self._closed_times.add(key)

    def rearm(self, name, base, old_time):
        """独立任务钟确认未出兵时，撤销这一波错误的提前收起。"""
        self._closed_bases.discard((name, base))
        self._closed_times.discard((name, old_time))
        if self.closed == (name, old_time):
            self.closed = None

    def is_closed(self, name, wave):
        return (
            (name, wave.get("base", wave["t"])) in self._closed_bases
            or (name, wave["t"]) in self._closed_times
        )

    def active(self, name, wave, now, events=()):
        if not wave:
            return False
        start = wave["t"]
        key = name, start
        if self.is_closed(name, wave) or not 0 <= now - start < GUIDANCE_LIMIT:
            return False
        born = wave.get("spawn", start)
        before = [
            (t, s) for m, t, s in self.samples if m == name and born - 31 <= t <= born
        ]
        after = [(t, s) for m, t, s in self.samples if m == name and start + 4 <= t <= now]
        if before and after:
            # 出兵同秒的关键帧可能已含新部队，也可能刚清掉旧兵。
            # 有前一帧时取两者较低的在场数，峰值则从前一帧开始核对。
            at, base = before[-1]
            if at == born and len(before) > 1:
                current = base
                at, previous = before[-2]
                if not previous.keys() <= current.keys():
                    return True
                base = {
                    k: (min(alive, current[k][0]), peak)
                    for k, (alive, peak) in previous.items()
                }
            latest, cur = after[-1]
            # 第二个计数在相同兵种反复出场时可能停在历史峰值。
            # 也比较集结到现在的在场数变化，缺行或计数回退不能据此报清场。
            middle = [s for m, t, s in self.samples if m == name and at < t <= now]
            if base.keys() <= cur.keys() and all(
                s.keys() <= cur.keys() for s in middle
            ):
                added = {
                    k
                    for s in middle
                    for k, (alive, peak) in s.items()
                    if alive > base.get(k, (0, 0))[0] or peak > base.get(k, (0, 0))[1]
                }
                emptied = False
                if name in ("往日神庙-A", "往日神庙-B") and any(
                    e.get("wave") and 0 < born - e.get("spawn", e["t"]) <= 60
                    for e in events
                ):
                    # 相隔不超过两帧时，上一波残兵可能抬高基线。数量有变的兵种
                    # 仍多于此前守军，就先保留卡片。不把始终不动的守军算成本波。
                    if any(
                        alive > earlier.get(k, (0, 0))[0]
                        for m, t, earlier in self.samples
                        if m == name and at - 60 <= t < at
                        for k, (alive, _) in cur.items()
                        if alive and (k in added or alive < base.get(k, (0, 0))[0])
                    ):
                        return True
                    # 连续小波可能全程低于上波峰值。整个已知敌军表从有兵变为
                    # 零也可核实收起，仍须通过缺行、峰值回退和显示时限检查。
                    emptied = any(n for n, _ in base.values()) and not any(
                        n for n, _ in cur.values()
                    )
                    # 小型空投可能两帧间就被清光。只接受已分支校时的空投，
                    # 前后两张完整表均为零，且同局最近确实见过战斗单位。
                    if (
                        not added and "空投" in wave.get("label", "")
                        and any("spawn" in e for e in events)
                        and latest - start >= 15 and latest - at <= 31
                        and cur == base and not any(n for n, _ in cur.values())
                    ):
                        emptied = any(
                            m == name and at - 90 <= t < at
                            and any(n for n, _ in s.values())
                            and all(k in cur and cur[k][1] >= peak for k, (_, peak) in s.items())
                            for m, t, s in self.samples
                        )
                if (
                    (added or emptied)
                    and all(cur[k][0] <= base.get(k, (0, 0))[0] for k in added)
                    # 集结时可能已经创下新峰值。回退到基线以上同样不可靠。
                    and all(
                        cur[k][1] >= peak
                        for snapshot in (base, *middle)
                        for k, (_, peak) in snapshot.items()
                    )
                ):
                    self.dismiss(key, events or (wave,))
                    return False
        return True
