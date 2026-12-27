"""阿拉纳克。只读本人稀疏单位表，手填值仅影响本局，不从献祭数反推层数。"""

import struct
from dataclasses import dataclass
from math import ceil, isfinite

import balance
from probe import cooldown, player_zone

EMPOWER = 120
STALE = 45
VALID = range(4)
MASTERY = "MasteryAlarakEmpowerMeSlavesDuration"


def _key(name):
    return struct.pack("<BH", 1, len(name)) + name


_PRE = _key(b"Abil/AlarakKnockback")
_POWER = _key(b"Abil/AlarakEmpower")
_POST = _key(b"Abil/AlarakACDeadlyCharge")


def player_clock(blob, period):
    """供奉我属于玩家冷却表。只认完整连续的三项，并且整份快照只能有一组。
    仅在 read_frame 的双人槽位和本人唯一英雄均已核对之后使用。
    """
    found = None
    pos = 0
    while (at := blob.find(_POWER, pos)) >= 0:
        pos = at + len(_POWER)
        before = at - 12 - len(_PRE)
        if (
            before < 0
            or not blob.startswith(_PRE, before)
            or not blob.startswith(_POST, pos + 12)
        ):
            continue
        tail = pos + 12 + len(_POST)
        if tail + 12 > len(blob):
            return None
        for start in (at - 12, tail):
            left, span, flags = struct.unpack_from("<III", blob, start)
            if left > span or flags:
                return None
        remain, total, reserved = struct.unpack_from("<III", blob, pos)
        if found is not None or reserved or total != period * 65536 or remain > total:
            return None
        found = remain / 65536
    return found


@dataclass(frozen=True)
class Sample:
    p: int
    s: int | None = None
    a: int | None = None
    ships: int | None = None
    mother: int | None = None
    wait: float | None = None
    duration: int | None = None
    ally: str = ""


def measure(blob, data, slot, p, ally, invalid=()):
    if slot not in (0, 1) or p not in VALID or ally == "Alarak":
        return None

    def count(key, index=slot, table="unit"):
        if (table, key) in invalid:
            return None
        rows = data[table].get(key)
        if rows is None:
            return 0 if table == "unit" else None
        if not isinstance(rows, (tuple, list)) or len(rows) != 4:
            return None
        row = rows[index]
        if not isinstance(row, (tuple, list)) or len(row) != 3:
            return None
        value = row[0]
        return value if type(value) is int and 0 <= value <= 400 else None

    if not any(
        count(key) for key in ("Nexus", "Probe", "AlarakCoop", "CoopCasterAlarak")
    ):
        return None
    wait = duration = mother = ships = None
    if p == 2 and count("AlarakCoop") == 1 and count("AlarakCoop", 1 - slot) == 0:
        zone = player_zone(blob, slot)
        # 纯合成片段兼容旧格式。检测到玩家区时不允许搜索到队友或脚本中的同名表。
        if zone:
            wait = player_clock(zone[1], EMPOWER)
        elif b"\x01\x05\0Spray" not in blob:
            wait = player_clock(blob, EMPOWER)
        mastery = count(MASTERY, table="entry")
        if mastery is not None and mastery <= 30:
            duration = 20 + mastery
    if p == 3:
        ships = count("VoidRayTaldarim")
        mother = count("SOAMothershipv4")
        if mother == 1:
            # 首次召回前，实测为 0/0。只有母舰唯一且技能归属相符时才算就绪。
            wait = cooldown(
                blob, slot + 1, None, b"Abil/AlarakMothershipMassRecall", (0, 60)
            )
        elif mother != 0:
            mother = None
    return Sample(
        p,
        count("Supplicant"),
        count("HighTemplarTaldarim"),
        ships,
        mother,
        wait,
        duration,
        ally,
    )


def num(n):
    return "—" if n is None else str(n)


def clock(seconds):
    if seconds is None:
        return "—"
    if seconds <= 0:
        return "就绪"
    return f"{seconds // 60}:{seconds % 60:02}"


@dataclass(frozen=True)
class Reading:
    p: int
    s: int | None
    a: int | None
    use: int | None
    reserve: int
    maxed: int | None
    ships: int | None
    mother: int | None
    wait: int | None
    active: int | None
    ready: bool | None
    manual: bool

    @property
    def margin(self):
        if self.s is not None and self.use is not None:
            return self.s - self.use - self.reserve

    @property
    def missing(self):
        return max(0, -(self.margin or 0))

    @property
    def verdict(self):
        if self.ready is None:
            return "待定"
        return "赶得上" if self.ready else "赶不上"

    @property
    def recall(self):
        if self.mother == 0:
            return "无母舰"
        return clock(self.wait)

    def hover(self, idx):
        if idx == -2:
            return (
                "cyan",
                f"死徒 {num(self.s)} · 晋升者 {num(self.a)}",
                f"本轮献祭 {num(self.use)} · 预留 {self.reserve}",
            )
        if self.p == 2:
            if idx == -3:
                return "cyan", "死亡舰队 · 禁用", "P2 无法召唤死亡舰队"
            if self.active:
                return (
                    "cyan",
                    f"供奉我 · 剩 {self.active} 秒",
                    "下波覆盖或再开 · " + self.verdict,
                )
            return (
                "cyan",
                ("手计" if self.manual else "供奉我") + " · " + clock(self.wait),
                "下波 · " + self.verdict,
            )
        if self.p == 3:
            if idx == -3:
                return "cyan", "毁灭者 · " + num(self.ships), "仅统计本人已入场单位"
            return "cyan", "母舰 · 群体召回", self.recall
        if idx == -3:
            return "cyan", f"晋升者 · {num(self.a)} 名", "默认每名献祭一次"
        if self.p == 1:
            return "cyan", "满级机械 · " + num(self.maxed), "10层 · 战术页手填"
        return "cyan", "本轮献祭后净余 " + num(self.margin), "已扣除预留与本轮献祭"

    def detail(self):
        msg = f"死徒 {num(self.s)} · 晋升者 {num(self.a)}　献祭 {num(self.use)} ＋ 预留 {self.reserve}"
        if self.margin is not None:
            msg += (
                f"　缺 {self.missing} 名" if self.missing else f"　净余 {self.margin}"
            )
        if self.p == 1:
            msg += "\n10层机械 " + num(self.maxed) + " · 暂仅支持手填总数"
        if self.p == 2:
            msg += (
                "\n供奉我 "
                + clock(self.wait)
                + ("（手计）" if self.manual else "")
                + " · 下波"
                + self.verdict
                + " · 禁用死亡舰队"
            )
        if self.p == 3:
            msg += "\n毁灭者 " + num(self.ships) + " · 母舰召回 " + self.recall
        return msg


def visible(app, p, eta=None):
    """冷却与红点用同一游戏时刻。窗口、接敌、数据过期时不猜赶不赶得上。"""
    now = app.game_time
    age = now - app._live_time
    sample = app._highlord
    if app.demo:
        age = 0
        dt = now - 1378
        sample = Sample(p, 11 if dt < 7 else 3, 4, 12, 1, max(0, 24 - dt), 30)
    if (
        not app.in_game
        or not sample
        or sample.p != p
        or not isfinite(age)
        or not 0 <= age <= STALE
    ):
        sample = Sample(p)
        age = 0

    def val(key, default=None):
        v = app.task_inputs.get(("Alarak", key))
        return int(v) if v and v != "—" else default

    s = val("s", sample.s)
    a = val("a", sample.a)
    use = val("use", a)
    reserve = val("reserve", balance.SUPPLICANT_RESERVE)
    maxed = val("maxed", 3 if app.demo else None) if p == 1 else None
    mark = app.skills.get(("Alarak", "main")) if p == 2 else None
    manual = mark is not None and 0 <= now - mark < EMPOWER
    wait = active = ready = None
    if manual:
        wait = EMPOWER - now + mark
    elif sample.wait is not None:
        wait = max(0, sample.wait - age)
    if p == 2 and wait is not None:
        if sample.duration is not None:
            active = max(0, wait - EMPOWER + sample.duration)
        if eta is not None and eta >= 0:
            # 精通未知时，基础持续 20 秒仍是可以保证的覆盖下界。
            minimum = active if active is not None else wait - EMPOWER + 20
            if wait <= eta or minimum > eta:
                ready = True
            elif active is not None or wait - EMPOWER + 50 <= eta:
                ready = False
    return Reading(
        p,
        s,
        a,
        use,
        reserve,
        maxed,
        sample.ships,
        sample.mother,
        ceil(wait) if wait is not None else None,
        ceil(active) if active is not None else None,
        ready,
        manual,
    )
