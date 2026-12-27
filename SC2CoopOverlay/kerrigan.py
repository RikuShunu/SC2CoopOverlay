"""凯瑞甘的网络、吸收光环和定身波。所有时间均为游戏秒。
优先用本人玩家区段内的技能冷却，缺失时保留手记和掉落估算。
"""

from dataclasses import dataclass
from math import ceil
from probe import cooldowns, player_timers

OMEGA = 60
STALE = 45
SPELLS = {"aura": ("吸收光环", 240, 120), "wave": ("定身波", 600, 180)}
DROPS = ["KerriganVoidCoopEconDrop" + s for s in ("LT1", "1", "2", "3", "4", "5")]


@dataclass(frozen=True)
class Sample:
    total: int | None
    exits: int | None
    drops: int | None
    efficiency: bool | None
    hero: bool | None
    built: int | None = None
    cooldowns: tuple[tuple[float, int], tuple[float, int]] | None = None
    networks: tuple[float, ...] | None = None


def _cooldowns(blob, slot):
    # 地图上也会出现大量同名、零冷却的光环物件。
    return player_timers(blob, slot, (
        (b"Abil/KerriganVoidCoopEconDrop", (0, 96, 120)),
        (b"Abil/KerriganVoidCoopCrushingGripWave", (144, 180, 600)),
    ))


def measure(data, me, blob=b""):
    """由 live.read_frame 核对身份后调用。只数已生效建筑，普通虫道不套用欧米茄冷却。"""
    units, created, entries = (data[k] for k in ("unit", "created", "entry"))
    if me not in (0, 1) or not units:
        return None

    def active(name):
        return units[name][me][0] if name in units else 0

    if not any(
        active(k)
        for k in ("Drone", "Hatchery", "Lair", "Hive", "NydusNetwork", "K5Kerrigan")
    ):
        return None

    def completed(key):
        if key in entries and entries[key][me][0] in (0, 1):
            return bool(entries[key][me][0])

    def count(key):
        return created[key][me] if key in created else 0

    total = active("NydusNetwork")
    if not 0 <= total <= 200:
        return None
    # 有本人高阶出口或专属升级才采用 60 秒规则，低等级普通虫道只显示总数。
    omega = completed("VoidCoopGreaterNydusWorm") or count("GreaterNydusWorm") > 0
    exits = count("GreaterNydusWorm") if omega and not count("NydusCanal") else None
    if exits is not None and exits < active("GreaterNydusWorm"):
        exits = None
    hero = (
        False
        if active("KerriganReviveCocoon")
        else True
        if active("K5Kerrigan")
        else None
    )
    drops = sum(count(k) for k in DROPS)
    # 在建网络也可能带技能。数量与已完成建筑不一致时沿用区间估计。
    networks = None
    if total and exits is not None:
        waits = cooldowns(blob, me + 1, None, b"Abil/BuildNydusCanal", (0, OMEGA))
        if waits and len(waits) == total:
            networks = waits
    return Sample(
        total,
        exits,
        drops,
        completed("K5Cooldowns"),
        hero,
        count("NydusNetwork") if "NydusNetwork" in created else None,
        _cooldowns(blob, me),
        networks,
    )


@dataclass(frozen=True)
class Spell:
    key: str
    lo: int
    hi: int
    cd: int
    source: str

    @property
    def label(self):
        if self.source == "复活中":
            return "—"
        if self.hi <= 0:
            return "?" if self.source == "首轮" and self.hi < -8 else "✓"
        if self.hi != self.lo:
            return "≈" + str(self.hi) if self.lo > 0 else "?"
        return str(self.hi)

    @property
    def detail(self):
        if self.source == "复活中":
            return "英雄复活中"
        if self.label == "?":
            return "请核对技能栏" if self.hi < 0 else "可能已好"
        if self.hi <= 0:
            return "预计就绪"
        if self.lo != self.hi:
            return f"{max(self.lo, 0)}–{self.hi} 秒"
        return f"{self.hi} 秒"


@dataclass(frozen=True)
class View:
    worm: str | None
    worm_info: str
    aura: Spell
    wave: Spell
    efficiency: bool
    alive: bool | None
    p: int

    def hover(self, row):
        if row == -2 and self.worm is not None:
            return ("cyan", "虫道可用 / 总数  " + self.worm, self.worm_info)
        if row in (-3, -4):
            s = self.aura if row == -3 else self.wave
            title = SPELLS[s.key][0] + (
                " ×2" if s.key == "aura" and self.p == 3 else ""
            )
            return ("cyan", title + " · " + s.detail, s.source + " · 点按记释放")
        return None

    def explain(self):
        lines = []
        if self.worm is not None:
            lines.append(f"虫道可用 / 总数  {self.worm}　{self.worm_info}")
        lines.extend(
            f"{SPELLS[s.key][0]}　{s.detail}（{s.source}）"
            for s in (self.aura, self.wave)
        )
        return "\n".join(lines)

    def alarm(self, sec):
        if self.alive is False:
            return ""
        # 有确定释放时刻才报五秒。由资源掉落反推时只提示核对。
        for spell in (self.aura, self.wave):
            title = SPELLS[spell.key][0]
            if spell.lo == spell.hi and 0 < spell.hi <= 5:
                return title + "快好了"
            if -4 < spell.hi <= 0:
                return title + ("预计就绪" if spell.source != "首轮" else " · 看技能栏")
        if sec is not None and 18 < sec <= 24:
            keys = [s.key for s in (self.aura, self.wave) if s.hi <= 0]
            if len(keys) == 2:
                return "检查光环和定身波"
            if keys == ["aura"]:
                return "双倍资源 · 留光环" if self.p == 3 else "接敌前看吸收光环"
            if keys == ["wave"]:
                return "接敌前看定身波"
        return ""


class Tracker:
    def __init__(self):
        self.t = None
        self.raw = None
        self.spawns = []  # (最早、最晚时间) 的自动记录
        self.manual = []  # 上一帧后手动记录的下虫
        self.manual_log = []  # 手计独立保存最近一分钟，快照中断不会抹掉手记
        self.horizon = None
        self.drop_window = None
        self.cast_at = {}
        self.tech_at = None
        self.karax = False

    def observe(self, t, sample):
        if self.t is not None and t <= self.t:
            return
        prev, last = self.raw, self.t
        self.t, self.raw = t, sample
        if not sample or not prev or t - last > STALE:
            prev = None
            self.spawns.clear()
            self.horizon = t
        if not sample:
            return
        if sample.efficiency and self.tech_at is None:
            self.tech_at = t
        if (
            prev
            and sample.drops is not None
            and prev.drops is not None
            and sample.drops > prev.drops
        ):
            # 资源的产生并非施法时刻。同次光环可以在两帧中掉落多次，不重复起表。
            if (not self.drop_window or t >= self.drop_window[0] + 96) and (
                "aura" not in self.cast_at or t >= self.cast_at["aura"] + 96
            ):
                self.drop_window = (max(240, last - 18), t) if t >= 240 else None

        if sample.cooldowns:
            # 下一帧已实测的技能不再被过期手记或同次资源掉落重新起表。
            for key, (_, period) in zip(SPELLS, sample.cooldowns):
                if period or sample.hero:
                    if self.cast_at.get(key, t) < t:
                        self.cast_at.pop(key)
                    if key == "aura":
                        self.drop_window = None
        self.spawns = [(a, b) for a, b in self.spawns if b + OMEGA > t]
        self.manual = [x for x in self.manual if x + OMEGA > t]
        if sample.total == 0:
            self.spawns.clear()
            # 网络全毁后，旧网络上的冷却不能扣在重建的网络上。手填总数另用 manual_log。
            self.manual = [at for at in self.manual if at >= t]
            self.horizon = t - OMEGA
            return
        if sample.exits is None:
            self.spawns.clear()
            self.horizon = t
            return
        if sample.networks:
            # 全部网络都已核实。新一帧缺冷却时仍从这一组时刻外推，
            # 不再恢复已被实测校正的旧手记。手填总数另用 manual_log。
            self.manual = [
                at for at in self.manual
                if at > t or (at == t and OMEGA not in sample.networks)
            ]
            self.spawns = [(t + left - OMEGA,) * 2 for left in sample.networks if left > 0]
            self.horizon = t - OMEGA
            return
        # 数量下降、同一帧拆建、计数回绕时不知道哪座在冷却。先等一轮。
        if (
            not prev
            or prev.exits is None
            or prev.exits > sample.exits
            or prev.total > sample.total
            or (
                prev.built is not None
                and sample.built is not None
                and sample.built - prev.built > sample.total - prev.total
            )
        ):
            self.spawns.clear()
            self.horizon = t
            if sample.exits == 0:
                self.horizon = t - OMEGA
            return
        if prev.total == 0 or sample.exits == 0:
            self.horizon = t - OMEGA
        delta = sample.exits - prev.exits
        if delta > sample.total:
            self.spawns.clear()
            self.horizon = t
            return
        # 先匹配手点的虫，避免下一帧又减掉一次。允许约 4 秒的出土延迟。
        for mark in list(self.manual):
            if delta and last - 4 <= mark <= t:
                self.manual.remove(mark)
                self.spawns.append((mark, mark))
                delta -= 1
        self.spawns.extend([(last, t)] * delta)

    def cast(self, key, now):
        if key == "worm":
            if not self.manual_log or now - self.manual_log[-1] >= 0.35:
                self.manual_log = [at for at in self.manual_log if at + OMEGA > now]
                self.manual_log.append(now)
                # 先收到同刻的整段冷却，再点虫，和先点虫再收到该帧只计一次。
                if not (self.t == now and self.raw and self.raw.networks
                        and OMEGA in self.raw.networks):
                    self.manual.append(now)
        elif key in SPELLS:
            self.cast_at[key] = now
        elif key == "undo":
            self.cast_at.clear()
            self.manual.clear()
            self.manual_log.clear()

    def network(self, now, total, manual_total, fresh):
        before = "—" if total is None else str(total)
        if total is None:
            return "—/—", "等本人快照或手填总数"
        if not total:
            return "0/0", "没有已完成的网络"
        manual = [(v, v) for v in self.manual if now - OMEGA < v <= now]
        if manual_total:
            in_cd = sum(now - OMEGA < x <= now for x in self.manual_log)
            return f"{max(0, total - in_cd)}/{total}", "手计 · 点虫记一次"
        if not fresh or self.raw.exits is None:
            return "—/" + before, "等坑道虫欧米茄记录"
        if self.raw.networks:
            age = max(0, now - self.t)
            waits = [cd - age for cd in self.raw.networks if cd > age]
            newer = [at + OMEGA - now for at, _ in manual if at >= self.t]
            waits.extend(newer)
            note = "下一座约 %d 秒" % ceil(min(waits)) if waits else "全部就绪"
            source = "实测＋手计" if newer else "实测冷却"
            return f"{max(0,total - len(waits))}/{total}", source + " · " + note
        marks = self.spawns + manual
        # 最近一次采样前可能已有网络在冷却，先补齐一轮观察。
        if self.horizon is None or now - self.horizon < OMEGA:
            return "—/" + before, "首轮采样中"
        low = max(0, total - sum(b + OMEGA > now for a, b in marks))
        high = max(0, total - sum(a + OMEGA > now for a, b in marks))
        # 未观察到凯拉克斯的面板按键。60 秒是保守上限，不能据此判定全在冷却。
        if self.karax and low < total:
            return f"≥{low}/{total}", "凯拉克斯可能加速"
        if low != high:
            return f"{low}–{high}/{total}", "冷却区间 · 点虫记一次"
        return f"≈{low}/{total}", "快照估计 · 点虫记一次"

    def view(self, now, p, inputs, demo=False):
        def field(name):
            return inputs.get(("Kerrigan", name), "—")

        fresh = self.raw is not None and (demo or 0 <= now - self.t <= STALE)
        custom = field("network") not in ("—", "")
        total = int(field("network")) if custom else self.raw.total if fresh else None
        worm, note = self.network(now, total, custom, fresh)
        if p == 1:
            worm, note = None, ""
        override = field("efficiency")
        tech = (
            self.tech_at is not None and (demo or self.tech_at <= now)
            if override in ("自动", "—")
            else override == "已学"
        )

        def spell(key):
            _, first, base = SPELLS[key]
            if fresh and self.raw.hero is False:
                return Spell(key, 0, 0, base, "复活中")
            start = self.cast_at.get(key)
            if start is not None and start > now:
                start = None
            if fresh and self.raw.cooldowns and (start is None or start < self.t):
                remaining, period = self.raw.cooldowns[int(key == "wave")]
                if period or self.raw.hero:
                    # 已就绪的帧只点亮标志，不在每次轮询后重报一次。
                    left = ceil(remaining - max(0, now - self.t)) if remaining else -9
                    return Spell(key, left, left, period or (round(base * .8) if tech else base), "实测冷却")
            window = self.drop_window if key == "aura" else None
            # 精确手记优先于同一次光环产生的掉落，后续新一轮照常探测。
            if window and window[1] <= now and (start is None or window[1] >= start + 96):
                a, b = window
                source = "掉落估算"
            elif start is not None:
                a = b = start
                source = "点按计时"
            else:
                return Spell(key, ceil(first - now), ceil(first - now), first, "首轮")
            cd = round(base * 0.8) if tech else base
            if tech and override in ("自动", "—") and self.tech_at > a and not demo:
                # 施放之后才见到完成标志，暂不假定在转的冷却会被追溯缩短。
                return Spell(
                    key, ceil(a + cd - now), ceil(b + base - now), base, "专精过渡"
                )
            return Spell(key, ceil(a + cd - now), ceil(b + cd - now), cd, source)

        return View(
            worm,
            note,
            spell("aura"),
            spell("wave"),
            tech,
            self.raw.hero if fresh else None,
            p,
        )


def visible(app):
    if not app.in_game:
        return None
    return app._kerrigan.view(
        app.game_time, app._current_prestige_index(), app.task_inputs, app.demo
    )
