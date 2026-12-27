"""独立于进攻波的防核提示。只报告同一敌方的幽灵和核弹同时在场。"""

from dataclasses import dataclass
from math import isfinite

STALE = 45
BURST = 8


@dataclass(frozen=True)
class Contact:
    slot: int
    ghosts: int
    nukes: int
    trained: int
    stock: int


def sample(data, invalid=(), *, extra_units=None):
    """None 表示读数不完整，空元组才表示本次已排除同槽威胁。"""
    contacts = []
    for slot in range(2, 6 if extra_units is not None else 4):
        values = []
        for name in ("Ghost", "Nuke"):
            if ("unit", name) in invalid:
                return None
            rows = data["unit"].get(name)
            made = data["created"].get(name)
            if not rows or not made or len(rows) != 4 or len(made) != 4:
                return None
            if slot < 4:
                current = rows[slot][0]
                total = made[slot]
            else:
                extra = extra_units.get(name)
                if not extra or len(extra) != 2:
                    return None
                current, total = extra[slot - 4]
            if not (0 <= current <= 256 and 0 <= total < 65535):
                return None
            if not current:
                break
            values.append((current, total))
        if len(values) == 2:
            (g, trained), (n, stock) = values
            contacts.append(Contact(slot, g, n, trained, stock))
    return tuple(contacts)


class Tracker:
    """风险持续时保留角标。首次备弹或增援才短暂插话，绝不据此声称已发射。"""

    def __init__(self):
        self.at = -1
        self.last_seen = -1
        self.contacts = {}
        self.until = -1

    def observe(self, t, contacts):
        if not isfinite(t) or t < 0 or t <= self.last_seen:
            return
        self.last_seen = t
        # 缺帧不能视为已消除威胁，也不能刷新 8 秒气泡或 45 秒角标。
        if contacts is None:
            return
        old = self.contacts
        self.contacts = {row.slot: row for row in contacts}
        if not self.contacts:
            self.until = -1
        elif t - self.at > STALE or any(
            i not in old
            or c.trained > old[i].trained
            or c.stock > old[i].stock
            or c.ghosts > old[i].ghosts
            or c.nukes > old[i].nukes
            for i, c in self.contacts.items()
        ):
            self.until = t + BURST
        self.at = t

    def level(self, now):
        if not self.contacts or not 0 <= now - self.at <= STALE:
            return 0
        return 2 if now < self.until else 1
