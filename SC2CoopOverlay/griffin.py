"""狮鹫号计划。快照是锚点，近期收支用于估计，停花上限仅用于排除不可能。"""

from dataclasses import dataclass, replace
from math import ceil, floor

import nova
import nova_reserve
from waveclock import lane

STALE = 45
READY_GRACE = 5


def synced(previous, frame):
    """核实首建库存和运输候选。只用相邻的本人原始读数，不使用手记或前局数据。"""
    if frame.cid != "Nova" or frame.lines is None:
        return
    current = frame.ghost
    if (
        not current
        or not previous
        or frame.slot not in (0, 1)
        or current.slot != frame.slot
        or previous.slot != frame.slot
        or current.p not in range(4)
        or frame.prestige != current.p
        or previous.p != current.p
        or current.at != frame.t
        or previous.at is None
        or not 0 < frame.t - previous.at <= STALE
    ):
        return current
    elapsed = frame.t - previous.at
    if current.transport is not None:
        left = current.transport
        old = previous.lift if previous.lift is not None else previous.transport
        # 前帧尚在冷却则须连续下降。单独的共用短锁不能证明发生过运输，
        # 也不能独立确认一个非标准周期已归零。
        continuing = (
            old is not None
            and (old > nova.SHARED or previous.transport is not None)
            and (old > 0 or previous.lift == 0)
            and abs(max(0, old - elapsed) - left) <= 1 / 16
        )
        started = (
            previous.lift is not None
            and left > 0
            and nova.periods(current.p)[1] - left <= elapsed - previous.lift + 1 / 16
        )
        if continuing or started:
            current = replace(current, lift=left)
    if (
        current.p != 1
        or current.first not in nova.ROSTER
        or current.first != previous.first
    ):
        return current
    before = dict(previous.stocks)
    candidates = dict(current.pending)
    icons = {unit.icon for unit in nova.ROSTER[current.first]}
    stocks = []
    for name, value in current.stocks:
        old = before.get(name)
        new = candidates.get(name, value)
        # 原周期正在进行时第一次招募会减少库存。后续可继续消耗或保持不变，
        # 直到旧周期真正结束。余时降到 150 秒以内也不能重置进度条。
        if (
            name in icons
            and old
            and old.period == 300
            and new.period == nova.PERIOD
            and old.count is not None
            and new.count is not None
            and (new.count < old.count or old.previous_cycle and new.count == old.count)
            and old.remaining
            and new.remaining
            and old.remaining > elapsed
            and abs(old.remaining - elapsed - new.remaining) <= 1 / 16
        ):
            value = replace(new, period=old.period, previous_cycle=True)
        stocks.append((name, value))
    return replace(current, stocks=tuple(stocks))


def clock(t):
    if t is None:
        return "—"
    m, s = divmod(max(0, ceil(t)), 60)
    return f"{m:02d}:{s:02d}"


def num(x):
    return "—" if x is None else str(x)


def mark(app, what):
    """只保存本局时刻。保留一帧间两次空袭的开销，避免将同一笔钱花两次。"""
    p = app._current_prestige_index()
    if what == "undo":
        for key in ("strike", "lift", "main", "ready", "strike_lock", "lift_lock"):
            app.skills.pop(("Nova", p, key), None)
        return
    now = app.game_time
    key = ("Nova", p, what)
    if what in ("strike", "lift"):
        opposite = "lift" if what == "strike" else "strike"
        # 空袭和空运不能在五秒内各消费一次。保留独立短锁，单项校准不能解开另一格。
        locked_at = app.skills.get(("Nova", p, what + "_lock"))
        if locked_at is not None and 0 <= now - locked_at < nova.SHARED:
            return
        app.skills["Nova", p, opposite + "_lock"] = now
        history = app.skills.get(key, ())
        period = nova.periods(p)[int(what == "lift")]
        # 手误重复点击，以最近一次为准。
        app.skills[key] = tuple(t for t in history if period <= now - t <= STALE) + (
            now,
        )
    elif what == "main":
        # 保留施放时已知的精通，短时断线不应让手计倒退最多 90 秒。
        app.skills[key] = now, visible(app, p).points
    elif what == "ready":
        app.skills[key] = now


def reconcile(skills, stamp, sample):
    """只淘汰有更新冷却佐证的手计。快照已包含此前支出，短锁本身不产生消费。"""
    if sample is None or sample.p not in range(4):
        return
    p = sample.p
    main = ("Nova", p, "main")
    if sample.warhead is not None and main in skills and skills[main][0] < stamp:
        skills.pop(main)
    for name, value in (("strike", sample.strike), ("lift", sample.lift)):
        lock = ("Nova", p, name + "_lock")
        if (
            lock in skills
            and skills[lock] < stamp
            and (value is not None or stamp - skills[lock] >= nova.SHARED)
        ):
            skills.pop(lock)
        if value is None:
            continue
        key = ("Nova", p, name)
        if key in skills:
            remaining = tuple(t for t in skills[key] if t >= stamp)
            if remaining:
                skills[key] = remaining
            else:
                skills.pop(key)
        ready = ("Nova", p, "ready")
        if name == "strike" and skills.get(ready, stamp) < stamp:
            skills.pop(ready)


def targets(events, now):
    """按出兵计时。两路同出保留两个需求，窗口波不提供伪精确时间。"""
    future = sorted(
        (e for e in events if e.get("wave") and e["t"] > now), key=lambda e: e["t"]
    )
    hits = []
    for e in future:
        if e.get("window"):
            break
        eta = e["t"] - now
        hits.append(eta)
        if "＋" in lane(e):
            hits.append(eta)
        if len(hits) >= 2:
            break
    return tuple(hits[:2])


@dataclass(frozen=True)
class Plan:
    p: int
    minerals: int | None
    age: int
    rate: int | None
    cost: int | None
    strike: int | None
    lift: int | None
    nuke: int | None
    nuke_end: float
    nuke_period: float
    due: tuple[float, ...]
    result: str
    next_action: str
    first: str | None
    units: tuple
    manual: bool
    manual_cd: bool
    points: int | None
    nuke_synced: bool = False
    nuke_alert: bool = False
    hero: bool | None = None
    reserve: nova_reserve.Advice | None = None

    def hover(self, index, *, compact=False):
        if index == -2:
            if self.reserve and self.reserve.spending is not None and self.minerals is not None:
                return ("cyan", f"{self.minerals}矿 · {self.age}秒前",
                        f"采{num(self.rate)} · 花约{num(self.reserve.spending)}/分")
            if compact:
                title = (
                    "矿量待同步"
                    if self.minerals is None
                    else f"{num(self.minerals)}矿·{self.age}秒前"
                )
                return "cyan", title, f"采集{num(self.rate)}/分·未扣支出"
            return (
                "cyan",
                f"快照 {num(self.minerals)} 矿 · {self.age}秒前"
                if self.minerals is not None
                else "矿量待同步",
                f"采集 {num(self.rate)}/分 · 不计后续支出",
            )
        if index == -3 or (index == -6 and self.p != 1):
            origin = "手动" if self.manual_cd else "冷却"
            return (
                "cyan",
                f"狮鹫号空袭 · {num(self.cost)} 矿",
                f"{origin} {clock(self.strike)} · {self.result}",
            )
        if index == -4:
            if self.reserve and self.reserve.check is not None:
                return ("gold", "波前核对 " + clock(self.reserve.check), self.next_action)
            return (
                "cyan",
                "下波 " + clock(self.due[0]) if self.due else "等待固定红点",
                self.next_action,
            )
        if self.p == 1:
            if not self.first:
                return ("cyan", "首建尚未确认", "可在战术页选择生产建筑")
            unit, stock = self.units[-5 - index]
            remaining = (
                "手填"
                if stock.manual
                else ("已满" if stock.count == 5 else clock(stock.remaining))
            )
            labels = {"完成": "✓", "在研": "◐", "未研": "○", "?": "?"}
            return (
                "cyan",
                f"{unit.name} {num(stock.count)}/5 {remaining}",
                " ".join(labels[t] + v for (_, v), t in zip(unit.techs, stock.tech)),
            )
        if index == -5:
            if self.p == 2:
                return ("cyan", "战术空运 · 200 矿", "冷却 " + clock(self.lift))
            if self.hero is False:
                return ("cyan", "战术聚变打击", "诺娃或幽灵学院不在场")
            if self.nuke_synced:
                return ("cyan", "战术聚变打击 · 充能", "实测推算 · 施放前请核对姿态")
            return (
                "cyan",
                "战术聚变打击 · 估计",
                "按零精通估算" if self.points is None else "使用后请标记校时",
            )
        return (
            "cyan",
            "第二路 " + clock(self.due[1]) if len(self.due) > 1 else "空袭规划",
            self.next_action,
        )

    def detail(self):
        line = f"矿速 {num(self.rate)}/分　快照 {num(self.minerals)} 矿　空袭 {num(self.cost)} 矿"
        line += f"\n冷却 {clock(self.strike)}　{self.result} · {self.next_action}"
        if self.reserve and self.due:
            a = self.reserve
            check = clock(a.check) if a.check is not None else "临战"
            line += f"\n核对 {check}　约花 {num(a.spending)}/分　波前约 {num(a.first)} 矿"
        if self.p == 1:
            line += "\n首建 " + (self.first or "待确认")
            for u, s in self.units:
                line += f"\n{u.name} {num(s.count)}/5　" + " · ".join(
                    name + state for (_, name), state in zip(u.techs, s.tech)
                )
        if self.p == 2:
            line += "\n战术空运 " + clock(self.lift) + " · 200 矿"
        if self.hero is False:
            line += "\n战术聚变打击 · 等待诺娃和幽灵学院"
        elif self.nuke_synced:
            line += (
                "\n战术聚变打击充能 " + clock(self.nuke) + "（实测推算，需核对姿态）"
            )
        elif self.nuke is None:
            line += "\n战术聚变打击 · 请在使用后标记"
        else:
            line += "\n战术聚变打击预计 " + clock(self.nuke)
            if self.points is None:
                line += "（按零精通）"
        if self.manual:
            line += " · 含手填"
        return line


def budget(p, bank, rate, cost, strike, lift, due):
    """bank 为截至当前估算的余额，可含小数。每一波各扣一次，不提前取整。"""
    period = nova.periods(p)[0]
    if not due:
        return "待定时", "等待固定红点"
    eta = due[0]
    if strike is not None and strike > eta:
        return "冷却中", "空袭晚 " + clock(strike - eta)
    if cost is None:
        return "待精通", "可手填空袭精通"
    if bank is None or rate is None:
        return "待矿量", "等待本人快照"

    def at(t):
        # 分两段累加的采矿时间可能把正好 700 矿算成 699.9999999999999。
        return floor(bank + rate * t / 60 + 1e-8)

    missing = cost - at(eta)
    if missing > 0:
        return f"差{missing}矿", "按不再花矿估算"
    if strike is None:
        return "待校时", "空袭冷却待核对"
    if len(due) < 2:
        return "预计可炸", "按不再花矿估算"
    eta2 = due[1]
    if eta2 - eta < period:
        if (
            eta2 - eta >= nova.SHARED
            and p == 2
            and lift is not None
            and lift <= eta2
            and at(eta2) >= cost + 200
        ):
            return "可炸一波", "可空运转场"
        return (
            ("选一路炸", "两路同出 · 选一路")
            if eta2 == eta
            else ("可炸一波", "第二波赶不上")
        )
    missing2 = 2 * cost - at(eta2)
    if missing2 > 0:
        return "可炸一波", f"第二波差{missing2}矿"
    return "预计可炸", "两波都能接"


def demo_sample(p):
    stocks = tuple(
        (u.icon, nova.Stock(*s))
        for units in nova.ROSTER.values()
        for u, s in zip(
            units,
            (
                (3, 48, ("完成", "完成")),
                (1, 96, ("完成", "在研")),
                (5, None, ("未研", "完成")),
            ),
        )
    )
    return nova.Sample(
        p, 462, 1140, 30, 0, 18 if p != 2 else 47, 5, "星港" if p == 1 else None, stocks
    )


def visible(app, p):
    now = app.game_time
    sample = app._nova if app.in_game else None
    stamp = app._live_time
    if app.demo and app.in_game:
        sample = demo_sample(p)
        stamp = 1378 + max(0, (now - 1378) // 30) * 30
    if sample is None or not 0 <= now - stamp <= STALE:
        sample = nova.Sample(p)
        stamp = now
    elif sample.p != p:
        # 本人经济与两项精通不受威望影响，跨威望不沿用冷却、首建或库存。
        sample = nova.Sample(
            p,
            sample.minerals,
            sample.rate,
            sample.discount,
            sample.nuke,
            hero=sample.hero,
        )
    age = now - stamp
    values = app.task_inputs

    def manual(key, limit, fallback):
        v = values.get(("Nova", key), "—")
        if isinstance(v, str) and v.isdecimal() and len(v) <= 2 and int(v) <= limit:
            return int(v)
        return fallback

    discount = manual("discount", 30, sample.discount)
    charge = sample.warhead
    n_mastery = manual("mastery", 30, charge.mastery if charge else sample.nuke)
    cost = None if discount is None else 1000 - 10 * discount
    skill = app.skills

    def uses(key):
        return tuple(t for t in skill.get(("Nova", p, key), ()) if 0 <= t <= now)

    last, points_at_cast = skill.get(("Nova", p, "main"), (None, None))
    if last is not None and not 0 <= last <= now:
        last = None
    if last is not None and n_mastery is None:
        n_mastery = points_at_cast
    initial, cd = nova.nuke_periods(p, n_mastery or 0)
    synced = charge is not None and (last is None or last < stamp)
    if synced:
        nuke_end = stamp + charge.remaining
        nuke = max(0, ceil(nuke_end - now))
    else:
        nuke_end = initial if last is None else last + cd
        nuke = max(0, ceil(nuke_end - now)) if nuke_end >= now - READY_GRACE else None
    if sample.hero is False:
        nuke = None
    # 已满记录不含实际转好时刻。每次刷新都重报“已满”会制造虚假施放。
    nuke_alert = nuke is not None and (not synced or charge.remaining > 0)

    def timer(key, raw, period):
        history = uses(key)
        cast = history[-1] if history else -1
        ready = skill.get(("Nova", p, "ready"), -1) if key == "strike" else -1
        if ready > now:
            ready = -1
        if raw is not None and max(cast, ready) < stamp:
            return max(0, raw - age), False
        if ready >= 0 and ready > cast:
            return (0, True) if now - ready <= STALE else (None, False)
        if cast >= 0:
            left = cast + period - now
            return (max(0, left), True) if left >= -READY_GRACE else (None, False)
        # 首次等待结束后无法排除已经施放过。
        return None, False

    sc, lc = nova.periods(p)
    strike, manual_cd = timer("strike", sample.strike, sc)
    lift, manual_lift = timer("lift", sample.lift, lc)

    # 只限制另一项的最早可用时间，不把共用短锁当成另一次花矿。
    def shared_wait(key, value, raw):
        used = skill.get(("Nova", p, key + "_lock"))
        if (
            used is None
            or used > now
            or value is None
            or (raw is not None and used < stamp)
        ):
            return value
        return max(value, used + nova.SHARED - now)

    locked = shared_wait("strike", strike, sample.strike)
    manual_cd = manual_cd or locked != strike
    strike = locked
    lift = shared_wait("lift", lift, sample.lift)
    if now < 120:
        strike = max(120 - now, strike or 0)
        lift = max(120 - now, lift or 0)
    bank = None
    spent = 0
    if sample.minerals is not None and sample.rate is not None and cost is not None:
        # 同刻手记可能在关键帧前也可能在后。主技能整段冷却和另一格五秒锁
        # 同时出现，才能确认本帧的矿量已扣过这次费用。单独的短锁不代表消费。
        reflected = None
        if stamp >= 120:
            if sample.strike == sc and sample.lift == nova.SHARED:
                reflected = "strike"
            elif sample.lift == lc and sample.strike == nova.SHARED:
                reflected = "lift"
        spent = sum(
            fee
            for k, fee in (("strike", cost), ("lift", 200))
            for t in uses(k)
            if stamp <= t <= now and not (t == stamp and k == reflected)
        )
        bank = sample.minerals + sample.rate * age / 60 - spent
    due = targets(app.active_schedule().get("events", ()), now) if app.in_game else ()
    result, action = budget(p, bank, sample.rate, cost, strike, lift, due)
    reserve = None
    planner = getattr(app, "_nova_reserve", None)
    if planner and not app.demo and app.in_game and sample.minerals is not None:
        reserve = planner.forecast(sample, now, stamp, due, cost, spent, strike,
                                   app.cfg.get("lead_seconds", 15))
        result, action = nova_reserve.adjust(result, action, reserve, due, cost, sc, strike)
    if now < 120 and due and due[0] + now >= 120 and result in ("预计可炸", "可炸一波"):
        action = "首发按 02:00 估算"
    first = None
    units = []
    if p == 1:
        choice = values.get(("Nova", "first"))
        first = choice if choice in nova.FIRST else sample.first
        for u in nova.ROSTER.get(first, ()):
            s = dict(sample.stocks).get(u.icon, nova.Stock())
            count = manual(u.icon, 5, None)
            if count is not None:
                s = replace(s, count=count, remaining=None, manual=True)
            elif s.remaining is not None:
                # 等待下一帧确认补充，不能擅自把未观察到的库存加一。
                left = ceil(s.remaining - age)
                s = replace(
                    s,
                    remaining=left if left > 0 else None,
                    count=s.count if left > 0 else None,
                )
            units.append((u, s))
    has_manual = any(
        k == "Nova" and v not in ("—", "自动") for (k, _), v in values.items()
    )
    return Plan(
        p,
        sample.minerals,
        int(age),
        sample.rate,
        cost,
        ceil(strike) if strike is not None else None,
        ceil(lift) if lift is not None else None,
        nuke,
        nuke_end,
        cd,
        due,
        result,
        action,
        first,
        tuple(units),
        has_manual or manual_cd or manual_lift,
        manual_cd,
        n_mastery,
        synced,
        nuke_alert,
        sample.hero,
        reserve,
    )
