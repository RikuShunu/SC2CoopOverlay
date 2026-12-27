"""只复核 P0、P1、P2 冲锋队的掉枪事件。P3 殉爆已在原始计分中。"""

from collections import Counter

WEAPONS = {
    b"TrooperMengskWeaponImprovedPickup": "TrooperMengskImproved",
    b"TrooperMengskWeaponFlamethrowerPickup": "TrooperMengskFlamethrower",
    b"TrooperMengskWeaponAAPickup": "TrooperMengskAA",
}


def _tag(e):
    return e["m_unitTagIndex"], e["m_unitTagRecycle"]


class Recoveries:
    def __init__(self, player):
        self.player = player
        self.dropped = {}
        self.new = set()
        self.picked = self.refunds = 0
        self.unclear = False

    def observe(self, tick, group, units):
        """掉落必须能追溯到同帧被击杀的持枪兵。换装、主动丢弃和其他玩家的枪不计。"""
        dead = {_tag(e): e.get("m_killerPlayerId") for e in group if e["_eventid"] == 2}
        changes = Counter()
        for e in group:
            if e["_eventid"] == 4:
                who = units.get(_tag(e))
                if who and who[0] == self.player and not who[5] and who[1] == "TrooperMengsk":
                    changes[e["m_unitTypeName"].decode("ascii", "ignore")] += 1
            if e["_eventid"] != 1 or e.get("m_controlPlayerId") != self.player:
                continue
            kind = WEAPONS.get(e["m_unitTypeName"])
            if not kind:
                continue
            src = e.get("m_creatorUnitTagIndex"), e.get("m_creatorUnitTagRecycle")
            troop = units.get(src)
            if (not troop or troop[0] != self.player or troop[1] != kind or troop[5]
                    or not dead.get(src) or dead[src] in (1, 2)):
                continue
            key = _tag(e)
            self.dropped[key] = tick, kind
            self.new.add(key)
        for key, killer in dead.items():
            if key not in self.dropped:
                continue
            start, kind = self.dropped.pop(key)
            if killer == self.player and tick - start == 4800:
                # 录像里同槽武器恰好存留 300 游戏秒，返还部分购买费用。
                self.refunds += 1
            elif killer is None and changes[kind]:
                changes[kind] -= 1
                self.picked += 1
            else:
                self.unclear = True

    def settle(self, minerals):
        # 只有这一段的原始战损确实包含持枪兵全价，才承认这些回收记录。
        if minerals < len(self.new)*200:
            for key in self.new:
                self.dropped.pop(key, None)
            self.unclear = True
            credit = 0
        else:
            credit = self.picked*160 + self.refunds*120
        self.new.clear()
        self.picked = self.refunds = 0
        return credit, self.unclear or bool(self.dropped)
