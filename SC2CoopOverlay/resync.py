"""局内校准。游戏秒是唯一时钟，丢包不会给旧读数续期。"""

from dataclasses import replace

from army import FORMS, MENGSK_P2
from spear import RATE, STALE


def conflicts(owner, frame):
    if not (owner and frame.cid):
        return False
    cid, slot = owner
    return frame.cid != cid or (frame.slot is not None and frame.slot != slot)


class Calibration:
    def __init__(self):
        self.identity = None
        self.power = None
        self.check = None
        self.pending = None
        self.interrupted = None
        self.royal_guard_slots = set()

    def pin(self, owner):
        """本人首次核实时清掉之前抢先到达的异槽样本，保留同槽的待同步帧。"""
        for key in ("pending", "interrupted"):
            frame = getattr(self, key)
            if frame and conflicts(owner, frame):
                setattr(self, key, None)

    def defer(self, frame, now, interrupted=False):
        """文件可能领先 /game 一次轮询。在游戏时钟追上之前，保留最新一帧。"""
        if (
            type(frame.t) not in (int, float)
            or not max(0, now - STALE) <= frame.t <= now + 2 * STALE
        ):
            return True
        if frame.t > now + 8:
            if interrupted and (
                self.interrupted is None or self.interrupted.t < frame.t
            ):
                self.interrupted = frame
            return True
        if frame.t <= now:
            return False
        if self.pending is None or self.pending.t < frame.t:
            self.pending = frame
        return True

    def pop(self, now):
        ready = []
        for key in ("pending", "interrupted"):
            frame = getattr(self, key)
            if frame and frame.t <= now:
                setattr(self, key, None)
                if now - frame.t <= STALE:
                    ready.append(frame)
        return max(ready, key=lambda frame: frame.t, default=None)

    def _plausible(self, prev, t, energy, cap):
        at, last, maximum = prev
        # 只对固定回能的亚顿之矛使用上界。允许 1 点取整或起始误差。
        return cap == maximum and energy <= last + (t - at) * RATE + 1

    def review(self, frame):
        """只在本局已核实的槽位内比较相邻读数。"""
        if frame.lines is None or not frame.cid or frame.prestige not in range(4):
            return frame
        if frame.cid == "Mengsk" and frame.slot in (0, 1):
            # P2 有专属记录，P0 却可能只是整行威望丢失。同一局不能更换威望。
            if frame.prestige == 2:
                self.royal_guard_slots.add(frame.slot)
            elif frame.slot in self.royal_guard_slots:
                # 本帧已经按低人口折算，不能直接沿用。无卫队或全灭的确切读数仍有效。
                if (
                    frame.troops
                    and any(frame.troops.supply)
                    and (
                        frame.army_rows is None
                        or any(FORMS.get(k, k) in MENGSK_P2 for k in frame.army_rows)
                    )
                ):
                    return replace(
                        frame,
                        prestige=2,
                        troops=None,
                        status=frame.status + " · 卫队人口待复核",
                    )
                return replace(frame, prestige=2)
            return frame
        # 突然降能可由施法解释。异常上跳先搁置，下一独立样本证实才采纳。
        sample = (
            frame.spear
            if frame.cid == "Artanis"
            else frame.eclipse
            if frame.cid == "Vorazun"
            else None
        )
        if not sample or sample.energy is None or sample.maximum is None:
            return frame
        identity = (frame.cid, frame.slot, frame.prestige)
        if self.identity != identity:
            self.identity, self.power, self.check = identity, None, None
        current = frame.t, sample.energy, sample.maximum
        if (
            self.power
            and 0 < frame.t - self.power[0] <= STALE * 2
            and not self._plausible(self.power, *current)
            and not (
                self.check
                and 0 < frame.t - self.check[0] <= STALE
                and self._plausible(self.check, *current)
            )
        ):
            self.check = current
            reason = frame.status + " · 能量跳变待复核"
            if frame.cid == "Artanis":
                return replace(frame, spear=None, status=reason)
            # 时停不消耗能量，保留独立实测的冷却和兵种计数。
            return replace(
                frame, eclipse=replace(sample, energy=None, maximum=None), status=reason
            )
        self.power, self.check = current, None
        return frame
