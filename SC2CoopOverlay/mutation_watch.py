"""按本局启用记录和界面图标交叉核对。重生者只播已观察到的增加。"""
from dataclasses import dataclass
from math import isfinite

# 只有这三项在实战同步帧中同时核对过标识、图标和中文标题。
# 不查找全局函数名、调试菜单、技能库或周次。普通局也存在这些字符串。
PROVEN = {
    "deploy": ("DropPods", "aggressivedeployment", "进攻部署"),
    "revive": ("Reanimators", "voidreanimators", "虚空重生者"),
    "outbreak": ("InfestedTerranSpawner", "outbreak", "丧尸大战"),
}
UNIT = "MutatorVoidReanimator"
FRESH = 35
NOTICE = 10


def _enabled(blob, tag, icon):
    label = b"Mutators." + tag.encode("ascii")
    # 判断完整的长度前缀，排除相同前缀的其他标记。
    return (len(label).to_bytes(2, "little") + label in blob
            and b"Assets\\Textures\\" + icon.encode("ascii") + b"_coop.dds\x00" in blob)


@dataclass(frozen=True)
class Sample:
    flags: frozenset[str]
    alive: int | None


def read(blob, data, invalid):
    if b"Mutators." not in blob:
        return None
    flags = frozenset(k for k, (tag, icon, _) in PROVEN.items() if _enabled(blob, tag, icon))
    if not flags:
        return None
    alive = None
    if "revive" in flags and ("unit", UNIT) not in invalid:
        rows = data["unit"].get(UNIT)
        peak = data["created"].get(UNIT)
        # 仅第三槽的 (在场数, 历史峰值) 已经与对应录像逐帧核过。
        if rows and peak and len(rows) == len(peak) == 4:
            n, high = rows[2][0], peak[2]
            if (0 <= n <= high <= 4 and high and
                    all(rows[i][0] == peak[i] == 0 for i in (0, 1, 3))):
                alive = n
    return Sample(flags, alive)


def deployment(now, anchor):
    """与手动校准共用一张时刻表。这里只给预测，不声称已经落地。"""
    start = anchor if anchor is not None else 290
    index = 0 if now < start else 1 + int((now - start) // 130)
    return index, start + 130 * index - now


class Watch:
    def __init__(self):
        self.detected = set()
        self.last = None
        self.count = None
        # 展示只认新鲜读数。比较增量时保留上次有效值，未知不能算作清零。
        self._last_valid_count = 0
        self.raised = None
        self.spoken = set()
        self.last_deploy = None

    def observe(self, sample, t, now):
        """只返回首次识别的新项。玩家取消勾选后不在下一次同步替他勾回去。"""
        if (sample is None or not isfinite(t) or not isfinite(now) or
                not -1 <= now - t <= FRESH or (self.last is not None and t <= self.last)):
            return ()
        new = sample.flags.difference(self.detected)
        self.detected.update(sample.flags)
        n = sample.alive if "revive" in sample.flags else None
        if type(n) is not int or not 0 <= n <= 4:
            n = None
            self.raised = None
        else:
            if n != self._last_valid_count:
                increased = n > self._last_valid_count
                self.raised = t if increased and now - t < NOTICE else None
            self._last_valid_count = n
        self.last, self.count = t, n
        return new

    def reading(self, now):
        if self.last is not None and 0 <= now - self.last <= FRESH:
            return self.count

    def notice(self, now):
        return self.raised is not None and 0 <= now - self.raised < NOTICE and bool(self.reading(now))

    def speak(self, now, deploy, anchor, revive, play):
        """短句等正在播放的红点说完。越过有效期、缺文件或静音均不补播。"""
        if deploy:
            _, wait = deployment(now, anchor)
            if 0 < wait <= NOTICE and (self.last_deploy is None or now - self.last_deploy > 15):
                if play("mut_deploy") is not False:
                    self.last_deploy = now
        if revive and self.notice(now) and self.raised not in self.spoken:
            if play("mut_reanimator") is not False:
                self.spoken.add(self.raised)
