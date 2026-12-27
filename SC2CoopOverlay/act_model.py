"""双人统计的统一口径。位置 0 永远是本人，数值为同一游戏秒的累计值。"""

from bisect import bisect_right
from dataclasses import dataclass
from statistics import median

NOTICE = "模拟计算，仅供参考，不代表完全真实的战场贡献"
LIVE = "局内快照"
REPLAY = "录像复核"
DEMO = "演示数据"


@dataclass(frozen=True, slots=True)
class Score:
    killed: int
    raw: int | None
    army: int | None
    money: int
    gas: int
    rate: int
    gas_rate: int
    supply: float
    producing: int = 0
    gas_producing: int = 0
    free: int = 0
    uncertain: bool = False
    stops: int | None = None
    buildings: int | None = 0
    replacement: int | None = None
    burst: int | None = None  # 从 killed 派生，不写回历史库

    @property
    def units(self):
        if self.replacement is not None:
            return self.replacement
        return self.raw - self.free if self.raw is not None and self.raw >= self.free else None

    @property
    def loss(self):
        if self.units is not None and self.buildings is not None:
            return self.units + self.buildings

    @property
    def ratio(self):
        return self.killed / self.loss if self.loss else None

    @property
    def signature(self):
        return self.rate, self.gas_rate, self.producing, self.gas_producing


@dataclass(frozen=True, slots=True)
class Point:
    t: float
    pair: tuple[Score, Score]


@dataclass(frozen=True, slots=True)
class Match:
    title: str
    players: tuple[tuple[str, int | None], tuple[str, int | None]]
    points: tuple[Point, ...]
    source: str = LIVE
    key: str = ""
    when: int = 0
    owner: str = ""
    partner: str = ""
    awards: tuple = ()

    @property
    def end(self):
        return self.points[-1].t

    def at(self, sec):
        return at(self.points, sec)


def at(points, sec):
    """不将未来的数据回填给更早的时间，也不把已经结束的短局算进中位。"""
    if not points or sec > points[-1].t + 0.001:
        return None
    idx = bisect_right(points, sec + 0.001, key=lambda point: point.t) - 1
    if idx < 0 or sec - points[idx].t > 45:
        return None
    return points[idx]


def title_of(title):
    return {"往日神庙-A": "往日神庙", "往日神庙-B": "往日神庙",
            "虚空撕裂-左": "虚空撕裂", "虚空撕裂-右": "虚空撕裂",
            "升格之恋": "升格之链"}.get(title, title)


def fmt_time(t):
    m, s = divmod(max(0, int(t)), 60)
    return f"{m:02d}:{s:02d}"


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    hint: str
    rank: bool = False

    def get(self, score):
        return getattr(score, self.key) if score is not None else None

    def lead(self, scores):
        # 皇冠只比较同口径、有意义的非平局数据。存款高不等于打得好。
        if not self.rank or not all(scores):
            return None
        if self.key == "ratio" and any(s.uncertain for s in scores):
            return None
        a, b = map(self.get, scores)
        if a is None or b is None or self.show(a) == self.show(b):
            return None
        return int(b > a)

    def show(self, value):
        if value is None:
            return "—"
        if self.key == "ratio":
            return f"{value:.2f}×"
        if self.key == "supply" and value != int(value):
            return f"{value:.1f}"
        return f"{value:,.0f}"


RATIO = Metric("ratio", "战损交换比", "歼敌价值 ÷ 折算战损。零战损不计算倍数，来源待核时不排高低。", True)
KILLS = Metric("killed", "累计歼敌价值", "全图累计击杀的敌军部队价值，清营和护卫也算。按计分矿物和瓦斯相加，不含建筑和工人。", True)
STOPS = Metric("stops", "主力拦截", "按波内歼敌价值判定主力。只计归属明确的红点，无法拆分的交叠波次留空。", True)
BURST = Metric("burst", "单分钟爆发", "截至回看时刻，连续 60 游戏秒内的最高歼敌价值。每 30 秒更新，缺帧跳过。", True)
LIVE_ROWS = (RATIO, KILLS, BURST)
OVERVIEW = (
    KILLS, RATIO, BURST,
    Metric("loss", "折算战损", "核算后的部队战损与建筑损失相加。泰凯斯按阵亡时个人装备，斯托科夫只算常驻作战单位。"),
    Metric("units", "其中部队损失", "按计分核实召唤、免费兵和回收。泰凯斯按阵亡时个人装备，斯托科夫只计常驻作战单位。"),
    Metric("buildings", "其中建筑损失", "只计可核实、已建成且被敌方摧毁的付费建筑。主动回收、取消、投影和临时召唤不计。"),
    Metric("army", "在场军力", "当前作战单位的游戏计分价值，可能包含限时单位。"),
    STOPS,
)
SNAPSHOT_ROWS = tuple(row for row in OVERVIEW if row != STOPS)
ECONOMY = (
    Metric("rate", "采矿速率", "该时刻的矿物采集速率，单位为矿物 / 游戏分钟。", True),
    Metric("gas_rate", "采气速率", "该时刻的瓦斯采集速率，单位为瓦斯 / 游戏分钟。", True),
    Metric("money", "矿物结余", "该时刻尚未使用的矿物，数值高低不直接反映运营水平。"),
    Metric("gas", "瓦斯结余", "该时刻尚未使用的瓦斯。"),
    Metric("supply", "已用人口", "包含工人和部队。不同指挥官的人口规则有差异。"),
    Metric("producing", "在产部队用矿", "当前正在训练的部队占用的矿物，不是累计支出。"),
)
HISTORY = SNAPSHOT_ROWS + ECONOMY


def medians(matches, sec, index, rows=HISTORY):
    """一局一份样本。无损、未采到或未打到所选时间的对局不填零。"""
    samples = [p.pair[index] for match in matches if (p := match.at(sec))]
    result = {}
    for row in rows:
        valid = [v for score in samples if (v := row.get(score)) is not None
                 and not (row.key in ("ratio", "loss", "units") and score.uncertain)]
        result[row.key] = (median(valid) if valid else None, len(valid))
    return result


def counted(minerals, gas):
    """个别召唤、回收事件会让计分分项为负。未知时不叠加成正值，也不填零。"""
    if min(minerals, gas) >= 0:
        return minerals + gas
