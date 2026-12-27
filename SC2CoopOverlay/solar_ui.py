"""凯拉克斯挂件。坐标和透明图来自同一份设计，数据与计时在 karax.py。"""

from functools import lru_cache

from PIL import Image, ImageDraw

import bridge
import hierarch
import karax
from dial import paint, steps
from engine import DATA
from swarm_panel import draw, rect

AQUA = "#87fff4"
GOLD = "#ffdb89"


def artwork(canvas, pose, side):
    return bridge.reaction(canvas, "Karax", pose, side)


@lru_cache(maxsize=6)
def art(key):
    with Image.open(DATA / "forge" / (key + ".png")) as im:
        return im.convert("RGBA")


def origin(l):
    x, _ = hierarch.rail_origin(l)
    s = l.g * 306 / 314
    return x, l.h - 82 * s, s


def slots(p):
    ids = karax.defense(p)
    for j, i in enumerate(ids):
        yield i, 61.5 + 25 * (j - (len(ids) - 1) / 2)
    for i in range(4, 8):
        yield i, 215 + 25 * (i - 4)


def hit(l, x, y, n, p):
    if l.rows:
        left, top, scale = origin(l)
        dx, dy = (x - left) / scale, (y - top) / scale
        if (dx - 157) ** 2 + (dy - 41) ** 2 <= 37**2:
            return -2, True
        if abs(dy - 41.6) < 13:
            for i, cx in slots(p):
                if abs(cx - dx) < 12.5:
                    return -3 - i, True
    return bridge.hit((x - l.gx) / l.g, (y - l.gy) / l.g, n, False, False)


def present(state, view, speech, alerts, idx):
    if state and not view.urgent and not alerts and idx <= -2:
        return state.hover(idx) or speech
    return speech


def dial(a, view, hidden):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    if view.urgent:
        pen.ellipse(rect(20, 16, 72, 68), fill="#621d26")
    tint = "#ff6862" if view.urgent else GOLD if view.active else AQUA
    paint(
        base,
        rect(15, 11, 77, 73),
        steps(view.seconds, view.active),
        tint,
        14,
        unlit="#30556b",
    )
    if hidden:
        pen.polygon(rect(36, 56, 46, 51, 56, 56, 46, 61), fill=GOLD)
        pen.ellipse(rect(42, 52, 50, 60), fill="#182744")
        pen.ellipse(rect(44, 54, 48, 58), fill=AQUA)
    hierarch.tracks(a, base, pen, rect, "Karax", ("#364d67", "#13b3ce", AQUA))
    return base


@lru_cache(maxsize=4)
def tech_plate(p, states, level, focus):
    base = art("plate").copy()
    pen = ImageDraw.Draw(base)
    for i, x in slots(p):
        row = (level or 0) if i == karax.SOLAR else max(0, states[i])
        icon = art("icons").crop(rect(i * 24, row * 26, i * 24 + 24, row * 26 + 26))
        base.alpha_composite(icon, rect(x - 12, 29.6))
        if states[i] == karax.UNKNOWN:
            pen.rounded_rectangle(
                rect(x - 9, 32.6, x + 9, 50.6), radius=18, fill="#102133"
            )
            pen.arc(
                rect(x - 3.5, 35.5, x + 3.5, 42.5), 175, 440, fill="#b9d4e0", width=8
            )
            pen.line(rect(x, 42, x, 44), fill="#b9d4e0", width=8)
            pen.ellipse(rect(x - 1, 46, x + 1, 48), fill="#b9d4e0")
        elif i == karax.SOLAR and states[i] == karax.PENDING:
            pen.line(
                rect(
                    x - 10,
                    42,
                    x - 10,
                    36,
                    x - 6,
                    31.6,
                    x + 6,
                    31.6,
                    x + 10,
                    36,
                    x + 10,
                    42,
                ),
                fill=GOLD,
                width=10,
            )
        if i in focus:
            pen.polygon(rect(x - 4, 26, x + 4, 26, x, 30), fill=GOLD)
    return base


def interface(a, l, speech, eta, view, hidden, state):
    picture, text = draw(
        a,
        l,
        speech,
        eta,
        view.urgent,
        dial(a, view, hidden),
        lambda k: art("speech-" + k),
    )
    if not state:
        return
    x, y, s = origin(l)
    sample = state.sample
    plate = tech_plate(sample.p, sample.states, sample.level, sample.focus)
    if state.energy:
        plate = plate.copy()
        paint(
            plate,
            rect(123.5, 7.5, 190.5, 74.5),
            round(30 * state.energy / sample.power.maximum),
            GOLD if state.hot else AQUA,
            14,
            unlit="#30556b",
        )
    picture(plate, round(x), round(y), s, "forge")
    cx = x + 157 * s
    # 整体和仪表分别缩到 50% 时，表芯宽仅 14 像素。保留读数和时间，省去单位和标题。
    if s < 0.5:
        short = state.rate.removeprefix("+").removesuffix("/s")
        text(cx, y + 27 * s, short, AQUA, 15, 56, s, "rate")
        wait = state.eta.removesuffix("s").removeprefix("≈")
        if "–" in wait:
            wait = wait.split("–")[-1]
        text(cx, y + 53 * s, wait, GOLD, 15, 56, s, "full")
        return
    text(cx, y + 28 * s, state.rate, AQUA, 11, 50, s, "rate")

    def centered(cy, value, color, size, tag):
        a.pet.create_text(
            round(cx),
            round(y + cy * s),
            text=value,
            fill=color,
            font=("Microsoft YaHei UI", -max(5, round(size * s)), "bold"),
            tags=tag,
        )

    if "满" in state.eta:
        centered(48, state.eta, GOLD, 11, "full")
    else:
        text(cx, y + 48 * s, state.eta, GOLD, 11.5, 51, s, "full")
    note = (
        "待同步"
        if state.energy is None
        else "锻炉受损"
        if sample.damaged
        else "常规估算"
        if sample.power.uncertain
        else "预计满能"
    )
    centered(59, note, "#c5dfe9", 8, "cap_note")
