"""帝国广播。只负责挂件的时钟、播报和悬停解释，不接触录像或窗口。"""

from dataclasses import dataclass
from math import ceil, isfinite

import mengsk as m

INTRO = ("cyan", "帝国的公民们，", "我有几句话要讲。")
ALLY = {
    "Raynor": ("cyan", "雷诺，你来得正好。", "镜头别对着他。"),
    "Kerrigan": ("cyan", "莎拉……", "把这段从记录里删掉。"),
}
NOTE = {
    "projected": ("征后够", "征召后预计仍能攒满"),
    "hold": ("留25", "先留 25 点给核弹"),
    "short": ("未满", "不征召也难攒满"),
    "cooldown": ("冷却", "冷却预计赶不上"),
    "marginal": ("临界", "算上回能误差不稳"),
    "": ("—", "还缺冷却或充能读数"),
}
TECH = {
    "unknown": "待同步",
    "done": "已完成",
    "missing": "未研发",
    "research": "研发中",
}


@dataclass(frozen=True)
class Panel:
    running: bool
    reading: m.Reading
    board: str = ""

    def hover(self, i):
        if not self.running or i > -2:
            return
        r = self.reading
        if i <= -10 and r.p == 3 and i >= -19:
            k = -10 - i
            n = r.counts[k]
            text = (
                "等待本人记录"
                if n is None
                else f"已建成 {n} 门"
                if k == 3
                else f"当前 {n} 名"
                if k < 3
                else f"当前 {n} 个"
            )
            return "cyan", m.NAMES[k], text
        s = r.sample
        if i == -2:
            if not s or not r.points:
                return "cyan", "天命皇权", "等待本人能量同步"
            if s.meter.energy is None:
                return (
                    "cyan",
                    "仅核实上次档位",
                    "当时 " + r.energy.removeprefix("采") + " 点",
                )
            if not s.meter.period:
                return "cyan", f"上次采样 {s.meter.energy} 点", "回复速度未核实"
            title = f"上次 {s.meter.energy} · +{60 / s.meter.period:.1f}/分"
            return "cyan", title, "按上次增益估算"
        if i == -3 and r.p in (0, 2):
            return (
                "cyan",
                "强制征召 · 25 点",
                (
                    "充能待同步"
                    if not r.draft
                    else "充能已满"
                    if r.draft.next_in is None
                    else f"约 {ceil(r.draft.next_in)} 秒补一层"
                ),
            )
        if i == -4 and r.p in (0, 2):
            if s and s.level and s.level < 10:
                note = "指挥官 10 级解锁"
            elif r.nuke is None:
                note = "等待冷却同步"
            elif r.nuke:
                note = f"冷却约 {r.nuke} 秒"
            elif (
                not r.points
                or not s
                or s.meter.energy is None
                or (r.age and not s.meter.period)
            ):
                note = "冷却已好 · 核对皇权"
            elif r.points[0] >= 100:
                note = "同步时已就绪" if not r.age else "预计就绪 · 确认皇权"
            elif r.points[1] < 100:
                note = "冷却已好 · 等皇权"
            else:
                note = "冷却已好 · 皇权临界"
            return "cyan", "核弹天劫 · 100 点", note
        if i == -5 and r.p in (0, 2):
            note = NOTE[r.reserve][1]
            if not r.reserve:
                if s and s.level and s.level < 10:
                    note = "核弹天劫尚未解锁"
                elif r.draft and not r.draft.amount:
                    note = "征召没有充能"
                elif not s or not s.meter.period or s.meter.energy is None:
                    note = "缺本人皇权或增益"
                elif r.points and r.points[0] < 25:
                    note = "先确认够征召 25 点"
                elif r.draft and r.nuke is not None:
                    note = "等待下波确定时间"
            return (
                "gold" if r.reserve == "hold" else "cyan",
                "下波核弹 · 现征一次",
                note,
            )
        if i == -6 and r.p == 2 and s and s.tech:
            return "gold" if s.tech == "missing" else "cyan", "火炮稳定器", TECH[s.tech]
        if i == -7 and r.p == 1:
            detail = "等待本人炮数"
            if s and s.counts[3] is not None:
                detail = f"已成 {s.counts[3]} · 在建 {s.building}"
            return "cyan", "大地碎裂炮", detail
        if i == -8 and r.p == 1:
            if r.strike_state == "stale":
                if s.meter.strike:
                    note = f"上次冷却 {ceil(s.meter.strike)} 秒"
                elif s.counts[3] and (s.meter.energy or 0) >= 20:
                    note = "上次就绪 · 请复核"
                else:
                    note = "上次冷却已好"
                return "cyan", "辐射打击 · 待同步", note
            return (
                "cyan",
                "辐射打击 · 20 点",
                {
                    "projected": "预计就绪 · 看瞄准点",
                    "locked": "指挥官 4 级解锁",
                    "empty": "需要建成的炮",
                    "cooldown": f"冷却约 {r.strike} 秒",
                    "short": "预计皇权不足",
                    "": "等待本人同步",
                }[r.strike_state],
            )


class Tracker:
    def __init__(self):
        self.at = -1
        self.slot = None
        self.p = self.sample = self.opening = None
        self.ally = ""

    def observe(self, f):
        if (
            not isinstance(f.t, (int, float))
            or not isfinite(f.t)
            or f.t < 0
            or f.t <= self.at
        ):
            return
        if f.slot in (0, 1) and self.slot is not None and f.slot != self.slot:
            return
        self.at = f.t
        self.sample = self.p = None
        if not (
            f.cid == "Mengsk"
            and f.slot in (0, 1)
            and f.lines is not None
            and f.prestige in (0, 1, 2, 3)
        ):
            return
        self.slot, self.p, self.ally = f.slot, f.prestige, f.ally
        # 当前样本是该时刻已经结算的值。绝不按技能冷却、丢枪或历史净差再次扣款。
        if f.empire and f.empire.p == self.p:
            self.sample = f.empire

    def _data(self, a):
        p = a._current_prestige_index()
        if a.demo:
            return m.demo(p), max(0, a.game_time - a.DEMO_START)
        return self.sample, a.game_time - self.at

    def board(self, a):
        start = a.DEMO_START + 7.2 if a.demo else a._loss.until - 12
        t = a.game_time
        if start <= t < start + 4 and (a.demo or a._loss.until > 0):
            return "大获全胜" if t < start + 1.4 else "计划之中"
        return ""

    def clock_key(self, a):
        if not a.in_game or a._current_commander()["id"] != "Mengsk":
            return ()
        s, age = self._data(a)
        intro = a.DEMO_START if a.demo else self.opening
        key = (self.board(a), intro is not None and a.game_time >= intro + 3.5)
        if s and 0 <= age <= m.STALE:
            r = m.read(s, s.p, age, None)
            return key + (
                r.points,
                bool(age),
                r.strike,
                r.nuke,
                r.draft and r.draft.amount,
                r.draft and ceil(r.draft.next_in or 0),
            )
        return key

    def present(self, a, view, speech, quiet, idx):
        p = a._current_prestige_index()
        if not a.in_game:
            return Panel(False, m.Reading(p)), speech
        sample, age = self._data(a)
        t = a.game_time
        wave = view.upcoming if view.active else view.wave
        eta = wave["t"] - t if wave and not wave.get("window") else None
        r = m.read(sample, p, age, eta)
        board = self.board(a) if a._face == "regroup" else ""
        panel = Panel(True, r, board)
        if (
            quiet
            and idx == -1
            and not a._hover
            and not a._reading
            and a._face == "normal"
        ):
            if a.demo and age < 3.5:
                speech = INTRO
            elif not a.demo and self.p == p and 0 <= age <= m.STALE:
                if self.opening is None and 0 <= t <= 60:
                    self.opening = t
                if self.opening is not None and self.opening <= t < self.opening + 3.5:
                    speech = ALLY.get(self.ally, INTRO)
        return panel, speech
