"""泰凯斯展示逻辑。帧读数、可用条件和只出现一次的笑话相互独立。"""

from dataclasses import dataclass, replace
from math import ceil

import balance
import tychus

INTRO = "女人就要干女人！"
SIGN = "（该干的事）"
RAIN = ("gold", "五攻五防 · 水压全满", "多索雷斯，局部降雨！")
LINES = ("attack", "defense")


def hint(p):
    return "橙格为攻击，蓝格为生命护甲。空运显示可用次数 / 完工平台。" + (
        "\n独狼按招募层数算潜力。队员牌只表示在场，分开到视野外才享受加成。"
        if p == 2
        else "\n沙漏是预计在场时间。绿点能赶上下波，橙点有空档。提前阵亡会在新帧修正。"
        if p == 3
        else "\n红色按钮亮起表示研发完成。绿点表示空投奥丁能赶上下波。"
    )


class Tracker:
    def __init__(self):
        self.at = -1
        self.sample = None
        self.opening = None
        self.full = None
        self.completed = False

    def observe(self, f):
        if f.t <= self.at:
            return
        self.at = f.t
        ok = (
            f.cid == "Tychus"
            and f.lines is not None
            and f.slot in (0, 1)
            and f.prestige in (0, 1, 2, 3)
        )
        self.sample = (
            f.outlaws if ok and f.outlaws and f.outlaws.p == f.prestige else None
        )
        self.completed = bool(
            ok
            and all(
                t in f.lines and not f.lines[t].bad and f.lines[t].done == 5
                for t in LINES
            )
        )

    def clock_key(self, a):
        # 外层通常按整秒刷新。跨过 1.5 / 3.2 秒或旧帧失效的边界也要刷新一次。
        start = a.DEMO_START if a.demo else self.opening
        now = a.game_time
        return (
            start is not None and now >= start + 1.5,
            start is not None and now >= start + 5,
            self.full is not None and now >= self.full + 3.2,
            self.sample is not None and now > self.at + tychus.STALE,
        )

    def joke(self, a, quiet, completed):
        # 跟随游戏秒，暂停时不计。只在可见且无重要提醒时开场，切回不重播。
        now = a.game_time
        if a.demo:
            t = now - a.DEMO_START
            if quiet and 0 <= t < 5:
                return "line" if t < 1.5 else "sign"
            return ""
        if not quiet:
            return ""
        if completed:
            if self.full is None:
                self.full = now
            if self.full <= now < self.full + 3.2:
                return "storm"
        if self.opening is None and 0 <= now <= 60:
            self.opening = now
        if self.opening is not None and self.opening <= now < self.opening + 5:
            return "line" if now < self.opening + 1.5 else "sign"
        return ""


def clock(n):
    if n is None:
        return "—"
    return f"{n // 60}:{n % 60:02d}"


@dataclass(frozen=True)
class Panel:
    data: tychus.View
    running: bool = False
    # None 没有可比较的固定波，True 当前这台能打到下波，False 需要看下一次冷却。
    covers: bool | None = None
    marks: tuple[str, ...] = ()
    joke: str = ""

    @property
    def available(self):
        return True if self.covers else self.data.catch

    @property
    def timing(self):
        if self.covers:
            return "预计在场到下波"
        if self.available is None:
            return "等冷却或固定波次同步"
        return "下波前可空投" if self.available else "下波前冷却未好"

    @property
    def flight(self):
        d = self.data
        if d.platforms is None:
            return "—"
        if d.platforms == 0:
            return "0"
        return f"{d.ready if d.ready is not None else '?'}/{d.platforms}"

    @property
    def boost(self):
        return None if self.data.recruits is None else self.data.recruits * 30

    def hover(self, idx):
        if not self.running:
            return
        d = self.data
        if idx == -2:
            return (
                "cyan",
                "空投奥丁 · " + ("就绪" if d.odin == 0 else clock(d.odin)),
                self.timing,
            )
        if idx == -3:
            if d.p == 3:
                return (
                    "cyan",
                    "奥丁 · 独立行动",
                    (
                        "预计剩余 " + clock(d.active)
                        if d.active
                        else "当前不在场"
                        if d.active == 0
                        else "等待在场记录"
                    ),
                )
            return (
                "cyan",
                "红色按钮",
                {
                    True: "已研发 · 不代表可发射",
                    False: "尚未完成研究",
                    None: "等待研发记录",
                }[d.button],
            )
        if idx == -4:
            return (
                "cyan",
                "医疗运输机空运 " + self.flight,
                "暂无完工平台" if d.platforms == 0 else "可用次数 / 完工平台",
            )
        if d.p == 2:
            if idx == -5:
                return (
                    "cyan",
                    "独狼 · 分开后生效",
                    (
                        f"招募 {d.recruits} 层 · 可增伤 {self.boost}%"
                        if self.boost is not None
                        else "等待招募记录"
                    ),
                )
            if -10 <= idx <= -6:
                i = -6 - idx
                if d.heroes is None:
                    return "cyan", "队员 · 待同步", "等待本人单位记录"
                if i < len(d.heroes):
                    return "cyan", d.heroes[i] + " · 在场", "需离开其他队员视野"
                return "cyan", "空位", "未计入阵亡和复活队列"

    def detail(self):
        if not self.running:
            return "空投奥丁 · 等待进入对局"
        d = self.data
        first = (
            "空投奥丁 "
            + ("就绪" if d.odin == 0 else clock(d.odin))
            + "　"
            + self.timing
        )
        second = (
            "预计在场 " + clock(d.active)
            if d.p == 3
            else "红色按钮 "
            + {True: "已研发", False: "未完成", None: "待同步"}[d.button]
        )
        msg = first + "\n" + second + "　医疗空运 " + self.flight
        if d.p == 2:
            roster = "待同步" if d.heroes is None else "、".join(d.heroes) or "无"
            bonus = "待核" if self.boost is None else f"可增伤 {self.boost}%"
            msg += "\n独狼" + bonus + "　场上 " + roster
        return msg


def visible(a, view):
    p = a._current_prestige_index()
    if not a.in_game:
        return Panel(tychus.View(p))
    sample, age = a._pump.sample, a.game_time - a._pump.at
    if a.demo:
        sample, age = tychus.demo(p), max(0, a.game_time - a.DEMO_START)
    wave = view.upcoming or (view.wave if not view.active else None)
    eta = wave["t"] - a.game_time if wave and not wave.get("window") else None
    data = tychus.read(sample, p, age, eta)
    covers = None
    # 比较未经取整的剩余时间，在同一秒退场不算覆盖。没有可靠在场读数时只报冷却。
    if data.active is not None and eta is not None and eta > 0:
        covers = sample.active - age > eta
    return Panel(data, True, covers)


def mark(a, bar):
    tid, lv, _, _, late = bar
    key = "Tychus:" + tid
    if a.waiting_upgrade(key):
        return "?"
    if late:
        return "停"
    end = a._research.get(key)
    if end is not None and lv:
        left = end - a.game_time
        if 0 < left <= balance.FINISH_LEAD:
            return f"{ceil(left)}s"
        if left <= 0 and a.in_progress(key):
            return "?"
    if key in a._uncertain and a.cfg["auto_upgrades"] and key not in a._undo:
        return "?"
    return ""


def present(a, view, speech, alerts, nuclear, idx, *, allow_cameo=True):
    panel = visible(a, view)
    quiet = not (alerts or view.active or view.urgent or nuclear)
    if quiet:
        speech = panel.hover(idx) or speech
    if not panel.running:
        return panel, speech
    marks = tuple(mark(a, bar) for bar in a._bars)
    # 两项本人的完成记录都到 5，才播报水压全满。预计完成、手填和演示不冒充实测。
    completed = (
        a.cfg["auto_upgrades"]
        and a._pump.completed
        and a._pump.sample is not None
        and a._pump.sample.p == panel.data.p
        and 0 <= a.game_time - a._pump.at <= tychus.STALE
        and all(t in a.sync_lines for t in LINES)
    )
    # 新局尚未识别时，界面可能仍选着上一局的泰凯斯。
    identified = (
        a.demo or a._manual_identity or not a.cfg["auto_commander"]
        or a._sync_commander_id == "Tychus"
        or (a._live_owner and a._live_owner[0] == "Tychus")
    )
    joke = ""
    if allow_cameo and identified:
        joke = a._pump.joke(
            a, quiet and not a._hover and idx == -1 and a._face == "normal", completed
        )
    if joke == "storm":
        speech = RAIN
    elif joke:
        speech = ("cyan", INTRO, speech[1] if speech else "")
    return replace(panel, marks=marks, joke=joke), speech
