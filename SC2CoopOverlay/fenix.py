"""菲尼克斯。勇士与普通机体分槽，三套战甲读取本人的三条冷却。"""

from dataclasses import dataclass
from math import ceil

from battle import RESERVES
from probe import player_timers

STALE = 45
SUITS = ("执政官战甲", "太阳能龙骑士战甲", "塞布罗斯仲裁者战甲")
NAMES = ("执政官", "龙骑士", "仲裁者")
ACTORS = ("FenixCoop", "FenixDragoon", "FenixArbiter")
HEROES = ("卡尔达利斯", "塔里斯", "塔尔达林", "战争使者", "摩约", "科罗拉里昂")
EMPTY = (None,) * 6
LINKS = (b"SOASummonFenix", b"SOASummonFenixDragoon", b"SOASummonFenixArbiter")


@dataclass(frozen=True)
class Sample:
    p: int | None
    active: tuple
    deployed: int | None  # -1 代表本帧没有战甲在场，None 代表无有效判断
    timers: tuple | None
    level: int | None


def measure(blob, data, slot, p, invalid=()):
    if slot not in (0, 1):
        return

    def count(k, kind="unit"):
        if (kind, k) in invalid:
            return
        rows = data[kind].get(k)
        if rows and len(rows) == 4:
            return rows[slot][0]

    if count("SoACasterFenix") != 1:
        return
    heroes = []
    for _, champion in RESERVES.values():
        value = count(champion)
        enabled = count("FenixChampion" + champion[5:], "entry")
        if value == 1:
            heroes.append(True)
        elif value == 0 or (
            value is None and enabled == 0 and ("unit", champion) not in invalid
        ):
            heroes.append(False)
        else:
            heroes.append(None)

    present = [
        count(k) if k in data["unit"] or ("unit", k) in invalid else 0 for k in ACTORS
    ]
    deployed = None
    if all(x in (0, 1) for x in present) and sum(present) <= 1:
        deployed = present.index(1) if 1 in present else -1
    rank = count("CommanderLevel", "entry")
    periods = (15, 120, 240, 300) if p == 1 else (15, 240, 300)
    timers = player_timers(blob, slot, [(key, periods) for key in LINKS])
    return Sample(
        p, tuple(heroes), deployed, timers, rank if rank and rank <= 15 else None
    )


@dataclass(frozen=True)
class Reading:
    p: int
    active: tuple = EMPTY
    deployed: int | None = None
    status: tuple = ("—",) * 3
    age: int | None = None

    def detail(self):
        if self.age is None:
            return "战甲和勇士待同步"
        live = (
            NAMES[self.deployed]
            if self.deployed in range(3)
            else "未出动"
            if self.deployed == -1
            else "待确认"
        )
        msg = f"战甲 {live} · {self.age} 秒前同步"
        if self.p == 1:
            msg += "\n" + "　".join(
                f"{name} {v}" for name, v in zip(NAMES, self.status)
            )
        current = "、".join(k for k, v in zip(HEROES, self.active) if v)
        if current:
            msg += "\n在役  " + current
        return msg

    def hover(self, i, value=None, *, compact=False):
        if i >= 6:
            n = i - 6
            status = self.status[n]
            note = {
                "在场": "已出动",
                "可": "预计可召唤",
                "锁": "尚未解锁",
                "—": "待确认",
            }.get(status, "冷却 " + status)
            if status.startswith("修"):
                note = f"修复{status[1:]}秒" if compact else f"修复中 · 剩 {status[1:]} 秒"
            if self.age is not None:
                note += ("·" if compact else " · ") + f"{self.age}秒前"
            return (
                "cyan",
                NAMES[n] + "战甲" if compact else SUITS[n],
                note,
            )
        state = {True: "在役", False: "未在役", None: "待确认"}[self.active[i]]
        return (
            "cyan",
            HEROES[i] if compact else HEROES[i] + " · " + tuple(RESERVES)[i],
            state + " · 备用 " + ("—" if value is None else str(value)),
        )


def read(sample, p, age):
    if not sample or not 0 <= age <= STALE or sample.p != p:
        return Reading(p)
    deployed = sample.deployed

    def describe(n):
        if n == 2 and sample.level is not None and sample.level < 3:
            return "锁"
        if deployed == n:
            return "在场"
        if (
            p != 1
            or not sample.timers
            or deployed is None
            or (n == 2 and sample.level is None)
        ):
            return "—"
        remaining, period = sample.timers[n]
        if period == 300 and remaining > age:
            return "修" + str(ceil(remaining - age))
        return str(ceil(remaining - age)) + "s" if remaining > age else "可"

    # 等级、在场与冷却是独立记录。相互矛盾时不亮在场灯，也不报可召唤。
    # 勇士在役与普通机体数量不受影响。
    if deployed == 2 and sample.level is not None and sample.level < 3:
        deployed = None
    if p == 1 and deployed in range(3):
        elapsed = 0
        if sample.timers:
            left, period = sample.timers[deployed]
            if period in (240, 300) and left > 0:
                deployed = None  # 同一套战甲不应既在开局等待或修复，又在场
            elif period == 120 or (deployed == 2 and period == 15):
                # 仲裁者 15 秒就能转完，转完时至少已在场 15 秒。
                elapsed = period - left
        if elapsed > 20:
            # 采样时冷却推算的年龄已经超过 P1 寿命，不能据此判成未出动。
            deployed = None
        elif deployed is not None and elapsed + age >= 20:
            deployed = -1
    return Reading(
        p, sample.active, deployed, tuple(describe(i) for i in range(3)), int(age)
    )


def visible(app):
    p = app._current_prestige_index()
    if app.in_game and app.demo:
        t = max(0, app.game_time - 1378) % 30
        return read(
            Sample(
                p,
                (True, True, True, True, False, True),
                1,
                ((12, 120), (116, 120), (0, 15)),
                15,
            ),
            p,
            t,
        )
    return read(app._fenix if app.in_game else None, p, app.game_time - app._live_time)


def numbers(app):
    if app.demo and app.in_game:
        return dict(zip(RESERVES, (2, 4, 0, 1, None, 3)))
    if not app.in_game or not 0 <= app.game_time - app._live_time <= STALE:
        return {}
    return app.backups
