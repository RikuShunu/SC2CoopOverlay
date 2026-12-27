"""局内主力拦截。只用已经送达的同步帧，不读录像、不按全图击杀占比分波。"""

from dataclasses import dataclass, field

from act_wave_replay import VALUES
from act_wave_units import HYBRID_MINERALS, increase, minimum_losses, population, price, verified_drop
from waveclock import lane
from wave_radar import bearings


def _diff(before, after):
    return tuple(y - x for x, y in zip(before, after))


@dataclass(frozen=True)
class Sample:
    t: float
    score: tuple
    made: int
    lost: int
    alive: dict
    # 双方击杀分项、全部非玩家槽的生产与损失。没有分项时只能核算严格相等的旧格式。
    kills: tuple
    slots: tuple
    offset: int

    def attack(self, first):
        return tuple(n for row in self.slots[self.offset:self.offset+2] for n in row[first:first+2])


def _read(frame, molten):
    raw = frame.act
    counts = frame.molten_hostile if molten else frame.hostile
    index = int(molten)
    support = getattr(raw, "support", ())
    if not counts or support is None or len(raw.enemy) <= index:
        return
    kills, slots = getattr(raw, "components", ()) or ((), ())
    current = Sample(frame.t, tuple(s.killed for s in raw.pair), *raw.enemy[index],
                     population(counts, support, 2 + index*2), kills, slots, index*2)
    if kills or slots:
        if (len(slots) != 13 or any(len(s) != 4 or min(s) < 0 for s in slots)
                or len(kills) != 2 or any(len(k) != 2 or min(k) < 0 for k in kills)
                or tuple(map(sum, kills)) != current.score
                or sum(current.attack(0)) != current.made or sum(current.attack(2)) != current.lost):
            return
    return current


def _continuous(a, b):
    if (not 0 < b.t - a.t <= 38 or a.offset != b.offset or bool(a.slots) != bool(b.slots)
            or b.made < a.made or b.lost < a.lost or min(_diff(a.score, b.score)) < 0
            or not a.alive.keys() <= b.alive.keys()):
        return False
    if not b.slots:
        return True
    # 每个同步区间分别验矿、气。玩家以外的击杀、归属变化及缺槽不能靠下一帧抵消。
    if any(min(_diff(x, y)) < 0 for x, y in zip(a.slots, b.slots)):
        return False
    for r in (0, 1):
        kills = [y[r]-x[r] for x, y in zip(a.kills, b.kills)]
        if min(kills) < 0 or sum(kills) != sum(y[r+2]-x[r+2] for x, y in zip(a.slots, b.slots)):
            return False
    return True


def _costs(a, b, target_parts):
    """每帧按矿、气分开求双方在进攻槽的下界和上界。"""
    losses = _diff(a.attack(2), b.attack(2))
    for r in (0, 1):
        target = sum(losses[i] for i in (r, r+2) if target_parts[i])
        mine, ally = (y[r]-x[r] for x, y in zip(a.kills, b.kills))
        for i, (own, other) in enumerate(((mine, ally), (ally, mine))):
            yield i, r, max(0, target - other), min(target, own)


@dataclass
class Group:
    key: int
    start: float
    frames: list
    # 前波刚交接时，第一帧的战果已属于前波。无从分割时仅跟踪可见兵种。
    handoff: bool = False
    isolated: bool = True
    # 有同槽驻军或瞬清难区分时，记录首次领先者，下一帧仍足以过半才结算。
    pending: int | None = None
    added: dict = field(init=False)
    visible: int = field(init=False)
    worth: int = field(init=False)

    def __post_init__(self):
        base, born = self.frames
        self.worth = born.made - base.made
        self.added = increase(base.alive, born.alive)
        self.visible = sum(price(self.added, base.offset))

    def _bounds(self, start):
        base, born, end = self.frames[0], self.frames[1], self.frames[-1]
        if not end.slots:
            exact = _diff(self.frames[start].score, end.score)
            if end.lost-self.frames[start].lost == self.worth == sum(exact):
                return exact, False
            return
        production = _diff(base.attack(0), born.attack(0))
        losses = _diff(self.frames[start].attack(2), end.attack(2))
        # 只分配确实生产过该资源的槽。另一槽即使同时被清掉，也不属于这批。
        excess = tuple(n if production[i] else 0 for i,n in enumerate(_diff(production, losses)))
        if min(excess) < 0:
            return
        # 假设所有顺手清营的击杀都归给同一人，看扣完之后谁还能独自超过整波的一半。
        floors = [[0, 0], [0, 0]]
        for a, b in zip(self.frames[start:], self.frames[start+1:]):
            for i, r, lower, _ in _costs(a, b, production):
                floors[i][r] += lower
        scores = tuple(sum(max(0, row[r] - sum(excess[r::2])) for r in (0, 1)) for row in floors)
        return scores, any(excess)

    def settle(self, new_batch):
        base, born, end = self.frames[0], self.frames[1], self.frames[-1]
        # 混合体不参加录像排名。空中混合体在部队计分中可能占到 600 矿，先预留。
        uncertain = max(0, self.worth - self.visible - (born.lost - base.lost),
                        sum(n*HYBRID_MINERALS for k, n in self.added.items()
                            if isinstance(k, tuple) and k[1] == "HybridNemesis"))
        # 例如新增 4 名使徒外还有 100 矿生产，不能把消失的那 100 矿也当成使徒。
        unseen = self.worth - self.visible
        if self.visible and 0 < unseen < min(VALUES[k[1]] for k in self.added if k[1] in VALUES):
            uncertain = max(uncertain, unseen)
        starts = (1,) if self.handoff else ((0, 1) if self.visible == self.worth else (0,))
        for start in starts:
            result = self._bounds(start)
            if not result:
                continue
            scores, mixed = result
            if max(scores)*2 <= self.worth + (uncertain if end.slots else 0):
                continue
            if (end.slots and self.added and not self.handoff
                    and self.worth == self.visible and len(self.added) == 1
                    and all(end.alive[k] >= q for k, q in self.added.items())):
                # 驻军与整批新增部队同种、同槽时，单次等额击杀仍然可能只是清营。
                return
            if mixed:
                if ((self.visible*2 < self.worth and (self.added or self.pending is None))
                        or (start and not self.handoff)):
                    continue
                if self.pending is None:
                    if new_batch:
                        continue
                    # 同槽还有驻军损失。再等一帧，把随后可能的残兵也纳入最坏情况。
                    self.pending = int(scores[1] > scores[0])
                    return
            if self.pending is None or self.pending == int(scores[1] > scores[0]):
                return scores

    def by_units(self):
        """重叠时另作核对。只用第一次看见本批之后的减员，不挪用更早的战果。"""
        base, born, end = self.frames[0], self.frames[1], self.frames[-1]
        if not end.slots or self.visible*2 <= self.worth or len(self.frames) < 3:
            return
        later = end.made > born.made
        remaining = any(end.alive[k] > base.alive.get(k, 0) for k in self.added if k[1] in VALUES)
        if remaining and (not later or end.t-self.start < 120):
            return
        # 爆虫自爆可能减少在场数却不计入歼敌。下方证明完全排除爆虫本身。
        if end.lost-base.lost < self.worth and (remaining or not any(k[1] == "Baneling" for k in self.added)):
            return
        units, gone = minimum_losses(self.added, end.alive, base.offset, later)
        if sum(gone)*2 <= self.worth or sum(gone) > self.worth:
            return
        produced = _diff(base.attack(0), born.attack(0))
        lost = _diff(born.attack(2), end.attack(2))
        if any(n > min(p, d) for n, p, d in zip(gone, produced, lost)):
            return
        possible = [[0, 0], [0, 0]]
        for a, b in zip(self.frames[1:], self.frames[2:]):
            if a.made == b.made and all(b.alive[k] >= a.alive[k] for k in units):
                continue
            for i, r, _, upper in _costs(a, b, gone):
                possible[i][r] += upper
        scores = tuple(sum(max(0, sum(gone[r::2]) - row[r]) for r in (0, 1))
                       for row in reversed(possible))
        if 2*max(scores) > self.worth and sum(scores) <= self.worth:
            return scores


def _eligible(title, events, left, right, seen):
    # 同秒多路在录像也合并为一波。临界帧满足出兵时间但兵还没刷出来时，
    # 留给下一帧再核。不把集结结束、红点亮起的时间当成部队出生时间。
    times = {}
    for e in events:
        if not e.get("wave"):
            continue
        at, key = e.get("spawn", e["t"]), e.get("base", e["t"])
        if key in seen or not left - 4 < at < right - .05:
            continue
        if e.get("window"):
            return
        times.setdefault(at, set()).add(key)
    if len(times) != 1:
        return
    at, keys = next(iter(times.items()))
    # 护航链的相邻批次有时共用同一采样区间。不要把两批归在同一人名下。
    if title == "机会渺茫" and any(e.get("wave") and 0 < abs(e.get("spawn", e["t"])-at) <= 32
                                 for e in events):
        return
    if title == "熔火危机" and min(keys) >= 540:  # 后段为预估时刻，空投和驻军补员会重叠
        return
    return at, keys


class Intercepts:
    def __init__(self):
        self.last = None
        self.edge = None
        self.title = None
        self.pending = []
        self.seen = set()
        self.count = [0, 0]
        # 局内只用估算下界判断哪方领先。确切的双方波内分值留给录像。
        self.confirmed = []
        self.method = {}

    def observe(self, title, frame, events):
        if title and self.title and self.title != title:
            self.__init__()
        self.title = title or self.title
        now = _read(frame, title == "熔火危机") if title and events else None
        last, self.last = self.last, now
        if not last or not now or not _continuous(last, now):
            self.pending.clear()
            self.edge = None
        else:
            self._step(title, last, now, events)
        return tuple(self.count) if self.confirmed else (None, None)

    def _credit(self, group, scores, method):
        self.count[int(scores[1] > scores[0])] += 1
        self.confirmed.append((group.start, group.frames[-1].t, *scores))
        self.method[group.start] = method

    def _advance(self, g, now, fresh):
        """返回本次是否结算，避免两组重复使用交接时的同一份战果。"""
        base, last = g.frames[0], g.frames[-1]
        growth = now.made - last.made
        g.frames.append(now)
        if g.pending is not None:
            result = g.settle(False)
            if result:
                self._credit(g, result, "verified")
            return True
        if g.isolated and now.t-g.start <= 120:
            above = increase(base.alive, now.alive)
            # 单位仍在场时不能只凭价值相等结算，驻军被清掉也能产生相同分数。
            transfer = (growth and fresh and _diff(last.attack(0), now.attack(0)))
            closed = not above
            if transfer:
                closed = all(n <= inc for n, inc in zip(price(above, base.offset), transfer))
            if closed and (not growth or fresh):
                result = g.settle(bool(growth))
                if result:
                    self._credit(g, result, "handoff" if growth else "score")
                    return True
            if growth or (not above and now.lost-base.lost >= g.worth):
                g.isolated = False
        result = g.by_units()
        if result:
            self._credit(g, result, "units")
            return True
        return False

    @staticmethod
    def _opposite(base, last, now):
        first = _diff(base.attack(0), last.attack(0))
        second = _diff(last.attack(0), now.attack(0))
        return not any(sum(first[i:i+2]) and sum(second[i:i+2]) for i in (0, 2))

    @staticmethod
    def _second_route(start, last, now, events):
        # 红点恰在两次同步之间，第一帧只有一路。必须有明确的多路预告，并且新增兵力
        # 全在另一进攻槽，才能合并；“左或右”只有一个候选来向，不能替代“左＋右”。
        directions = {name for e in events if e.get("wave") and e.get("spawn", e["t"]) == start
                      for name, guess, _ in bearings(lane(e)) if not guess}
        return len(directions) >= 2 and sum(increase(last.alive, now.alive).values()) >= 2

    def _step(self, title, last, now, events):
        worth = now.made - last.made
        fresh = _eligible(title, events, last.t, now.t, self.seen) if worth >= 100 else None
        # 正好踩在出兵秒或早了几帧时，首次增兵可能落在上一个区间。
        # 只留前一段无其它波次的快照，防止只把后到的一路当作整波。
        edge, self.edge = self.edge, None
        split = False
        if now.slots and worth:
            if edge and fresh and -.05 <= fresh[0]-last.t <= 4 and self._opposite(edge, last, now):
                split = True
            if not any(e.get("wave") and last.t-4 < e.get("spawn", e["t"]) < now.t-.05 for e in events):
                self.edge = last
        handoff, separate = False, True
        for g in self.pending[:]:
            if now.t-g.start > 150:
                self.pending.remove(g)
                continue
            if (worth and not fresh and g.pending is None and len(g.frames) == 2
                    and last.t-g.start <= 4 and now.slots):
                self.pending.remove(g)
                if (not g.handoff and self._opposite(g.frames[0], last, now)
                        and self._second_route(g.start, last, now, events)):
                    self.pending.append(Group(g.key, g.start, [g.frames[0], now]))
                continue
            was_open = g.isolated and g.pending is None
            finished = self._advance(g, now, fresh)
            if finished:
                self.pending.remove(g)
            if was_open and worth:
                handoff = finished and self.method.get(g.start) == "handoff"
                separate = handoff
        if not fresh:
            return
        when, keys = fresh
        self.seen.update(keys)
        if split:
            if (separate and not handoff and sum(increase(edge.alive, last.alive).values()) >= 2
                    and self._second_route(when, last, now, events)):
                self.pending.append(Group(min(keys), when, [edge, now]))
            return
        inc = _diff(last.attack(0), now.attack(0))
        single = inc and (not sum(inc[:2]) or not sum(inc[2:]))
        group = Group(min(keys), when, [last, now], handoff, separate)
        if single and worth < 300 and last.made > last.lost:
            # 单槽有驻军时，零星补员不能当成红点。整组小波只允许按兵种下界证明。
            if (not separate or handoff or now.lost != last.lost or len(group.added) != 1
                    or sum(group.added.values()) < 4 or increase(now.alive, last.alive)
                    or price(group.added, last.offset) != inc):
                return
            group.isolated = False
        if title == "熔火危机" and group.key == 360 and group.visible != worth:
            return
        if sum(group.added.values()) >= 2:
            self.pending.append(group)
        elif separate and not handoff and worth >= 300 and not group.added:
            self._instant(group, inc, single)

    def _instant(self, group, production, single):
        """一帧内秒清。若双方都在作战或夹杂清营，再等一帧核实。"""
        before, after = group.frames
        extra = increase(after.alive, before.alive)
        if not extra:
            if single or after.lost - before.lost != group.worth:
                return
            scores = group.settle(False)
            if scores and min(scores) and before.made > before.lost:
                group.pending = int(scores[1] > scores[0])
                self.pending.append(group)
            elif scores:
                self._credit(group, scores, "instant")
            return

        # 驻军减员必须恰好解释超出产值的每一项。排除一台高价单位和零星补员。
        if not production or (single and (group.worth <= HYBRID_MINERALS or group.worth in VALUES.values())):
            return
        losses = _diff(before.attack(2), after.attack(2))
        if verified_drop(extra, before.offset) != _diff(production, losses):
            return
        candidate = group._bounds(0)
        if candidate and max(candidate[0]) == group.worth:
            group.pending = int(candidate[0][1] > candidate[0][0])
            self.pending.append(group)
