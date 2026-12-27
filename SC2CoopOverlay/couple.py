"""霍纳与汉的两行量谱。计分、科技均取同一帧。婚戒表情仅在挂件实际可见时计时。"""

from dataclasses import dataclass

import hh_systems
import horner

SECONDS = 3.2
RING_SCORE = 40  # 仅为彩蛋门槛。被动上限 horner.CAP 仍为 100。
ROLES = ("霍纳生命", "汉的攻速")
NAMES = ("霍纳", "汉")
SHORT_SHIPS = {
    "wraith": "怨灵",
    "viking": "维京",
    "battlecruiser": "战巡",
    "raven": "铁鸦",
}


def hint(p):
    return (
        "蓝侧霍纳生命，粉侧汉的攻速。人形标记只计本阵营作战人口，≈ 为估算。\n"
        + (
            "兵种亮起表示在场。下方灯点按悬停列表的顺序显示科技。",
            "左灯为核心科技，右灯为阵亡触发。黄灯在研，绿灯已研，空心未研。",
            "数字是星港库存，带「场」的是在场数。绿色表示下波前预计能多充一组。",
            "准星看精确打击候选，炮塔看防空。请核对本波和实际飞行路线。",
        )[p]
    )


class Tracker:
    def __init__(self):
        self.at = -1
        self.identity = None
        self.buff = self.squadron = None
        self.shown_at = None
        self.finished = False

    def observe(self, f):
        if f.t <= self.at:
            return
        if (
            f.cid != "Horner"
            or f.lines is None
            or f.slot not in (0, 1)
            or f.prestige not in (0, 1, 2, 3)
        ):
            self.buff = self.squadron = self.identity = None
        else:
            self.identity = f.slot, f.prestige
            self.buff = f.couple
            self.squadron = f.squadron
        self.at = f.t

    def get(self, now, p):
        age = now - self.at
        if (
            not self.identity
            or self.identity[1] != p
            or not 0 <= age <= hh_systems.STALE
        ):
            return None, None, 0
        buff = self.buff if self.buff and self.buff.p == p else None
        return buff, self.squadron, age

    def expired(self, a):
        # 两层绘制缓存共用到期边界。直接比较时刻，避免相减后 3.2 秒变成 3.199…。
        start = a.DEMO_START + 4 if a.demo else self.shown_at
        return start is not None and a.game_time >= start + SECONDS

    def wedding(self, a, state, quiet):
        if a.demo:
            return (
                quiet
                and state.matched
                and a.game_time >= a.DEMO_START + 4
                and not self.expired(a)
            )
        if self.shown_at is None:
            if not quiet or not state.matched:
                return False
            self.shown_at = a.game_time
        if (
            not quiet
            or not state.matched
            or a.game_time < self.shown_at
            or self.expired(a)
        ):
            self.finished = True
        return not self.finished


@dataclass(frozen=True)
class Side:
    i: int
    supply: int | None = None
    gain: float | None = None
    score: int | None = None
    measured: bool = False

    @property
    def text(self):
        if self.gain is None:
            return "—" if self.supply is None else str(self.supply)
        return ("+" if self.measured else "≈") + f"{self.gain:g}%"

    @property
    def title(self):
        if self.gain is not None:
            return ROLES[self.i] + " " + self.text
        return NAMES[self.i] + " · 作战人口 " + self.text


@dataclass(frozen=True)
class State:
    p: int
    running: bool = False
    sides: tuple[Side, ...] = ()
    full: bool = False
    systems: hh_systems.State | None = None
    reason: str = ""

    @property
    def matched(self):
        # 同一帧、两边已核对的阵营分。与精通、加成百分比、是否满人口无关。
        return (
            self.running
            and len(self.sides) == 2
            and all(
                x.measured and x.score is not None and x.score >= RING_SCORE
                for x in self.sides
            )
        )

    def hover(self, idx, *, compact=False):
        if not self.running:
            return
        if idx <= -5:
            i = -idx - 5
            info = self.systems.hover(i)
            if self.p != 2 or not info:
                return info
            # 小气泡要给库存留出位置，战术页保留国服全名。
            cell = self.systems.cells[i]
            theme, title, detail = info
            if compact:
                title = title.replace(" · ", "·")
                if cell.seconds is not None:
                    note = {True: "下波前+1组", False: "赶不上下波", None: "下波未定"}
                    detail = f"约{cell.seconds}秒充能·{note[cell.catch]}"
            return theme, title.replace(cell.name, SHORT_SHIPS[cell.icon], 1), detail
        if idx == -3:
            note = self.reason
            if all(side.measured for side in self.sides):
                note = f"霍纳 {self.sides[1].score} · 汉 {self.sides[0].score} 阵营分"
            return ("gold" if self.matched else "cyan", "我的另一半", note)
        if idx in (-2, -4):
            i = 0 if idx == -2 else 1
            side = self.sides[i]
            note = self.reason
            if side.gain is not None:
                join = "" if compact else "贡献 "
                note = f"{NAMES[1 - i]}{join}{side.score}/100"
                if side.supply is not None:
                    note += ("·" if compact else " · ") + f"本方{side.supply}人"
            return "cyan", side.title, note

    def detail(self):
        if not self.running:
            return "我的另一半 · 等待进入对局"
        return (
            "　".join(s.title for s in self.sides)
            + "\n"
            + self.reason
            + "\n"
            + self.systems.detail()
        )


def _demo(p, dt):
    # 36 → 40 跨过彩蛋门槛，双方加成均未封顶。战损时米拉少 20 人。
    m, h = (36, 60) if dt < 4 else (40, 60) if dt < 7.2 else (40, 40)
    return horner.Sample(p, m, h, h * 0.6, m * 0.6, False, m, h, 20, True, True)


def visible(a, view, units, tier):
    p = a._current_prestige_index()
    if not a.in_game:
        return State(p)
    if a.demo:
        dt = max(0, a.game_time - a.DEMO_START)
        sample, squadron, age = _demo(p, dt), hh_systems.demo(p), dt % 30
    else:
        sample, squadron, age = a._couple.get(a.game_time, p)
    future = view.upcoming or (view.wave if not view.active else None)
    eta = future["t"] - a.game_time if future and not future.get("window") else None
    systems = hh_systems.read(
        p, squadron, age, units, tier, eta,
        opening=not a.demo and 0 <= a._couple.at <= 1 / 16,
    )
    if sample is None:
        return State(p, True, (Side(0), Side(1)), False, systems, "等待本人阵营同步")
    s = sample
    sides = (
        Side(0, s.matt, s.health, s.mira_score, s.measured),
        Side(1, s.mira, s.speed, s.matt_score, s.measured),
    )
    if s.full:
        reason = "双方增益已满 · 我的另一半"
    elif s.unlocked is False:
        reason = "15 级解锁 · 暂看人口"
    elif s.unlocked is None or s.mastery is None:
        reason = "待确认被动与精通"
    elif not s.measured:
        reason = "阵营计分待核 · ≈ 估算"
    else:
        reason = f"我的另一半 · 精通 {s.mastery}/30"
    return State(p, True, sides, s.full, systems, reason)
