"""泽拉图的预言。只从本人的快照确认，表情的寿命使用游戏秒。"""

from dataclasses import dataclass
from struct import pack, unpack_from

import coop_state
import probe


VISION = b"Abil/ProphecyVision"
KEY = pack("<BH", 1, len(VISION)) + VISION
UNLIMITED = "CommanderPrestigeZeratulArtifactFragmentsUnlimitedUpgrade"
MAX_EXTRA = 100  # 额外层数上限。前三片另计，不能直接截断片序。
PREFIX, HINTS, MARK = coop_state.PREFIX, coop_state.HINTS, coop_state.MARK
# 两帧相隔通常是 30 个游戏秒。不依赖窗口刷新频率或电脑时钟。
MAX_GAP = 32
REMINDER = ("gold", "先知视野就绪 30 秒", "奇怪……它就在我附近。")
INTRO = {
    "Raynor": ("cyan", "詹姆斯·雷诺……", "很高兴见到你，老朋友。"),
    "Artanis": ("cyan", "大主教……", "先把刀放下。"),
    "": ("cyan", "年轻的朋友，", "我为你带来了一个预言……"),
}
FOURTH = ("cyan", "我说过，这是最后一块。", "……之一。")


@dataclass(frozen=True)
class Sample:
    p: int
    number: int  # 下一片序号，从 1 开始。只用于判定，界面没有常驻进度条。
    alive: bool
    left: float | None
    artifact: int
    started: bool


def _story(blob, slot):
    block = coop_state.locate(blob)
    if not block:
        return
    pos = block.prophecy
    (owner,) = unpack_from("<I", blob, pos + 277)
    (camera,) = unpack_from("<I", blob, pos - 48)
    hint, artifact, number = unpack_from("<3I", blob, pos - 8)
    if owner == slot + 1 and camera and number:
        return number, hint, artifact


def _left(blob, me):
    zone = probe.player_zone(blob, me)
    if not zone:
        return
    region = zone[1]
    index = region.find(KEY)
    end = index + len(KEY)
    if index < 0 or end + 12 > len(region) or region.find(KEY, end) >= 0:
        return
    left, cycle, flags = unpack_from("<iII", region, end)
    # 脚本设置的下一次冷却在 10 到 180 秒之间。容忍消退帧的一次负尾数。
    if flags or not 10 * 65536 <= cycle <= 180 * 65536 or not -4096 < left <= cycle:
        return
    return max(0, left) / 65536


def measure(blob, data, slot, p, invalid=()):
    if slot not in (0, 1) or p not in (0, 1, 2, 3):
        return
    state = _story(blob, slot)
    if not state:
        return
    number, hint, artifact = state
    if number > (2 if p == 3 else 3) and p != 2:
        return
    if p == 2 and number - 4 > MAX_EXTRA:
        return
    pick = "ZeratulArtifactPickup" + (str(number) if number <= 3 else "Unlimited")
    critical = ("ZeratulCoop", "ZeratulACArtifact", pick, "ProphecyArtifactHintUnit")
    tiers = tuple("ZeratulArtifactTier" + str(i) for i in (1, 2, 3))
    if any(("unit", k) in invalid for k in critical) or any(
        ("entry", k) in invalid
        for k in (*tiers, UNLIMITED, "ProphecyArtifactsDiscovered")
    ):
        return

    def count(table, name):
        row = data[table].get(name)
        return row[slot][0] if row and len(row) > slot else 0

    if (
        count("unit", "ZeratulACArtifact") != 1
        or count("entry", "ProphecyArtifactsDiscovered")
        or any(count("entry", k) != int(i < number) for i, k in enumerate(tiers, 1))
        or count("entry", UNLIMITED) != max(0, number - 4)
    ):
        return
    started = bool(
        hint or count("unit", pick) or count("unit", "ProphecyArtifactHintUnit")
    )
    return Sample(
        p,
        number,
        count("unit", "ZeratulCoop") == 1,
        _left(blob, slot),
        artifact,
        started,
    )


class Tracker:
    def __init__(self):
        self.at = -1
        self.sample = self.owner = self.opening = None
        self.ready_at = self.fourth_at = self.show_at = None
        self.ally = ""
        self.confirmed = False
        self.last_artifact = 0
        self.latest = 0
        self.preset_only = True
        self.searched = False
        self.saw_ready = False
        self.announced = False

    def observe(self, frame):
        if frame.t <= self.at:
            return
        t, previous = frame.t, self.sample
        gap, self.at = t - self.at, t
        valid = (
            frame.cid == "Zeratul"
            and frame.lines is not None
            and frame.slot in (0, 1)
            and frame.prestige in (0, 1, 2, 3)
        )
        key = frame.slot, frame.prestige
        if valid and self.owner is None:
            self.owner = key
        # 首帧可先确认槽位、播放问候。威望表尚未齐全时会暂读成 P0。
        # 预置首片会早于英雄和威望表出现。只见过预置首片时仍可纠正同槽的默认值。
        if (
            valid
            and self.preset_only
            and self.owner == (frame.slot, 0)
            and frame.prestige
            and frame.prophecy
            and frame.prophecy.p == frame.prestige
        ):
            self.owner = key
        self.confirmed = valid and self.owner == key
        if self.confirmed:
            self.ally = frame.ally
        s = frame.prophecy if valid and self.owner == key else None
        if not s or s.p != frame.prestige or s.number < self.latest:
            self.sample = self.ready_at = self.show_at = self.fourth_at = None
            return
        self.sample = s
        if s.number > 1 or s.alive or s.left is not None:
            self.preset_only = False
        if s.number != self.latest:
            # 第四片彩蛋必须亲眼看到 4→5。中途打开或跳读多片时不补播。
            self.fourth_at = (
                t
                if s.p == 2
                and s.number == 5
                and previous
                and previous.number == 4
                and gap <= MAX_GAP
                else None
            )
            self.latest = s.number
            self.last_artifact = (
                previous.artifact if previous and previous.number + 1 == s.number else 0
            )
            self.ready_at = self.show_at = None
            self.searched = self.saw_ready = self.announced = False

        # 首片开局已经生成。两帧之间开过一次视野又转好，无法证明玩家忘记了。
        # 从第 2 片起，新句柄一旦出现就代表本片已经开找；旧句柄可跨拾取保留。
        if s.number == 1 or s.started or s.artifact not in (0, self.last_artifact):
            self.searched = True
        # 拾取带来的校时伴随片序递增。同片曾就绪后再进冷却，
        # 即使没读到新的拾取物句柄，也不再断言玩家没有开始找。
        if self.saw_ready and s.left is not None and s.left > 0:
            self.searched = True
        if s.alive and s.left == 0:
            self.saw_ready = True
        if gap > MAX_GAP or self.searched or not s.alive or s.left != 0:
            self.ready_at = self.show_at = None
        if not self.searched and s.alive and s.left == 0 and self.ready_at is None:
            self.ready_at = t

    def clock_key(self, a):
        if a._current_commander()["id"] != "Zeratul":
            return ()
        if a.demo:
            t = a.game_time - a.DEMO_START
            return (t >= 3.1, t >= 7.1)
        return tuple(
            at is not None and a.game_time >= at + 4
            for at in (self.opening, self.show_at, self.fourth_at)
        )

    def cue(self, a, quiet):
        t = a.game_time
        p = a._current_prestige_index()
        if not quiet or not a.in_game or a._reading:
            return
        if a.demo:
            delta = t - a.DEMO_START
            if 0 <= delta < 3.1:
                return "normal", INTRO["Raynor"]
            if 3.1 <= delta < 7.1:
                return ("idle3" if p in (1, 2) else "idle"), REMINDER
            return
        if not self.confirmed or self.owner[1] != p or not 0 <= t - self.at <= MAX_GAP:
            return
        if self.opening is None and 0 <= t <= 60:
            self.opening = t
        if self.opening is not None and 0 <= t - self.opening < 4:
            face = "braid" if self.ally == "Artanis" else "normal"
            return face, INTRO.get(self.ally, INTRO[""])
        if not self.sample or not self.sample.alive:
            return
        if self.fourth_at is not None and 0 <= t - self.fourth_at < 4:
            return "normal", FOURTH
        # 不根据一次就绪快照外推。遇到红点、悬停等更重要内容时，等下个有效帧再检验。
        if self.ready_at is None or self.at - self.ready_at < 30:
            return
        if not self.announced and t - self.at <= 3:
            self.announced = True
            self.show_at = t
        if self.show_at is not None and 0 <= t - self.show_at < 4:
            return ("idle" if self.sample.number == 2 else "idle3"), REMINDER


def present(a, view, speech, alerts, nuclear, idx):
    if a._face == "wave":
        lane = view.lanes
        if (
            a._current_prestige_index() == 3
            or view.previous
            or view.following
            or any(k in lane for k in ("＋", "或", "、", "双", "空投"))
            or ("左" in lane) == ("右" in lane)
        ):
            a._face = "storm"
        elif "左" in lane:
            a._face = "left"
    elif a._face == "idle":
        a._face = "normal"  # 没有普通攻防，不复用旧的空转表情。
    quiet = not (
        alerts or nuclear or view.active or view.urgent or a._hover or idx != -1
    )
    cue = a._prophet.cue(a, quiet and a._face == "normal")
    if cue:
        a._face, speech = cue
    return speech
