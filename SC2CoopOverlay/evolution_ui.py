"""阿巴瑟的剧毒巢穴表盘和六颗球。位置按红、蓝各三格固定，避免死亡后换位。"""

from functools import lru_cache

from PIL import Image, ImageDraw

import bridge
from dial import paint, steps
from engine import DATA
from swarm_panel import draw, rect, tracks


def artwork(canvas, state, side):
    return bridge.reaction(canvas, "Abathur", state, side)


@lru_cache(maxsize=9)
def art(name):
    with Image.open(DATA / "evolution" / (name + ".png")) as im:
        return im.convert("RGBA")


def present(roster, view, speech, alerts, idx):
    if roster and not view.urgent and not alerts and idx in (-3, -4):
        return roster.hover(idx)
    return speech


def dial(app, view, hidden):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    tint = "#ff5c53" if view.urgent else "#ffdb87" if view.active else "#cffb61"
    if view.urgent:
        pen.ellipse(rect(20, 16, 72, 68), fill="#611b31")
        # 沿额眼两侧的甲壳保留轮廓，避免把竖瞳下半截也染红。
        bounds = rect(23, 15, 69, 30)
        crest = art("dial").crop(bounds)
        mask = Image.new("L", crest.size, 0)
        ImageDraw.Draw(mask).polygon(rect(0, 0, 46, 0, 32, 6, 23, 14, 14, 6), fill=255)
        base.paste(crest, bounds, mask)
    paint(
        base,
        rect(14, 10, 78, 74),
        steps(view.seconds, view.active),
        tint,
        17,
        unlit="#573657",
    )
    tracks(app, pen, hidden, "Abathur", "#729527", "#dcff76", tint)
    return base


@lru_cache(maxsize=8)
def rack(ground, air):
    # 只缓存亮灭组合。数量、语言、Tk 对象和游戏时间均不进缓存。
    plate = art("rack").copy()
    pen = ImageDraw.Draw(plate)
    for j, (key, count) in enumerate((("ground", ground), ("air", air))):
        for i in range(3):
            x = 18 + 30 * i + 100 * j
            lit = count is not None and i < count
            plate.alpha_composite(art(key + str(int(lit))), rect(x - 14, 2))
            if count is None and i == 1:
                # 未确认与确认为零分开，只有中间球带问号。
                pen.ellipse(rect(x - 9, 7, x + 9, 25), fill="#221a30")
                pen.arc(rect(x - 4, 9, x + 4, 17), 183, 439, fill="#f6e9cd", width=9)
                pen.line(rect(x, 17, x, 19), fill="#f6e9cd", width=9)
                pen.ellipse(rect(x - 1, 20, x + 1, 22), fill="#f6e9cd")
    return plate


def interface(a, l, speech, eta, view, hidden, roster):
    picture, _ = draw(
        a,
        l,
        speech,
        eta,
        view.urgent,
        dial(a, view, hidden),
        lambda k: art("speech-" + k),
    )
    if roster:
        picture(rack(*roster.lamps), l.gx, l.gy + round(84 * l.g), l.g, "evolutions")
