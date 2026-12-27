"""扎加拉虫巢。绘制层只读当前帧，技能校时走战术页的同一入口。"""

from functools import lru_cache
from math import cos, sin, tau

from PIL import Image, ImageDraw

from bridge import reaction
from engine import DATA
from swarm_panel import draw, hit, rect, tracks
from zagara import ACTIONS, FIRST_DROP, HATCH, PERIOD, SLOTS

GREEN = "#ccff6c"
GOLD = "#ffca6c"


def artwork(canvas, state, side):
    return reaction(canvas, "Zagara", state, side)


@lru_cache(maxsize=14)
def art(name):
    with Image.open(DATA / "brood" / (name + ".png")) as im:
        return im.convert("RGBA")


def click(app, event):
    if (
        not app.in_game
        or not app.collapsed
        or app.locked
        or app._current_commander()["id"] != "Zagara"
    ):
        return False
    l = app.pet_layout()
    row, _ = hit((event.x - l.gx) / l.g, (event.y - l.gy) / l.g, 0, True, True)
    if row not in (-3, -4):
        return False
    p = app._current_prestige_index()
    key = SLOTS[p][-row - 3]
    if key not in ACTIONS[p]:
        return False
    app.cast(key)
    return True


def present(state, view, speech, alerts, idx):
    if not state or view.urgent:
        return speech
    if not alerts and idx in (-3, -4):
        m = state.meters[-idx - 3]
        return ("cyan", *m.hover(m.key in ACTIONS[state.p]))
    if alerts and state.p == 3 and alerts[0] == state.alarm():
        return "gold", alerts[0], f"预计还要 {state.meters[1].wait} 秒"
    return speech


def dial(app, view, hidden):
    plate = art("nest").copy()
    pen = ImageDraw.Draw(plate)
    seconds = view.seconds
    portion = (
        1 if view.active else 0 if seconds is None else max(0, min(1, 1 - seconds / 60))
    )
    glow = "#ff5547" if view.urgent else GOLD if view.active else GREEN
    # 蛋囊依次充满。中心的眼睛只用于反隐预警。
    if view.urgent:
        pen.ellipse(rect(19, 15, 73, 69), fill="#541429")
    for i in range(24):
        a = tau * i / 24
        x, y = 46 + 31 * sin(a), 42 - 31 * cos(a)
        size = 1.55 + 1.3 * min(1, max(0, 24 * portion - i))
        color = glow if i < portion * 24 else "#8d566b"
        pen.ellipse(rect(x - size, y - size, x + size, y + size), fill=color)
        if i < portion * 24:
            pen.ellipse(rect(x - 1.45, y - 1.6, x + 0.15, y - 0.15), fill="#fffadc")
    tracks(app, pen, hidden, "Zagara", "#5a9b27", "#d4ff77", glow)
    return plate


def rail(state, sec):
    plate = art("rail").copy()
    pen = ImageDraw.Draw(plate)
    for i, m in enumerate(state.meters):
        x = 22 + i * 98
        color = GREEN if i == 0 else GOLD
        if m.wait is not None:
            span = FIRST_DROP if m.source == "首轮" else PERIOD.get(m.key, HATCH)
            part = max(0, 1 - m.wait / span)
            # 只和明确的出兵时刻比较，不用运输机触发窗口做保证。
            if m.key == "drop" and state.before_wave(sec):
                pen.ellipse(
                    rect(x - 13, 2, x + 13, 28),
                    fill="#924324",
                    outline="#ffeb84",
                    width=8,
                )
            if part:
                pen.arc(
                    rect(x - 13, 2, x + 13, 28),
                    -90,
                    -90 + 360 * part,
                    fill=color,
                    width=9,
                )
        plate.alpha_composite(art(m.key), rect(x - 12, 3))
        if m.tech:
            for j, done in enumerate(m.tech):
                q = x + 42 + (j - (len(m.tech) - 1) / 2) * 10
                pen.ellipse(
                    rect(q - 2, 20, q + 2, 24),
                    outline="#eed599",
                    fill=GREEN if done else "#3b1840",
                    width=3,
                )
        if m.wait == 0:
            pen.line(
                rect(x + 32, 15, x + 38, 21, x + 51, 9),
                fill=GREEN,
                width=13,
                joint="curve",
            )
    return plate


def interface(app, l, speech, eta, view, hidden, state):
    picture, text = draw(
        app,
        l,
        speech,
        eta,
        view.urgent,
        dial(app, view, hidden),
        lambda k: art("speech-" + k),
    )
    if not state:
        return
    sec = (
        view.wave["t"] - view.now
        if not view.active and view.wave and not view.wave.get("window")
        else None
    )
    s = l.g
    picture(rail(state, sec), l.gx, l.gy + round(85 * s), s, "bay")
    for i, m in enumerate(state.meters):
        x = l.gx + (64 + 98 * i) * s
        y = l.gy + 100 * s
        if m.key in PERIOD:
            if m.wait != 0:
                text(
                    x,
                    y,
                    m.clock,
                    GOLD if m.wait is not None and m.wait <= 5 else "#fffaf3",
                    15,
                    52,
                    s,
                    "brood_time",
                )
        else:
            if m.wait is not None:
                text(
                    x - 14 * s,
                    y,
                    m.desc if m.value is not None else "—",
                    "#fff1e2",
                    12,
                    30,
                    s,
                    "brood_count",
                )
                text(x + 14 * s, y, f"{m.wait}s", GREEN, 12, 24, s, "hatch_time")
            else:
                quantity = m.desc if m.value is not None else "—"
                text(
                    x,
                    y - (3 * s if m.tech else 0),
                    quantity,
                    "#fff6db",
                    14,
                    50,
                    s,
                    "brood_count",
                )
