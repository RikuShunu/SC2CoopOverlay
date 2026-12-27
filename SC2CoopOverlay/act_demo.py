"""纯合成的 ACT 预览，不解析录像、不写个人历史。"""

from math import sin
from act_burst import series
from act_model import DEMO, Match, Point, Score
from act_store import Review


def sample():
    def game(seed, ids):
        def row(t, side):
            i = seed + side*2
            w = max(0, int((t-90) / 30))
            money = int(50 + min(t, 250)*1.6 + 150*sin(t/39 + i) if t > 120 else 50+t/2)
            loss = (w//4)*(125 + 10*i) + (w//5)*80
            return Score(
                int(w * (780+i*17) + min(700, w*80)*sin(w*30/73 + 3*side + seed)),
                loss, min(9200, int(max(0, t-60)*(6+i/4))), money, int(money*0.46),
                int(min(t*4.8, 1260 + i*8) + min(t/3, 95)*sin(t/50+i)),
                int(min(t*1.6, 490+i*3)), min(200, int(12+t/7.6)),
                100*(int(t/20+i) % 5), 50*(int(t/20+i) % 3), free=(w//5)*80,
                stops=(int(t/380) if side else int(t/270)) if t>=270 else None,
                buildings=(w//(14+side*6))*(150+side*100))
        points = (Point(t, (row(t, 0), row(t, 1))) for t in range(0, 1441, 10))
        return Match("湮灭快车", ids, tuple(series(points)), DEMO, partner=f"demo{seed:02d}")
    ids = (("Mengsk", 1), ("Horner", 2))
    return Review(game(0, ids), tuple(game(n, ids) for n in range(1, 5)),
                  tuple(game(n, ids[::-1]) for n in range(2, 9)))
