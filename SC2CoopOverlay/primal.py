"""德哈卡的本局读数和显示规则。成长事件给出等级下限，不反推精华或精确等级。"""

from dataclasses import dataclass

import dehaka
import primal_pack

NAMES = ("德哈卡", "泽哈卡")
LEVELS = ("left_level", "right_level")
TTL = 45
MANUAL_LEVELS = frozenset(map(str, range(1, 16)))


@dataclass(frozen=True)
class Hero:
    stage: int | None
    level: int | None = None

    @property
    def scale(self):
        if self.level is not None:
            return 0.51 + (self.level - 1) * 0.035
        return {None: 0.78, 1: 0.55, 2: 0.78, 3: 1.0}[self.stage]

    @property
    def label(self):
        if self.level is not None:
            return f"Lv.{self.level}"
        return {None: "—", 1: "1–5", 2: "6+", 3: "10+"}[self.stage]

    def describe(self):
        if self.level is not None:
            return f"手选 {self.level} 级"
        return {None: "待同步", 1: "1 至 5 级", 2: "至少 6 级", 3: "至少 10 级"}[
            self.stage
        ]


def hero(stage, value):
    if str(value) in MANUAL_LEVELS:
        n = int(value)
        return Hero(1 + (n >= 6) + (n >= 10), n)
    return Hero(stage)


class Tracker:
    def __init__(self):
        self.pack = primal_pack.Tracker()
        self.seen = [(-1, None), (-1, None)]
        self.identity = None
        self.at = -1

    def observe(self, f):
        if f.t <= self.at or f.lines is None or f.slot not in (0, 1):
            return
        if f.cid != "Dehaka" or f.prestige not in (0, 1, 2, 3):
            if self.identity is not None and f.cid and f.cid != "Dehaka":
                self.__init__()
            return
        ident = f.slot, f.prestige
        if (
            self.identity
            and self.identity[0] == f.slot
            and self.identity[1]
            and not f.prestige
        ):
            # P0 也可能是威望整行缺失。局内不能切威望，不清空已校准的手计。
            return
        if self.identity is not None and self.identity != ident:
            self.__init__()
        self.at, self.identity = f.t, ident
        if f.prestige == 2:
            self.pack.observe(f.t, f.pack)
        if f.prestige == 3 and f.growth:
            for i, stage in enumerate(f.growth):
                # 同局进化不会降级。漏掉一帧不让一方突然缩小，也不延长旧值有效期。
                _, old = self.seen[i]
                if stage in (1, 2, 3) and (old is None or stage >= old):
                    self.seen[i] = f.t, stage

    def stages(self, now):
        return tuple(stage if 0 <= now - t <= TTL else None for t, stage in self.seen)


def hint(p):
    if p == 3:
        return "左德哈卡，右泽哈卡。自动按 6 级和 10 级分档。可单独指定等级，选 — 恢复同步。"
    if p == 2:
        return "绿灯预计赶上，橙灯预计赶不上，灰灯未知。左键图腾记召唤，右键撤销。手计按 240 游戏秒估算。"
    return "按这波编队和科技筛选可能的猎物。以场上目标、吞食距离和技能状态为准。"


def forecast(row):
    if row.catch is None:
        return "到波时机待确认"
    return "预计能赶上下波" if row.catch else "预计赶不上下波"


@dataclass(frozen=True)
class State:
    p: int
    running: bool
    target: dehaka.Target | None = None
    heroes: tuple = ()
    rows: tuple = ()

    def detail(self):
        if not self.running:
            return "对局开始后显示" + (
                "双雄成长"
                if self.p == 3
                else "首领冷却"
                if self.p == 2
                else "本波吞食候选"
            )
        if self.rows:
            return "\n".join(f"{r.name}  {r.text}  {forecast(r)}" for r in self.rows)
        if self.heroes:
            return "　".join(f"{n} {h.describe()}" for n, h in zip(NAMES, self.heroes))
        if self.target:
            return f"吞食候选　{self.target.name}　{self.target.benefit}\n{self.target.detail}"
        return "暂无优先吞食目标"

    def hover(self, idx):
        if not self.running:
            return None
        if self.rows and idx in (-2, -3, -4):
            row = self.rows[-idx - 2]
            suffix = (
                "互斥中"
                if row.blocked
                else "待同步"
                if row.seconds is None
                else "已转好"
                if not row.seconds
                else f"冷却 {row.seconds} 秒"
            )
            return (
                "cyan",
                row.name + " · " + suffix,
                forecast(row) + (" · 手计" if row.manual else ""),
            )
        if self.heroes and idx in (-3, -4):
            i = -idx - 3
            h = self.heroes[i]
            return (
                "cyan",
                NAMES[i] + " · " + h.describe(),
                "本局手动指定" if h.level else "6 级、10 级各长大一次",
            )
        if self.target and not self.heroes and not self.rows and idx == -2:
            return "cyan", "吞食候选 · " + self.target.name, self.target.detail
        return None


def visible(a, view, units, tier):
    p = a._current_prestige_index()
    if not a.in_game:
        return State(p, False)
    now = a.game_time
    if p == 3:
        stages = a._primal.stages(now)
        if a.demo:
            dt = now - a.DEMO_START
            stages = (1, 3) if 4 <= dt < 7.5 or 12 <= dt < 16 else (3, 1)
        heroes = tuple(
            hero(s, a.task_inputs.get(("Dehaka", key)))
            for s, key in zip(stages, LEVELS)
        )
        return State(p, True, heroes=heroes)
    if p == 2:
        wave = view.upcoming if view.active else view.wave
        when = wave["t"] if wave and not wave.get("window") else None
        pack = a._primal.pack
        if a.demo:
            # 演示可来回拖动，不能把虚构的读数写回本局跟踪器。
            demo = primal_pack.Tracker()
            demo.observe(a.DEMO_START, primal_pack.Sample((8, 72, None), mastery=0))
            demo.manual.update(pack.manual)
            pack = demo
        return State(p, True, rows=pack.read(now, when))
    return State(p, True, dehaka.prey(units, tier, p))
