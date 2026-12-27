"""Per-match tracking only. Samples arrive at roughly 30 game-second intervals."""

from collections import deque

LOSS_SUPPLY = 20  # 本人接敌前后净减的作战人口，含临界值
ARTANIS_LOSS_SECONDS = 4  # 驾驶舱彩蛋
SWANN_LOSS_SECONDS = 4

RESERVES = {
    "军团士兵": ("ZealotPurifier", "FenixKaldalisZealot"),
    "使徒": ("AdeptFenix", "FenixTalisAdept"),
    "不朽者": ("Immortal", "FenixTaldarinImmortal"),
    "巨像": ("ColossusPurifier", "FenixWarbringerColossus"),
    "侦察机": ("Scout", "FenixMojoScout"),
    "航母": ("Carrier", "FenixClolarionCarrier"),
}


def reserves(units, me):
    result = {}
    for label, (base, champion) in RESERVES.items():
        if base in units and champion in units and units[champion][me][0] == 1:
            count = units[base][me][0]
            if 0 <= count <= 100:
                result[label] = count
    return result


class Loss:
    def __init__(self):
        self.history = deque(maxlen=5)
        self.shown = set()
        self.until = 0
        self.identity = None

    def observe(self, name, frame, events):
        if not frame.cid or not frame.troops or frame.hostile is None:
            return
        t = frame.t
        identity = (name, frame.cid)
        if self.identity != identity:
            self.history.clear()
            self.until = 0
            self.identity = identity
        # 斯托科夫的限时步兵会自然消亡。净战损只比较可靠的常驻部队。
        supply = frame.troops.supply
        total = sum(supply[1:]) if frame.cid == "Stukov" else sum(supply)
        if not 0 <= total <= 200:
            return
        rows = getattr(frame, "army_rows", None)
        if not frame.hostile:
            # 开局稀疏表里可能还没有敌军行。只保留已核实的本人战前基线，
            # 本帧不能独立证明接敌或战损。
            if rows:
                self.history.append((t, total, rows))
            return
        for e in reversed(events):
            s = e["t"]
            if not e["wave"] or not 2 <= t - s <= 65:
                continue
            pre = next(
                (
                    (v, keys)
                    for at, v, keys in reversed(self.history)
                    if 0 <= s - at <= 35
                ),
                None,
            )
            # 在场数量变为 0 是有效信息。整行消失时无法确认，等下一帧再比较。
            if pre is None:
                continue
            initial, initial_rows = pre
            if initial_rows is not None and (
                rows is None or not initial_rows.issubset(rows)
            ):
                continue
            # 手动校时和局内重新对齐可能改变 t，仍是同一波。
            key = (name, e.get("base", s))
            if initial - total >= LOSS_SUPPLY and key not in self.shown:
                duration = {
                    "Artanis": ARTANIS_LOSS_SECONDS,
                    "Swann": SWANN_LOSS_SECONDS,
                    "Vorazun": 4,
                    "Stukov": 4,
                }
                self.until = t + duration.get(frame.cid, 12)
                self.shown.add(key)
                # 同一次损失不能在相邻的空投波次上反复触发。
                self.history.clear()
                break
        self.history.append((t, total, rows))
