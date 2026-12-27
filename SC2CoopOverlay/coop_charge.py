"""与技能身份核对分开。只解释定点充能、欠层和下一层的游戏计时。"""

from dataclasses import dataclass
from math import isfinite
from struct import unpack_from


@dataclass(frozen=True)
class Stock:
    amount: int
    cap: int
    next_in: float | None
    period: float


def decode(blob, i, cap, period):
    if (
        i < 0
        or i + 37 > len(blob)
        or blob[i + 8 : i + 17] != bytes(9)
        or blob[i + 25 : i + 37] != bytes(12)
    ):
        return
    left, debt = unpack_from("<II", blob, i)
    cycle, missing = unpack_from("<II", blob, i + 17)
    # 未施放的充能初始值也成对存在，不可把 1/16 秒读成一次传送。
    if (
        missing > cap
        or debt != missing * 4096
        or not 0 < left <= cycle
        or (cycle != period and not (cycle == 4096 and not missing))
        or (not missing and left != cycle)
    ):
        return
    return Stock(cap - missing, cap, left / 65536 if missing else None, period / 65536)


def project(stock, age):
    if not isfinite(age) or age<0:
        return
    if not stock or stock.next_in is None:
        return stock
    n = stock.amount
    remaining = stock.next_in - age
    for _ in range(stock.cap - stock.amount):
        if remaining > 0:
            break
        n += 1
        remaining += stock.period
    return Stock(n, stock.cap, remaining if n < stock.cap else None, stock.period)
