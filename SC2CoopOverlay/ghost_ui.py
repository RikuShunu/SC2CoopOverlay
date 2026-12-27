"""诺娃量谱。两排等宽按钮，所有读数与战术页共用同一份空袭计划。"""

from functools import lru_cache

from PIL import Image, ImageDraw

import bridge
import dialogue
import griffin
import hierarch
import nova
from dial import paint, steps
from engine import DATA
from swarm_panel import draw, rect

CYAN = "#77f3ff"
WHITE = "#ebf5ff"
GOLD = "#ffca73"
DIM = "#99b4cb"
RED = "#ff8788"


def artwork(canvas, pose, side):
    return bridge.reaction(canvas, "Nova", pose, side)


@lru_cache(maxsize=28)
def art(key):
    with Image.open(DATA / "ghost" / (key + ".png")) as im:
        return im.convert("RGBA")


def hit(l, x, y, n):
    if l.rows:
        left, top = hierarch.rail_origin(l)
        dx, dy = (x - left) / l.g, (y - top) / l.g
        if 0 <= dx < 306 and 0 <= dy < 50:
            return -2 - int(dx // 102) - 3 * int(dy // 25), True
    return bridge.hit((x - l.gx) / l.g, (y - l.gy) / l.g, n, False, False)


def present(app, view, speech, alerts, idx, *, compact=False):
    state = griffin.visible(app, app._current_prestige_index())
    if state.p == 3 and app._face == "idle":
        app._face = "aim"
        if speech and speech[2] == dialogue.LINES["Nova"].idle:
            speech = (*speech[:2], "目标静止，已满一分钟。")
    if not alerts and not view.urgent and -7 <= idx <= -2:
        speech = state.hover(idx, compact=compact)
    return state, speech


def dial(a, view, hidden):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    if view.urgent:
        pen.ellipse(rect(20, 16, 72, 68), fill="#5d1724")
    paint(
        base,
        rect(14, 10, 78, 74),
        steps(view.seconds, view.active),
        "#ff6250" if view.urgent else GOLD if view.active else CYAN,
        15,
        unlit="#253f5d",
    )
    if hidden:
        pen.polygon(rect(36, 56, 46, 51, 56, 56, 46, 61), fill=GOLD)
        pen.ellipse(rect(42, 52, 50, 60), fill="#041c3a")
        pen.ellipse(rect(44, 54, 48, 58), fill=CYAN)
    hierarch.tracks(a, base, pen, rect, "Nova", ("#2c4662", "#188bd6", CYAN), icons=art)
    return base


def _tile(image, icon, x, y):
    image.alpha_composite(art(icon), rect(x, y))


def _bar(pen, x, y, width, ratio, col):
    pen.rectangle(rect(x, y, x + width, y + 2.4), fill="#2d4964")
    if ratio is not None and ratio > 0:
        pen.rectangle(rect(x, y, x + width * min(1, ratio), y + 2.4), fill=col)


def rail(state):
    face = art("rail").copy()
    pen = ImageDraw.Draw(face)
    for x in (102, 204):
        pen.line(rect(x, 5, x, 20), fill="#42678a", width=4)
    _tile(face, "mineral", 6, 2)
    _tile(face, "strike", 107, 2)
    fraction = (
        None
        if state.minerals is None or not state.cost
        else state.minerals / state.cost
    )
    _bar(
        pen,
        134,
        18,
        61,
        fraction,
        CYAN if fraction is not None and fraction >= 1 else GOLD,
    )
    if state.strike is not None:
        span = max(nova.periods(state.p)[0], state.strike)
        pen.arc(
            rect(106, 1, 129, 24),
            -90,
            270 - 360 * state.strike / span,
            fill=GOLD if state.strike else CYAN,
            width=6,
        )
    return face


def unit_strip(state):
    face = art("rail").copy()
    pen = ImageDraw.Draw(face)
    for i, (unit, stock) in enumerate(state.units):
        x = i * 102 + 6
        _tile(face, unit.icon, x, 2)
        color = GOLD if stock.manual else "#80ffc5" if stock.count == 5 else CYAN
        if stock.count is not None:
            for j in range(5):
                left = x + 24 + j * 8
                pen.polygon(
                    rect(left + 1, 6, left + 7, 6, left + 6, 14, left, 14),
                    fill=color if j < stock.count else "#36526d",
                )
        f = 1 - stock.remaining / stock.period if stock.remaining else None
        _bar(pen, x + 24, 17, 39, f, GOLD)
        for k, v in enumerate(stock.tech):
            mid = x + 72 + k * 12
            coords = rect(mid - 4, 8, mid + 4, 16)
            if v != "?":
                pen.ellipse(
                    coords,
                    fill="#72ffc7" if v == "完成" else "#0c1632",
                    outline=WHITE if v == "完成" else DIM,
                    width=5,
                )
            if v == "在研":
                pen.pieslice(coords, 90, 270, fill=GOLD)
    return face


def interface(a, l, speech, eta, view, hidden, state):
    image, text = draw(a, l, speech, eta, view.urgent, dial(a, view, hidden), art)
    if state is None or not l.rows:
        return
    x, y = hierarch.rail_origin(l)
    s = l.g

    def label(dx, dy, value, col=WHITE, size=12, width=85, cn=True):
        text(x + dx * s, y + dy * s, value, col, size, width, s, "nova", cn)

    image(rail(state), x, y, s, "funds")
    label(29, 12, griffin.num(state.rate) + "/分", CYAN, 13, 70)
    label(
        164,
        10,
        griffin.num(state.minerals) + "/" + griffin.num(state.cost),
        WHITE,
        12,
        68,
        False,
    )
    color = (
        CYAN
        if state.result == "预计可炸"
        else RED
        if state.result.startswith(("差", "约差"))
        else GOLD
    )
    label(215, 12, state.result, color, 13, 85)
    if state.p == 1:
        image(unit_strip(state), x, y + 25 * s, s, "stock")
        if not state.first:
            label(34, 37, "等待首建标记 · 兵营 / 重工厂 / 星港", DIM, 12, 255)
        for i, (_, stock) in enumerate(state.units):
            if stock.count is None:
                label(49 + i * 102, 36, "?", DIM, 13, 28, False)
            for j, v in enumerate(stock.tech):
                if v == "?":
                    label(78 + i * 102 + j * 12, 37, "?", DIM, 12, 13, False)
        return
    second = art("rail").copy()
    lift = state.p == 2
    _tile(second, "lift" if lift else "nuke", 7, 2)
    image(second, x, y + 25 * s, s, "aux")
    if not lift and state.nuke is None:
        label(33, 37, "待到场" if state.hero is False else "待标记", DIM, 12, 60)
    else:
        label(
            61,
            37,
            griffin.clock(state.lift)
            if lift
            else ("" if state.nuke_synced else "~") + griffin.clock(state.nuke),
            WHITE,
            13,
            66,
            False,
        )
    label(109, 37, "空袭 " + griffin.clock(state.strike), CYAN, 12, 91)
    label(205, 37, state.next_action, GOLD, 11, 95)
