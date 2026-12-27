"""与雷达共用只读分层窗口。内容不变时不绘制，不抢焦点、不拦截点击。"""

from functools import lru_cache
import time
from PIL import Image, ImageDraw
from engine import DEFAULTS
from radar_face import font
from radar_window import Satellite, bounds_for
from act_model import LIVE_ROWS, fmt_time

SELF, ALLY, GOLD = "#ff9776", "#58e4ef", "#ffd473"
W, H = 256, 102


def placement(rect, bounds, width, height, gap=5):
    x, y, w, h = rect
    left, top, right, bottom = bounds
    clamp_x = max(left, min(x + w - width, right - width))
    clamp_y = max(top, min(y, bottom - height))
    for a, b in ((clamp_x, y+h+gap), (clamp_x, y-gap-height),
                 (x+w+gap, clamp_y), (x-gap-width, clamp_y)):
        if left <= a and a+width <= right and top <= b and b+height <= bottom:
            return a, b


def crown(x, y, s):
    return [a for i,j in ((-7,-4),(-3,-1),(0,-6),(3,-1),(7,-4),(5,3),(-5,3))
            for a in (x+i*s, y+j*s)]


@lru_cache(maxsize=4)
def render(width, point, stale=False, demo=False, background=DEFAULTS["act_background"]):
    k = 3
    h = round(width*H/W)
    im = Image.new("RGBA", (k*W, k*H))
    d = ImageDraw.Draw(im)
    # 只改变底板的 alpha。即使底板全透，描边和排名图标也要能在雪地上看清。
    alpha = round(255 * min(100, max(0, background)) / 100)
    if alpha:
        d.rounded_rectangle((1,1,W*k-2,H*k-2), 7*k, fill=(6,15,27,alpha),
                            outline=(81,113,137,alpha), width=k)
        d.rounded_rectangle((5*k,24*k,251*k,47*k), 4*k, fill=(25,46,65,alpha))
    ink = "#030913"
    def text(x, y, s, colour, size=12, digit=False, limit=None):
        pixels = size*k
        face = font(pixels,digit)
        if limit:
            while pixels > 8*k:
                left, _, right, _ = face.getbbox(s,anchor="mm",stroke_width=k)
                if max(-left, right) <= limit*k/2:
                    break
                pixels -= 1
                face = font(pixels,digit)
        d.text((x*k,y*k), s, font=face, anchor="mm", fill=colour,
               stroke_width=k, stroke_fill=ink)
    text(44, 13, "本人", SELF, 11)
    text(212, 13, "队友", ALLY, 11)
    title = "演示" if demo else "模拟"
    title += (" · " + fmt_time(point.t)) if point and not stale else " · 待同步"
    text(128, 13, title, GOLD if stale else "#dae9f7", 11)
    pair = point.pair if point and not stale else (None,None)
    for j, row in enumerate(LIVE_ROWS):
        y = 36 + j*24
        leader = row.lead(pair)
        name = row.label
        if j == 0 and any(s and s.uncertain for s in pair):
            name = ("交换比·待核" if any(s and s.replacement is not None for s in pair)
                    else "原始交换比·待核")
        text(128, y, name, "#e4edf5", 11 if len(name) >= 6 else 12, limit=68)
        for i, score in enumerate(pair):
            value = row.show(row.get(score))
            if j == 0 and score:
                if score.loss == 0:
                    value = "无损" if score.killed and not score.uncertain else "—"
                elif score.uncertain and score.ratio is not None:
                    value = "~" + value
            # 长倍数先借用两边的空白，再按实际字体收窄，皇冠和数字互不遮挡。
            wide = len(value) > 7
            x, a = (40,86) if wide and i == leader else (43,82)
            if i:
                x, a = W-x, W-a
            limit = (72 if i == leader else 78) if wide else None
            text(x, y, value, ALLY if i else SELF, 11 if wide else 13, value != "无损", limit)
            if i == leader:
                d.polygon(crown(a*k, y*k, k*1.10), fill=ink)
                d.line((k*(a-5), k*(y+4),k*(a+5),k*(y+4)), fill=ink,width=k*3)
                d.polygon(crown(a*k, y*k, k*.87), fill=GOLD)
                d.line((k*(a-4), k*(y+4),k*(a+4),k*(y+4)), fill=GOLD,width=k)
    return im.resize((width,h), Image.Resampling.LANCZOS)


class Strip(Satellite):
    delay = 0

    def update(self, app, point):
        if (self.failed or not app.cfg.get("act_live") or not app.in_game or app._closing
                or (not app.demo and app.api_status != "已连接")):
            self.hide()
            return
        now = time.monotonic()
        if now < self.delay and self.last:
            return
        self.delay = now + 0.18
        try:
            area = bounds_for(app.root)
            if not area:
                self.hide()
                return
            owner, rect, bounds = area
            zoom = min(1.45, max(.88, app.cfg.get("pet_zoom", 100)/100)) if app.collapsed else 1
            width = round(W*app.scale*zoom)
            height = round(H*width/W)
            spot = placement(rect, bounds, width, height, app.px(4))
            if not spot:
                self.hide()
                return
            stale = bool(point and not app.demo and not 0 <= app.game_time - point.t <= 45)
            background = app.cfg.get("act_background", DEFAULTS["act_background"])
            key = owner, spot, width, point, stale, app.demo, app.cfg["alpha"], background
            if self.last != key:
                pic = render(width, point, stale, app.demo, background)
                self.show(owner, *spot, pic, app.cfg["alpha"], key)
        except Exception:
            self.failed = True
            self.close()
            app.logger.exception("局内统计面板不可用")
