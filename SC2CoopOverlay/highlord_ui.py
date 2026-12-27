"""塔达林挂件。上半保留星灵通用升级和红点时钟，下栏只根据威望换读数。"""


def present(app, view, speech, alerts, coach, idx):
    wave = view.wave
    window = wave and wave.get("window")
    now = app.game_time
    eta = wave["t"] - now if wave and not view.active and not window else None
    lord = alarak.visible(app, app._current_prestige_index(), eta)
    if view.urgent:
        return lord, speech
    if alerts:
        if coach and alerts[0] == coach and lord.missing:
            speech = dialogue.alert("Alarak", "short", missing=lord.missing)
        return lord, speech
    if idx in (-2, -3, -4):
        return lord, lord.hover(idx)
    if view.active or app._hover or app._idle or window or "Alarak" in app._coach_off:
        return lord, speech
    # 墨镜与字幕只用头像和下栏，保留红点来源和出兵时间。
    if app.demo:
        show = 1381 <= now < 1385
    else:
        data = app._highlord
        if not (
            data
            and data.p == lord.p
            and data.ally == "Artanis"
            and 0 <= now - app._live_time <= alarak.STALE
        ):
            return lord, speech
        if app._shades_start < 0:
            app._shades_start = now
        show = 0 <= now - app._shades_start < 4
    if show:
        app._face = "shades"
    return lord, speech


from functools import lru_cache

from PIL import Image, ImageDraw

import alarak
import bridge
import dialogue
import hierarch
from dial import paint, steps
from engine import DATA
from swarm_panel import draw, rect

ROSE = "#ff8299"
GOLD = "#ffdf98"
ICE = "#8ef1e0"
TEXT = "#fff0f2"


def artwork(canvas, pose, side):
    return bridge.reaction(canvas, "Alarak", pose, side)


@lru_cache(maxsize=6)
def art(key):
    with Image.open(DATA / "highlord" / (key + ".png")) as im:
        return im.convert("RGBA")


def hit(l, x, y, n):
    if l.rows:
        left, top = hierarch.rail_origin(l)
        dx, dy = (x - left) / l.g, (y - top) / l.g
        if 0 <= dx < 306 and 0 <= dy < 25:
            return -2 - int(dx // 102), True
    return bridge.hit((x - l.gx) / l.g, (y - l.gy) / l.g, n, False, False)


def dial(a, view, hidden):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    if view.urgent:
        pen.ellipse(rect(20, 16, 72, 68), fill="#681322")
    tint = "#ff514b" if view.urgent else GOLD if view.active else "#ff7397"
    paint(
        base,
        rect(15, 11, 77, 73),
        steps(view.seconds, view.active),
        tint,
        14,
        unlit="#4b2d42",
    )
    if hidden:
        pen.polygon(rect(36, 56, 46, 51, 56, 56, 46, 61), fill=GOLD)
        pen.ellipse(rect(42, 52, 50, 60), fill="#250e1e")
        pen.ellipse(rect(44, 54, 48, 58), fill=ICE)
    hierarch.tracks(a, base, pen, rect, "Alarak", ("#493648", "#b72752", "#ff92a5"))
    return base


def cells(state):
    n = alarak.num
    first = ("死徒", n(state.s), ROSE if state.missing else TEXT)
    second = ("晋升者", n(state.a), TEXT)
    if state.p == 1:
        third = ("满级机械", n(state.maxed), GOLD)
    elif state.p == 2:
        second = ("禁飞", "", ROSE)
        third = (
            "供奉我",
            ("约" if state.manual else "") + alarak.clock(state.wait),
            GOLD,
        )
    elif state.p == 3:
        second = ("毁灭者", n(state.ships), TEXT)
        third = ("召回", state.recall, ICE)
    else:
        third = ("净余", n(state.margin), ROSE if state.missing else ICE)
    return first, second, third


def interface(a, l, speech, eta, view, hidden, state):
    image, text = draw(a, l, speech, eta, view.urgent, dial(a, view, hidden), art)
    if state is None or not l.rows:
        return
    x, y = hierarch.rail_origin(l)
    s = l.g
    image(art("rail"), x, y, s, "highlord")
    if a._face == "shades":
        text(
            x + 43 * s, y + 12 * s, dialogue.SUNGLASSES, GOLD, 13, 243, s, "cameo", True
        )
        return
    for i, (label, value, ink) in enumerate(cells(state)):
        left = x + 102 * i * s
        if i:
            a.pet.create_polygon(
                left - 2 * s,
                y + 12 * s,
                left,
                y + 5 * s,
                left + 2 * s,
                y + 12 * s,
                left,
                y + 19 * s,
                fill="#b35b74",
            )
        if i == 1 and state.p == 2:
            image(art("ban"), left + 23 * s, y + s, s, "ban")
            text(left + 51 * s, y + 12 * s, label, ink, 13, 42, s, "lord", True)
        elif i == 2 and state.p == 2:
            # 两列分别是可用时间与对下一波的判断。独立于主体红点报时。
            text(left + 3 * s, y + 12 * s, label, TEXT, 11, 35, s, "lord", True)
            text(left + 40 * s, y + 12 * s, value, GOLD, 11, 36, s, "lord", True)
            color = GOLD if state.ready is None else ICE if state.ready else ROSE
            verdict = "?" if state.ready is None else "✓" if state.ready else "×"
            text(left + 78 * s, y + 11 * s, verdict, color, 15, 16, s, "verdict", True)
        else:
            text(
                left + (15 if i == 0 else 10) * s,
                y + 12 * s,
                label,
                "#efc6d4",
                12,
                52,
                s,
                "lord",
                True,
            )
            text(
                left + (70 if i == 0 else 63 if i == 2 and state.p == 3 else 71) * s,
                y + 12 * s,
                value,
                ink,
                13,
                46 if i == 2 and state.p == 3 else 36,
                s,
                "count",
                False,
            )
