"""局内专属战损估计。不把净减员当成阵亡，不用计分里的临时兵替代实际作战单位。"""

from dataclasses import dataclass, replace
from act_outlaws import DISCOUNT, GEAR, ITEMS, LONE, PERK, Outlaws
import act_stukov

_GUN = "ZeratulPhotonCannon"
_EVIDENCE = {
    "Zeratul": (_GUN,),
    "Stukov": tuple(n for group in act_stukov.FORMS for n in group),
    "Tychus": tuple(GEAR) + ("TychusOdin",),
}
_GEAR_FLAGS = (DISCOUNT, LONE, PERK, *ITEMS)


@dataclass(frozen=True, slots=True)
class Details:
    losses: tuple
    buildings: tuple
    counts: dict
    flags: frozenset


def sample(w, cid, slot, data):
    if cid not in _EVIDENCE or not data:
        return None
    units, tech = data["unit"], data["entry"]
    bodies = {key: units[key][slot][0] for key in _EVIDENCE[cid] if key in units}
    flags = frozenset(key for key in _GEAR_FLAGS if key in tech and tech[key][slot][0] == 1
                      ) if cid == "Tychus" else frozenset()
    return Details((w[58], w[63]), (w[60], w[65]), bodies, flags)


def _drops(before, now, forms):
    # 缺行可能只是采样异常。不能把缺行和全部阵亡等同。
    if not any(k in before for k in forms) or any(k not in now for k in forms if k in before):
        return 0
    return max(0, sum(before.get(k, 0) - now.get(k, 0) for k in forms))


def _gear(person, flags, p):
    ledger = Outlaws(p)
    for key in _GEAR_FLAGS:
        if key in flags:
            ledger.upgrade(key, 1)
    ledger.death(person)
    return None if ledger.uncertain else ledger.total


class Estimate:
    def __init__(self):
        self.old = None
        self.stamp = None
        self.units = self.cannons = 0
        self.uncertain = False

    def update(self, player, score, details, sec):
        cid, p = player
        if cid not in _EVIDENCE:
            return score
        old, stamp = self.old, self.stamp
        self.old, self.stamp = details, sec
        if details is None:
            return replace(score, raw=None, uncertain=True) if cid != "Zeratul" else replace(
                score, buildings=None, uncertain=True)
        consecutive = old is not None and 0 < sec-stamp <= 40
        if cid == "Zeratul":
            # 投影在不同版本的技术计分不同。只在实体数也减少时接受炮台部分。
            if consecutive:
                died = _drops(old.counts, details.counts, (_GUN,))
                recorded = details.buildings[0] - old.buildings[0]
                self.cannons += 300 * min(died, max(0, recorded)//300)
            pending = (score.buildings != self.cannons)
            return replace(score, buildings=self.cannons, uncertain=score.uncertain or pending)
        if consecutive:
            m, g = (new - previous for new, previous in zip(details.losses, old.losses))
            if cid == "Stukov":
                self._stukov(p, m, g, old.counts, details.counts)
            else:
                self._tychus(p, m, g, old, details)
        elif score.raw:
            self.uncertain = True
        # 没有单位事件的局内结果只有下界，尤其可能漏掉同帧补兵、阵亡后复活。
        if score.raw is None or (score.raw and self.units == 0):
            self.uncertain = True
        return replace(score, replacement=self.units, uncertain=bool(
            self.uncertain or score.uncertain or self.units or score.buildings))

    def _stukov(self, p, m, g, before, now):
        # 感染步兵与弹药均无气耗。没有同时发生的常驻兵减员证据就不补填。
        if not g or p is None:
            return
        lost = sum(_drops(before, now, group)*act_stukov.value(group[0], p)
                   for group in act_stukov.FORMS)
        if 0 < lost <= m+g:
            self.units += lost
        else:
            self.uncertain = True

    def _tychus(self, p, m, g, before, now):
        # 不凭费用猜英雄。主角与奥丁切换时缺席不足以证明死亡。
        fallen = [k for k in GEAR if before.counts.get(k) == 1 and now.counts.get(k) == 0]
        if len(fallen) != 1 or p is None:
            if fallen or m or g:
                self.uncertain = True
            return
        name = fallen[0]
        if name == "TychusCoop" or (m,g) not in ((500,100), (1000,200), (1500,300)):
            self.uncertain = True
            return
        # 只用两帧间没有改变的个人装备，避免把死后补买的科技算进去。
        a, b = _gear(name, before.flags, p), _gear(name, now.flags, p)
        if a is not None and a == b:
            self.units += a
        else:
            self.uncertain = True
