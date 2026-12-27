"""盖瑞的独眼仪表，隐藏 P1 区域槽。灯位和鼠标热区共用同一套坐标。"""

from functools import lru_cache
from math import ceil
from PIL import Image, ImageDraw

import bridge
import dial
import swarm_panel
from engine import DATA
from swarm_panel import rect

LIME, CYAN, GOLD, ALERT, DIM = "#a2ff9d", "#8deeff", "#ffda7c", "#ff998a", "#8895b8"
TRACKS = ("melee_attack", "missile_attack", "ground_armor", "air_attack", "air_armor")


@lru_cache(maxsize=21)
def art(name):
    folder = "crew" if name.startswith("stetmann-") else "laboratory"
    with Image.open(DATA / folder / (name + ".png")) as image:
        return image.convert("RGBA")


def artwork(canvas, state, side):
    return bridge.fit_actor(canvas, art("stetmann-" + state), side, 1.03)


def _sockets(p, n):
    if not n:
        return ()
    left = 87 if p == 1 else 126
    width = min((194 - left) / n, 24)
    center = (left + 194) / 2
    return tuple((center + (i - (n - 1) / 2) * width, width) for i in range(n))


def hit(l, x, y, bars, panel):
    x, y = (x - l.gx) / l.g, (y - l.gy) / l.g
    if panel and panel.running and 86 <= y < 118:
        if panel.p != 1 and 2 <= x < 64:
            return -2, False
        if (2 if panel.p == 1 else 66) <= x < (85 if panel.p == 1 else 124):
            return -3, False
        for i, (center, w) in enumerate(_sockets(panel.p, len(panel.lamps))):
            if center - w / 2 <= x < center + w / 2:
                return -4 - i, False
    return swarm_panel.hit(x, y, len(bars), False, False)


def gauge(a, view, hidden):
    image = art("dial").copy()
    n = dial.steps(view.seconds, view.active)
    pen = ImageDraw.Draw(image)
    ink = "#ff726e" if view.urgent else GOLD if view.active else "#89eefd"
    dial.paint(image, rect(13, 9, 79, 75), n, ink, 16, unlit="#3f4673")
    # 眼睑随接敌收紧。上下留给倒计时和反隐，警报不靠颜色单独传达。
    if view.wave:
        inset = min(9, n * 0.29)
        for sign in (-1, 1):
            pen.line(
                rect(
                    46 + sign * 24, 31, 46 + sign * (24 - inset), 27, 46 + sign * 21, 23
                ),
                fill=ink,
                width=6,
            )
    if view.urgent:
        pen.rounded_rectangle(
            rect(19, 32, 73, 52), radius=25, fill="#7a223e", outline="#ffb89e", width=4
        )
    if hidden:
        pen.polygon(rect(36, 59, 46, 53, 56, 59, 46, 65), fill="#ffe589")
        pen.ellipse(rect(42, 55, 50, 63), fill="#5d183a")
        pen.ellipse(rect(45, 57, 47, 61), fill="#ffefd8")
    else:
        pen.polygon(rect(40, 56, 46, 60, 52, 56, 46, 64), fill=ink)
    for i, (tid, lv, cap, frac, late) in enumerate(a._bars):
        cy = 42 + (i - (len(a._bars) - 1) / 2) * 12.9
        if tid not in TRACKS:
            continue
        badge = art("upgrade-" + str(TRACKS.index(tid))).resize(
            (64, 64), Image.Resampling.LANCZOS
        )
        image.alpha_composite(badge, (round(92 * 5), round(cy * 5 - 32)))
        key = "Stetmann:" + tid
        fill, top = ("#42bc77", LIME) if tid.endswith("attack") else ("#465de2", CYAN)
        if late:
            fill, top = "#cc3834", ALERT
        for j in range(min(cap, 3)):
            x = 109 + 24 * j
            pen.rounded_rectangle(
                rect(x, cy - 3.9, x + 21, cy + 3.9),
                radius=8,
                fill="#263453",
                outline="#485783",
                width=3,
            )
            if (
                key in a._uncertain
                and a.cfg["auto_upgrades"]
                and a.track_levels.get(key, 0) <= j < lv
            ):
                pen.ellipse(rect(x + 8.4, cy - 2, x + 12.4, cy + 2), fill=GOLD)
                continue
            part = min(1, max(0, lv - 1 + frac - j))
            if part:
                end = x + 0.6 + 19.8 * part
                pen.rounded_rectangle(
                    rect(x + 0.6, cy - 3.3, end, cy + 3.3), radius=6, fill=fill
                )
                pen.rounded_rectangle(
                    rect(x + 0.6, cy - 3.3, end, cy - 0.3), radius=5, fill=top
                )
        if late:
            pen.polygon(rect(184, cy - 3, 187, cy + 2, 181, cy + 2), fill=GOLD)
    return image


def _rail(panel):
    rail = art("p1" if panel.p == 1 else "rail").copy()
    pen = ImageDraw.Draw(rail)
    if panel.p != 1:
        # 虚线条是能再开，实线条是正在覆盖；空档给橙叉。P1 连底座也没有。
        if panel.forecast == "gap":
            pen.line(rect(52, 25, 58, 30), fill=ALERT, width=7)
            pen.line(rect(58, 25, 52, 30), fill=ALERT, width=7)
        elif panel.forecast == "open":
            pen.line(rect(33, 28, 54, 28), fill=LIME, width=8)
            pen.line(rect(53, 27, 55, 29, 59, 25), fill=LIME, width=7)
        elif panel.forecast:
            for x in (34, 43, 52):
                pen.line(rect(x, 28, x + 5, 28), fill=CYAN, width=8)
    if panel.stock:
        start = 43 if panel.p == 1 else 94
        for i in range(panel.stock.cap):
            color = CYAN if i < panel.stock.amount else "#3b446e"
            x = start + 13 * i
            pen.line(rect(x, 27, x + 10, 27), fill=color, width=9)
    if not panel.lamps:
        # 没有相关兵种/未读到己方兵种。不把缺整张表画成「全部未研发」。
        x = 141 if panel.p == 1 else 160
        pen.line(rect(x - 6, 18, x + 6, 18), fill=DIM, width=7)
    for (center, width), (k, v) in zip(
        _sockets(panel.p, len(panel.lamps)), panel.lamps, strict=True
    ):
        size = round(min(width - 1, 19) * 5)
        im = art("tech-" + str(k)).resize((size, size), Image.Resampling.LANCZOS)
        if v is None:
            im.putalpha(im.getchannel("A").point(lambda a: a // 3))
        rail.alpha_composite(
            im, (round(center * 5 - size / 2), round(16 * 5 - size / 2))
        )
        if v == "done":
            pen.line(
                rect(center - 3, 28, center - 1, 30, center + 3, 26), width=7, fill=LIME
            )
        elif v == "missing":
            pen.ellipse(rect(center - 2.3, 25.7, center + 2.3, 30.3), fill=GOLD)
        elif v == "research":
            pen.line(rect(center - 3, 28, center + 3, 28), fill=CYAN, width=8)
    return rail


def interface(a, l, speech, eta, view, hidden, panel):
    picture, text = swarm_panel.draw(
        a,
        l,
        speech,
        eta,
        view.urgent,
        gauge(a, view, hidden),
        lambda theme: art("speech-" + theme),
    )
    if not panel.running:
        return
    x, y, s = l.gx, l.gy + round(84 * l.g), l.g
    picture(_rail(panel), x, y, s, "lab_rail")
    if panel.p != 1:
        z = panel.zone
        if z is None:
            value, col = "—", DIM
        elif z.active:
            value, col = "开" + str(ceil(z.active)), LIME
        elif z.wait:
            value, col = (
                str(ceil(z.wait)) + "s",
                GOLD if panel.forecast == "gap" else CYAN,
            )
        else:
            value, col = "就绪", LIME
        cn = bool(z and (z.active or not z.wait))
        text(
            x + (29 if cn else 44) * s,
            y + 16 * s,
            value,
            col,
            12 if cn else 13,
            36 if cn else 32,
            s,
            "lab_zone",
            cn,
        )
    stock = panel.stock
    value = f"{stock.amount}/{stock.cap}" if stock else "—"
    col = (CYAN if stock.amount else ALERT) if stock else DIM
    text(
        x + (53 if panel.p == 1 else 106) * s,
        y + 16 * s,
        value,
        col,
        14,
        32,
        s,
        "lab_recall",
    )
