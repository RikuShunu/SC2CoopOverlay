"""地图中心对齐的独立雷达。静态航标、短时倒计时和扫线分层缓存。"""
from functools import lru_cache
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from wave_radar import HEADINGS, landmarks

ICE = "#73fff2"
EMBER = "#ff5158"
GOLD = "#ffc85c"
PAPER = "#f5fdff"
NIGHT = "#061726"
# 点位保持在原来的方位，不用内移距离冒充追踪到单位。
BASE = 200
PHASES = 40


@lru_cache(maxsize=12)
def font(n, digit=False):
    path = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
    for family in (("arialbd.ttf", "segoeuib.ttf") if digit else ()) + (
        "msyhbd.ttc", "msyh.ttc", "simhei.ttf", "simsun.ttc", "arialuni.ttf", "arialbd.ttf"
    ):
        try:
            return ImageFont.truetype(str(path / family), n, layout_engine=ImageFont.Layout.BASIC)
        except OSError:
            continue
    return ImageFont.load_default(size=n)


class Ink:
    def __init__(self, side):
        self.side = side
        size = max(400, side * 2)
        self.k = size / BASE
        self.image = Image.new("RGBA", (size, size))
        self.d = ImageDraw.Draw(self.image)

    def p(self, v):
        return round(v * self.k)

    def coords(self, values):
        return tuple(map(self.p, values))

    def circle(self, x, y, r, fill=None, outline=None, width=1):
        self.d.ellipse(self.coords((x-r, y-r, x+r, y+r)), fill, outline,
                       max(1, self.p(width)))

    def path(self, values, color, width=1):
        self.d.line(self.coords(values), color, max(1, self.p(width)), joint="curve")

    def poly(self, values, color):
        self.d.polygon(self.coords(values), color)

    def label(self, x, y, word, size, color, digit=False):
        f = font(self.p(size), digit)
        l, u, r, b = self.d.textbbox((0, 0), word, font=f)
        self.d.text((self.p(x)-(l+r)//2, self.p(y)-(u+b)//2), word, color, font=f)

    def output(self):
        return self.image.resize((self.side, self.side), Image.Resampling.LANCZOS)


def _symbol(a, kind, x, y):
    if kind == "rail":
        # 三个车头的发车点，短横线只示意轨道朝向。
        a.path((x, y-1.8, x+23, y-1.8), "#5999ae", 1.3)
        a.path((x, y+1.8, x+23, y+1.8), "#5999ae", 1.3)
        for i in range(4):
            u = x+2+6*i
            a.path((u, y-3.6, u, y+3.6), "#86cadb", 1.3)
    elif kind == "temple":
        for i in range(4):
            sn, cs = math.sin(i*math.pi/2), math.cos(i*math.pi/2)
            a.poly((x+cs*15, y+sn*15, x+cs*5-sn*3, y+sn*5+cs*3, x+cs*2, y+sn*2,
                    x+cs*5+sn*3, y+sn*5-cs*3), ICE)
        a.circle(x, y, 2, PAPER)
        a.label(x, y+24, "神庙", 12.5, "#c6eeee")
    elif kind in ("lock", "shard"):
        w = 6 if kind == "lock" else 4
        h = 7 if kind == "lock" else 8
        if kind == "lock":
            a.circle(x, y, 9, "#051d31", "#479aa9", 1.2)
        a.poly((x, y-h, x+w, y, x, y+h, x-w, y), ICE)
        a.poly((x, y-h+2, x+w-2, y, x, y+h-2), "#14859b")
        a.circle(x,y,1.6,PAPER)
    elif kind == "dock":
        a.circle(x, y, 3.7, "#062232", "#73ddd8", 1.35)
    elif kind == "gate":
        a.circle(x, y, 7.7, NIGHT, "#53c0cc", 1.3)
        a.circle(x, y, 4.6, NIGHT, ICE, 1.7)
    else:
        a.poly((x-6, y, x-3, y-5, x+3, y-5, x+6, y, x+3, y+5, x-3, y+5), "#91eeeb")
        a.circle(x, y, 3, "#194458")


@lru_cache(maxsize=4)
def _dial(side, mapname):
    a = Ink(side)
    a.circle(100, 100, 90, "#03111ff0", "#071521", 2)
    a.circle(100, 100, 86, "#0a2235ec", "#3c9bb8", 1.5)
    for i in range(-4, 5):
        j = i * 18
        h = math.sqrt(82*82-j*j)
        col = "#24516a" if not i else "#14354b"
        a.path((100+j, 100-h, 100+j, 100+h), col, .75)
        a.path((100-h, 100+j, 100+h, 100+j), col, .75)
    for r in (28, 56, 83):
        a.circle(100, 100, r, None, "#2b6179" if r < 83 else "#53c3d2", .9)
    for i in range(72):
        theta = i*math.tau / 72
        x, y = math.cos(theta), math.sin(theta)
        start, end = (80, 92) if not i%18 else (85, 90) if not i%6 else (86, 88)
        a.path((100+x*start, 100+y*start, 100+x*end, 100+y*end),
               ICE if not i%18 else "#559daf", 1.7 if not i%6 else 1)
    a.poly((95, 5, 105, 5, 100, 12), ICE)
    a.circle(100, 100, 2.2, "#95eaee")
    for kind, x, y in landmarks(mapname):
        _symbol(a, kind, 100+x*79, 100+y*79)
    return a.output()


def _label_for(a, mark, fill, mapname):
    sx, sy = HEADINGS[mark.bearing]
    x = 100 + sx * (60 if sy else 71)
    y = 100 + sy * (76 if sx else 83)
    if not sy:
        y = (44 if mapname == "湮灭快车" else 68) if sx else 133
    elif not sx:
        # 北、南向不把字压在圆点上。横排的东西路标签仍在下一行。
        x, y = 138, 100 + sy * 80
    words = ("空投" if mark.drop else "") + mark.bearing
    if mark.candidate:
        words += "?"
    seconds = str(mark.seconds)
    long = len(words) > 3
    size = 12 if long else 14.5
    w = max(49, 15+size*len(words)+len(seconds)*10)
    x = min(max(x, 2+w/2), BASE-2-w/2)
    left = x-w/2
    back = "#3e1b2a" if fill == EMBER else "#382719"
    a.d.rounded_rectangle(a.coords((left-1, y-13.5, x+w/2+1, y+13.5)),
                          a.p(8), "#031322")
    a.d.rounded_rectangle(a.coords((left, y-12, x+w/2, y+12)), a.p(7), back,
                          fill, max(1, a.p(1.4)))
    a.label(left+5+len(words)*size/2, y-.5, words, size, PAPER)
    a.label(x+w/2-5-len(seconds)*5, y-.5, seconds, 18, GOLD if fill==GOLD else "#ffaeae", True)


@lru_cache(maxsize=3)
def _markers(side, marks, mapname):
    a = Ink(side)
    for mark in marks:
        color = GOLD if mark.candidate or mark.seconds != marks[0].seconds else EMBER
        x, y = HEADINGS[mark.bearing]
        magnitude = math.hypot(x, y) or 1
        dx, dy = x / magnitude, y / magnitude
        px, py = 100 + 71*dx, 100 + 71*dy
        if not mark.candidate and (x or y):
            for t in (35, 46, 57):
                u, v = 100+dx*t, 100+dy*t
                if any(math.hypot(u-100-79*x0, v-100-79*y0) < 14
                       for _, x0, y0 in landmarks(mapname)):
                    continue
                a.path((u+3*dy+4*dx, v-3*dx+4*dy, u, v,
                        u-3*dy+4*dx, v+3*dx+4*dy), color, 1.9)
        a.circle(px, py, 10.8, NIGHT, color, 1.25)
        a.circle(px, py, 7, NIGHT if mark.candidate else color, color, 1.7)
        if mark.candidate:
            a.label(px, py, "?", 11, GOLD, True)
        else:
            a.circle(px, py, 2.8, PAPER)
    for mark in marks:
        _label_for(a, mark, GOLD if mark.candidate or mark.seconds != marks[0].seconds else EMBER, mapname)
    return a.output()


def render(side, mapname, marks, phase):
    """仅在预警窗口内合成。底图和文字按内容复用，扫线在目标尺寸上单独画。"""
    face = _dial(side, mapname)
    sweep = Image.new("RGBA", face.size)
    draw = ImageDraw.Draw(sweep)
    mid, r = side / 2, side * .406
    theta = (phase % PHASES) * math.tau / PHASES
    bounds = (mid-r, mid-r, mid+r, mid+r)
    for i in range(14):
        end = math.degrees(theta) - 3*i
        draw.pieslice(bounds, end-3.3, end+.1, (55, 253, 226, 56-i*4))
    draw.line((mid, mid, mid+math.cos(theta)*r, mid+math.sin(theta)*r), "#79fff8aa",
              max(1, round(side/180)))
    pulse = (phase % 10) / 10
    for mark in marks:
        if mark.candidate:
            continue
        x, y = HEADINGS[mark.bearing]
        k = .355 * side / (math.hypot(x, y) or 1)
        px, py = mid+x*k, mid+y*k
        a = (.052+(.039*pulse))*side
        col = (255, 95, 107) if mark.seconds == marks[0].seconds else (255, 212, 92)
        draw.ellipse((px-a,py-a,px+a,py+a), outline=col+(round(228*(1-pulse)),),
                     width=max(1, round(side/110)))
    return Image.alpha_composite(Image.alpha_composite(face, sweep), _markers(side, tuple(marks), mapname))
