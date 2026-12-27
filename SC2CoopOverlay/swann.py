"""斯旺的重工厂。只读 live 已确认的本人槽。图纸与舰队台词只在挂件显示。"""

from dataclasses import dataclass

STALE = 45
FLEET_MIN = 11
SHOW_SECONDS = 4
PLANS = ("plan", "我从我的老朋友那里", "弄到了一些图纸。")
FLEET = "思旺舰队降临"  # 彩蛋用玩家指定的写法。指挥官名仍用国服的「斯旺」。

# EngineeringBayResearch 的 Research1、2、21、23。P2 的强化和等级解锁不计第二次。
TECH = (
    ("HiSecAutoTracking", "瞬时自动追踪", "射程"),
    ("TerranBuildingArmor", "建筑护甲", "护甲"),
    ("FireSuppressionSystems", "消防系统", "消防"),
    ("SwannTurretIncreasedAttackSpeed", "KMC自动填弹装置", "填弹"),
)


@dataclass(frozen=True)
class Factories:
    ground: int
    flying: int

    @property
    def total(self):
        return self.ground + self.flying


def factories(units, slot):
    """FactoryLiftOff 是形态转换。只加两个形态的现存数，不加累计建造量或附件。"""
    if slot not in (0, 1) or not units:
        return None

    def count(key):
        if key not in units:
            return 0
        # probe.records 固定提供四个槽位。异常或不完整帧不拿来报彩蛋。
        row = units[key]
        if not row or len(row) != 4 or not row[slot]:
            raise ValueError(key)
        n = row[slot][0]
        if type(n) is not int or not 0 <= n < 65535:
            raise ValueError(key)
        return n

    try:
        result = Factories(count("Factory"), count("FactoryFlying"))
        if not result.total and not any(
            count(k) for k in ("SCV", "CommandCenter", "CommandCenterFlying")
        ):
            return None
    except (IndexError, TypeError, ValueError):
        return None
    return result


@dataclass(frozen=True)
class Engineering:
    # 0 未完成，1 已完成，2 研究中。当前只数已完成，取消研究后自动恢复。
    states: tuple

    def label(self):
        return f"{self.states.count(1)}/{len(TECH)}"

    def names(self, code, short=False):
        return "、".join(
            row[2 if short else 1]
            for row, state in zip(TECH, self.states)
            if state == code
        )

    def note(self):
        parts = []
        if 2 in self.states:
            parts.append(self.names(2, True) + "在研")
        if 0 in self.states:
            parts.append("缺" + self.names(0, True))
        return " · ".join(parts) or "建筑科技全部完成"


def engineering(entries, slot):
    if slot not in (0, 1) or not entries:
        return None
    states = []
    for key, _, _ in TECH:
        row = entries.get(key)
        if row is None:
            # 关键帧是稀疏表，未研究的项目可能没有独立记录。
            states.append(0)
            continue
        if len(row) != 4 or not row[slot] or len(row[slot]) != 3:
            return None
        done, queued, _ = row[slot]
        if done not in (0, 1) or queued not in (0, 1) or done + queued > 1:
            return None
        states.append(done + 2 * queued)
    return Engineering(tuple(states))


@dataclass(frozen=True)
class Reading:
    factory: Factories | None = None
    bay: Engineering | None = None

    def hover(self, index):
        f, b = self.factory, self.bay
        if index == -2:
            if not f:
                return "cyan", "本人重工厂", "等待本局有效快照"
            return (
                "cyan",
                f"重工厂共 {f.total} 座",
                f"落地 {f.ground}  ·  升空 {f.flying}",
            )
        if not b:
            return "cyan", "工程站 · 建筑科技", "等待本局有效快照"
        return "cyan", "工程站 · 已完成 " + b.label(), b.note()

    def detail(self):
        f, b = self.factory, self.bay
        rows = [
            f"重工厂 {f.total} 座　落地 {f.ground}　升空 {f.flying}"
            if f
            else "重工厂　待同步"
        ]
        if b:
            rows.append("工程站　建筑科技 " + b.label())
            for state, name in ((1, "完成"), (2, "研究中"), (0, "未完成")):
                if state in b.states:
                    rows.append(name + "　" + b.names(state))
        else:
            rows.append("工程站　待同步")
        return "\n".join(rows)


def measure(data, slot):
    return Reading(factories(data["unit"], slot), engineering(data["entry"], slot))


class Workshop:
    def __init__(self):
        self.sample = None
        self.intro_until = None
        self.fleet_until = None

    def visible(self, a):
        if not a.in_game:
            return None
        if a.demo:
            elapsed = a.game_time - 1378
            bay = (
                Engineering((1, 1, 0, 2)) if elapsed < 6 else Engineering((1, 1, 0, 1))
            )
            if elapsed < 6:
                return Reading(Factories(8, 2), bay)
            return Reading(Factories(8, 3) if elapsed < 10 else Factories(2, 9), bay)
        if a._sync_commander_id == "Swann" and 0 <= a.game_time - a._live_time <= STALE:
            return self.sample
        return None

    def speech(self, a, view, sample, normal, alerts, index):
        if not a.in_game or alerts:
            return normal
        if index in (-2, -3):
            return (sample or Reading()).hover(index)
        if (
            a._hover
            or index >= 0
            or view.active
            or view.urgent
            or (view.wave and view.wave.get("window"))
        ):
            return normal
        now = a.game_time
        if a.demo:
            elapsed = now - 1378
            if 0 <= elapsed < SHOW_SECONDS:
                return PLANS
            if 6 <= elapsed < 6 + SHOW_SECONDS:
                return self.fleet(normal)
            return normal

        # 开始前留足四秒。红点、攻防、战损或悬停打断时，计时不会重置。
        free = (
            view.seconds is None or view.seconds > a.cfg["lead_seconds"] + SHOW_SECONDS
        )
        if sample and sample.factory and sample.factory.total >= FLEET_MIN:
            if self.fleet_until is None and free:
                self.fleet_until = now + SHOW_SECONDS
                self.intro_until = now
            if self.fleet_until is not None and now < self.fleet_until:
                return self.fleet(normal)
        identified = (
            a._sync_commander_id == "Swann"
            or a._manual_identity
            or not a.cfg["auto_commander"]
        )
        if identified and self.intro_until is None and free and 3 <= now < 90:
            self.intro_until = now + SHOW_SECONDS
        if self.intro_until is not None and now < self.intro_until:
            return PLANS
        return normal

    @staticmethod
    def fleet(normal):
        return "fleet", FLEET, normal[1] if normal else "重工厂编队就绪"
