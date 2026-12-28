"""波次选择的唯一入口。所有时间均为游戏秒，坐标说的是出兵方向。"""

import re
from dataclasses import dataclass
from math import ceil

from engine import extract_tier


def mission_spawns(schedule):
    """克哈和快车的常规进攻按任务秒发令，敌军分别在约 1.8 和 1.9 秒后生成。

    只平移普通波次。原始 base 留给血盾样本、清场记录和播报去重。
    """
    rows = [
        dict(e, t=e["t"] + 2, ping_slack=5) if e.get("wave") else e
        for e in schedule.get("events", ())
    ]
    return dict(schedule, events=sorted(rows, key=lambda e: e["t"]))


def wave_tiers(wave):
    """合并同秒各路的显式科技级。神庙 A 的两路有时写在同一条方向标签中。"""
    if not wave:
        return ()
    result = {}
    for route in (wave, *wave.get("same_time", ())):
        tier = extract_tier(route.get("meta", ""))
        if tier:
            result[tier] = None
        # 左上T4＋右下T3 的中文与 T 之间没有正则单词边界。
        for tier in re.findall(
            r"(?<![A-Za-z0-9_])T[1-7](?![A-Za-z0-9_]|\.\d)", route.get("label", "")
        ):
            result[tier] = None
    return tuple(result)


def grouped(waves):
    """同秒共用一个预警，保留首路 base 和所有同秒记录，不改动地图时间表。"""
    buckets = {}
    for e in waves:
        buckets.setdefault(e["t"], []).append(e)
    return [
        routes[0] if len(routes) == 1 else dict(routes[0], same_time=tuple(routes[1:]))
        for routes in buckets.values()
    ]


def lane(e):
    if not e:
        return ""
    s = e.get("label", "").replace("红点-", "").removeprefix("红点").strip(" ·")
    s = re.sub(r"T\d+", "", s)
    s = re.sub(r"\s*[&+]\s*", "＋", s).replace(" 或 ", "或").replace("空投-", "空投·")
    first = s or "红点"
    if e.get("same_time"):
        return "＋".join(dict.fromkeys([first, *(lane(r) for r in e["same_time"])]))
    return first


@dataclass(frozen=True)
class View:
    wave: dict | None
    active: bool
    urgent: bool
    seconds: int | None
    following: dict | None
    now: float
    simultaneous: tuple = ()
    previous: tuple = ()
    upcoming: dict | None = None

    @property
    def lanes(self):
        return lane(self.wave)

    @property
    def gathering(self):
        return bool(self.active and self.wave and
                    self.now - self.wave["t"] < self.wave.get("ping_slack", 0))

    @property
    def header(self):
        if self.wave is None:
            return ""
        place = self.lanes
        state = "预计" if (self.gathering or self.wave.get("estimate_only")
                         or self.wave.get("window")) else "已出"
        if self.following:
            more = ceil(self.following["t"] - self.now)
            return f"{place}{state if self.active else str(self.seconds) + '秒'} · {lane(self.following)}{more}秒"
        if self.active:
            if self.previous:
                older = "＋".join(dict.fromkeys(lane(e) for e in self.previous))
                if older != place:
                    earlier = "预计" if any(
                        e.get("estimate_only") or e.get("window")
                        or self.now - e["t"] < e.get("ping_slack", 0) for e in self.previous
                    ) else "已出"
                    return f"{older}{earlier} · {place}{state}"
            return ("预计 · " if state == "预计" else "本波 · ") + place
        return f"{self.seconds}秒 · {place}"


def select(events, now, lead, tracker, mapname):
    waves = [e for e in events if e.get("wave")]
    # 同秒的多路共用一次预告和一次出兵。前后均保留排在首位的原始事件。
    # 已清波仍是过去时刻的分界，不能删掉后让更早的一波重新成为本波。
    past = max(
        (e for e in waves if e["t"] <= now),
        key=lambda e: (e["t"], not tracker.is_closed(mapname, e)),
        default=None,
    )
    future = grouped(e for e in waves if e["t"] > now and not tracker.is_closed(mapname, e))
    upcoming = next(iter(future), None)
    soon = [e for e in future if e["t"] - now <= lead]
    fresh = bool(past and now - past["t"] < 4)
    # 新红点至少保留 4 秒。后续预警接管前，倒计时、战术和血盾始终属于同一波。
    # 校时可能把已清场的波次移回这 4 秒内，仍须尊重先前的收起记录。
    active = (fresh or not soon) and tracker.active(mapname, past, now, waves)
    wave = upcoming
    if active:
        wave = grouped(
            e for e in waves if e["t"] == past["t"] and not tracker.is_closed(mapname, e)
        )[0]
    following = next((e for e in soon if e["t"] != wave["t"]), None)
    together = wave.get("same_time", ()) if wave else ()
    previous = tuple(
        e for e in waves
        if fresh and active and now - 4 < e["t"] < wave["t"]
        and not tracker.is_closed(mapname, e)
    )
    left = ceil(max(0, wave["t"] - now)) if wave else None
    return View(wave, active, bool((fresh and active) or soon), left, following, now,
                together, previous, upcoming)
