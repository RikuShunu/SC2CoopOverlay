"""攻防提醒。预计时间只报「快好了」。满级以本人连续两份有效记录为准。"""

from dataclasses import dataclass

# 对照 data/upgrade_rules.json。部队分组不同的项目保留本来的名称。
NAMES = {
    "ground_attack": "地面攻击",
    "ground_armor": "地面防御",
    "shield": "等离子护盾",
    "air_attack": "空中攻击",
    "air_armor": "空中防御",
    "infantry_attack": "步兵武器",
    "infantry_armor": "步兵护甲",
    "vehicle_attack": "车船武器",
    "vehicle_armor": "车船护甲",
    "melee_attack": "近战攻击",
    "missile_attack": "远程攻击",
    "attack": "武器",
    "armor": "护甲",
    "life_armor": "生命护甲",
    "imperial_attack": "帝国武器",
    "imperial_armor": "帝国护甲",
}
PAIRS = {
    "ground": "地面攻防",
    "air": "空中攻防",
    "infantry": "步兵攻防",
    "vehicle": "车船攻防",
    "imperial": "帝国攻防",
    "": "攻防",
}
MAX_GAP = 32  # 通常每 30 游戏秒采一次。跨过一个采样点的重连不补播。
LIFETIME = 8


def tag(cid, tid):
    if tid == "defense":
        tid = "life_armor" if cid == "Tychus" else "armor"
    if cid == "Mengsk":
        return "imperial_" + tid
    return tid


def reminder_clip(tracks, changes):
    """单次刷新最多取一个语音。最后一级只显示临近气泡，确认后再发声。"""
    for phase in ("soon", "idle", "first"):
        names = [tid for k, tid in changes if k == phase]
        if not names:
            continue
        if phase == "idle":
            return "upgrade_idle"
        if len(tracks) > 2:
            return "upgrade_soon" if phase == "soon" else "upgrade_any"
        if len(names) == 2:
            return "upgrade_both_soon" if phase == "soon" else "upgrade_both"
        side = "attack" if names[0] == tracks[0]["id"] else "defense"
        return side + ("_soon" if phase == "soon" else "_due")


@dataclass(frozen=True)
class Message:
    names: str
    clip: str

    @property
    def bubble(self):
        return "cyan", self.names, "升级完成 · 已满级"


def complete(cid, ids):
    """同一帧的项目一次说完。较少见的混合组合也在气泡逐项列出。"""
    items = [tag(cid, tid) for tid in ids]
    words, keys = [], []
    for group, label in PAIRS.items():
        prefix = group + "_" if group else ""
        attack, armor = prefix + "attack", prefix + "armor"
        if attack in items and armor in items:
            items.remove(attack)
            items.remove(armor)
            words.append(label)
            keys.append(prefix + "both")
    words.extend(NAMES[k] for k in items)
    keys.extend(items)
    if len(keys) == 1:
        clip = keys[0]
    else:
        clip = {
            ("ground_both", "shield"): "ground_shield",
            ("air_both", "shield"): "air_shield",
            ("both", "shield"): "both_shield",
            ("ground_both", "air_both", "shield"): "all_five",
        }.get(tuple(keys), "multiple")
    names = "、".join(words)
    if len(names) > 13:
        short = {
            "地面攻击": "地攻",
            "地面防御": "地防",
            "等离子护盾": "护盾",
            "空中攻击": "空攻",
            "空中防御": "空防",
            "近战攻击": "近攻",
            "远程攻击": "远攻",
            "步兵武器": "步攻",
            "步兵护甲": "步防",
        }
        names = "、".join(short.get(w, w) for w in words)
    return Message(names, clip + "_done")


class Finish:
    """只保留上一份本人在研记录和这一批短提示。换局重新建立。"""

    def __init__(self):
        self.last = None
        self.active = set()
        self.dismiss()

    def dismiss(self):
        self.ids = ()
        self.message = self.voice = None
        self.until = 0

    def observe(self, frame, tracks, now, excluded):
        adjacent = self.last is not None and 0 < frame.t - self.last <= MAX_GAP
        ready, studying = [], set()
        for track in tracks:
            tid, cap = track["id"], track["max_level"]
            line = frame.lines.get(tid)
            if (
                tid in excluded
                or not line
                or line.bad
                or (line.seen is not None and cap not in line.seen)
            ):
                continue
            if line.target == cap and line.done == cap - 1 and line.left > 0:
                studying.add(tid)
            elif (
                adjacent
                and tid in self.active
                and line.done == cap
                and not line.target
                and not line.left
                and 0 <= now - frame.t <= 5
            ):
                ready.append(tid)
        self.active, self.last = studying, frame.t
        if ready:
            self.ids = tuple(ready)
            self.message = complete(frame.cid, ready)
            self.voice = self.message.clip
            self.until = now + LIFETIME
