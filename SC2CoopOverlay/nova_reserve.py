"""狮鹫号波前预算。余额每帧重置，只从同一人的连续关键帧学习开销。"""

from collections import deque
from dataclasses import dataclass
from math import floor, ceil
from statistics import median


@dataclass(frozen=True)
class Advice:
    spending: int | None = None
    reserve: int | None = None
    first: int | None = None
    ceiling: int | None = None
    second: int | None = None
    check: float | None = None
    bubble: tuple | None = None


def checkpoint(stamp, event, lead=15):
    """最后一个早于常规预警的同步点。按游戏秒计算，遇到整点留出一帧。"""
    step = 30
    if stamp is None or event <= stamp:
        return None
    count = ceil((event - max(15, lead) - stamp) / step) - 1
    return stamp + count * step if count >= 0 else None


class Reserve:
    def __init__(self):
        self.previous = None
        self.recent = deque(maxlen=3)
        self.shown = set()
        self.notice = None

    def observe(self, sample):
        old = self.previous
        if not sample or sample.slot not in (0, 1) or sample.at is None or (
            sample.flow is None or sample.minerals is None or sample.rate is None
        ):
            self.previous = self.notice = None
            self.recent.clear()
            return
        if old and (old.p, old.slot) == (sample.p, sample.slot) and old.at == sample.at:
            return
        self.previous = sample
        self.notice = None
        elapsed = sample.at - old.at if old else 0
        if not old or (old.p, old.slot) != (sample.p, sample.slot) or not 20 <= elapsed <= 40:
            self.recent.clear()
            return
        collected, spent = (a - b for a, b in zip(sample.flow, old.flow))
        # 追回的费用、额外奖励都已反映在实有余额中。只用净支出估计日常开销。
        if min(spent, collected) < 0 or collected > 6000 * elapsed / 60 + 1000:
            self.recent.clear()
            return
        net = max(0, min(spent, old.minerals + collected - sample.minerals))
        # 跨帧能证实的狮鹫号开销是计划中的大项，不当作持续花费再次外推。
        from nova import periods, SHARED
        strike, lift = periods(sample.p)
        for field, period, fee in (("strike", strike, 1000 - 10 * (sample.discount or 0)),
                                   ("lift", lift, 200)):
            remaining = getattr(sample, field)
            before = getattr(old, field)
            if field == "strike" and sample.discount is None:
                continue
            if (remaining is not None and remaining > SHARED and before is not None
                    and 0 <= period - remaining <= elapsed
                    and remaining > max(0, before - elapsed) + 1/16 and net >= fee):
                net -= fee
        self.recent.append(net * 60 / elapsed)

    def spending(self, sample):
        if sample is not self.previous or not self.recent:
            return None
        return round(median(self.recent))

    def forecast(self, sample, now, stamp, due, cost, manual_spent, strike, lead=15):
        check = checkpoint(stamp, now + due[0], lead) if due else None
        spending = self.spending(sample)
        if (not due or stamp is None or sample is None or sample.minerals is None or sample.rate is None or cost is None
                or not 0 <= now - stamp <= 45 or self.previous is not sample):
            return Advice(check=check)
        eta = due[0]
        age = now - stamp
        actual = sample.minerals - manual_spent

        def projected(wait, net):
            return max(0, floor(actual + (age + wait) * net / 60 + 1e-8))

        # 长期外推很容易失真。远波只标明下次核对时间，不承诺届时可用。
        if age + eta > 90:
            return Advice(spending, check=check)
        best = projected(eta, sample.rate)
        reserve = max(0, ceil(cost - sample.rate * eta / 60 - 1e-8))
        first = second = None
        if spending is not None:
            first = projected(eta, sample.rate - spending)
            if len(due) > 1 and due[1] + age <= 90:
                second = max(0, projected(due[1], sample.rate - spending) - cost)
        message = None
        if check == stamp and age < 8 and eta > max(15, lead):
            header = f"空袭核对 · 还有{ceil(eta)}秒"
            if strike is not None and strike > eta:
                line = f"冷却晚{ceil(strike - eta)}秒 · 留兵"
            elif now + eta < 120:
                line = "首发未好 · 留兵"
            elif best < cost:
                line = f"停花仍差{cost - best}矿"
            elif strike is None:
                line = "冷却待核 · 看狮鹫号"
            elif first is not None and first < cost:
                line = f"照常花差{cost - first}矿"
            else:
                line = f"先留{reserve}矿" if reserve else f"空袭需{cost}矿"
            message = "gold", header, line
        return Advice(spending, reserve, first, best, second, check, message)

    def prompt(self, key, now, advice):
        if not advice or not advice.bubble:
            # 过期或换波后不继续占用气泡。
            self.notice = None
            return
        if key not in self.shown:
            self.shown.add(key)
            self.notice = key, now
        if self.notice and self.notice[0] == key and 0 <= now - self.notice[1] < 5:
            return advice.bubble


def adjust(result, action, plan, due, cost, period, strike):
    """从上限判断改为收支情景，不能覆盖冷却冲突或矿量未知。"""
    if not due or not cost or (strike is not None and strike > due[0]):
        return result, action
    if plan.ceiling is None:
        if result not in {"待定时", "待精通", "待矿量", "待校时"}:
            return "待复核", "波前再核对余额"
        return result, action
    if plan.ceiling < cost:
        return f"差{cost - plan.ceiling}矿", "即使停花也不够"
    if strike is None:
        return result, action
    if plan.first is None:
        return "看余额", f"现需留{plan.reserve}矿 · 待采样"
    if plan.first < cost:
        return f"约差{cost - plan.first}", f"按近期支出 · 先留{plan.reserve}矿"
    if len(due) > 1:
        if due[1] - due[0] < period:
            if action == "可空运转场" and (plan.second is None or plan.second < 200):
                return "可炸一波", "空运余款待核对"
            return result, action
        if plan.second is None:
            return "预计可炸", "第二波需再核对"
        if plan.second < cost:
            return "可炸一波", f"第二波约差{cost - plan.second}矿"
        return "预计可炸", "按近期支出可接两波"
    return "预计可炸", "已估算近期支出"
