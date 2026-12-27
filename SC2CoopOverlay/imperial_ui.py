"""蒙斯克广播台。图标、文字和热区复用同一份坐标，主灯仅指预计能量。"""

from functools import lru_cache
from math import cos, radians, sin

from PIL import Image, ImageDraw

import bridge
import dial
import imperial
import swarm_panel
from engine import DATA
from petview import SIZES, Layout, percent
from swarm_panel import rect

GOLD = "#ffdc93"
WARM = "#ffefcd"
CYAN = "#8deaff"
RED = "#ff887a"
GREEN = "#93f7aa"
DIM = "#a598ab"
DECK = {
    0: ((60, -3), (69, -4), (67, -5)),
    1: ((112, -7), (84, -8)),
    2: ((53, -3), (56, -4), (56, -5), (31, -6)),
}
ENERGY = -2
FIRST_SLOT = -10


@lru_cache(maxsize=36)
def art(key):
    where = "crew" if key.startswith("mengsk-") else "imperial"
    with Image.open(DATA / where / (key + ".png")) as src:
        return src.convert("RGBA")


def artwork(canvas, state, side):
    if state in ("cover", "arms"):
        return bridge.fit_actor(
            canvas, art("mengsk-" + state), max(12, round(side * 0.35)), 1.05
        )
    return bridge.fit_actor(canvas, art("mengsk-" + state), side, 1.02)


def layout(cfg, dpi, sw, sh, running, p):
    if p != 3 or not running:
        return swarm_panel.layout(
            cfg, dpi, sw, sh, running, actor_width=162, actor_height=168, rail_height=34
        )
    z, a, g, b = [percent(cfg.get(k, 100)) / 100 for k in SIZES]
    width = 162 * a + 196 * max(g, b)
    narrow = width < 316 * g
    bottom = 86 if narrow else 58
    deck = 52 * b + 84 * g
    face = max(168 * a, deck)
    height = face + bottom * g + 4
    scale = min(z * dpi, (sw - 4) / (width + 4), (sh - 40) / height)

    def v(n):
        return round(n * scale)

    base = (face - deck) / 2
    return Layout(
        v(width + 4),
        v(height),
        v(162 * a),
        v(81 * a),
        v(face / 2),
        v(162 * a + (196 * max(g, b) - 196 * g) / 2),
        v(base + 52 * b),
        g * scale,
        v(162 * a + (196 * max(g, b) - 196 * b) / 2),
        v(base),
        b * scale,
        rows=2 if narrow else 1,
    )


def rack(l):
    w, h = (196, 86) if l.rows == 2 else (314, 58)
    return w, round((l.w - w * l.g) / 2), round(l.h - (h + 2) * l.g)


def slots(w):
    # 上 4 格和下 6 格按固定顺序，不因没有该兵种而换位。
    for i in range(4):
        yield i, i * w / 4, 0, w / 4
    n = 3 if w == 196 else 6
    for i in range(6):
        yield i + 4, (i % n) * w / n, 28 + 28 * (i // n), w / n


def cells(panel):
    p = panel.reading.p
    if p == 2 and not (panel.reading.sample and panel.reading.sample.tech):
        p = 0
    return p, DECK[p]


def hit(l, x, y, bars, panel):
    xx, yy = (x - l.gx) / l.g, (y - l.gy) / l.g
    if panel and panel.running:
        if 89 <= xx < 188 and 48 <= yy < 75:
            return ENERGY, False
        if panel.reading.p == 3:
            w, x0, y0 = rack(l)
            u, v = (x - x0) / l.g, (y - y0) / l.g
            for i, left, top, width in slots(w):
                if left <= u < left + width and top <= v < top + 27.5:
                    return FIRST_SLOT - i, False
        elif 85 <= yy < 118:
            left = 0
            for width, k in cells(panel)[1]:
                if left <= xx < left + width:
                    return k, False
                left += width
    if 90 <= xx < 189 and 12 <= yy < 44:
        i = int((yy - 12) // 16)
        if 0 <= i < len(bars):
            return i, True
    return -1, 0 <= xx <= 193 and 0 < yy < 84


def paste(base, name, x, y, size, dim=False):
    n = round(size * 5)
    icon = art(name).resize((n, n), Image.Resampling.LANCZOS)
    if dim:
        icon.putalpha(icon.getchannel("A").point(lambda a: round(a * 0.35)))
    base.alpha_composite(icon, (round((x - size / 2) * 5), round((y - size / 2) * 5)))


def gauge(a, panel, view, hidden):
    image = art("dial").copy()
    pen = ImageDraw.Draw(image)
    ink = RED if view.urgent else GOLD if view.active else CYAN
    count = dial.steps(view.seconds, view.active)
    dial.paint(image, rect(12, 8, 80, 76), count, ink, 12, unlit="#664835")
    if view.wave:
        phi = radians(-61 + 122 * count / 30)
        pen.line(
            rect(46, 32, 46 + 17 * sin(phi), 35 - 17 * cos(phi)),
            fill="#941c20",
            width=9,
        )
        pen.ellipse(rect(43.5, 28.5, 48.5, 33.5), fill="#48212c", outline=GOLD, width=4)
    if view.urgent:
        pen.rounded_rectangle(rect(19.4, 32.4, 72.6, 51.6), radius=14, fill="#701a2d")
    if hidden:
        pen.polygon(rect(36, 59, 46, 52, 56, 59, 46, 66), fill="#fff0a7")
        pen.ellipse(rect(42, 55, 50, 63), fill="#692441")
        pen.ellipse(rect(44, 57, 47, 61), fill="#ffe990")
    for i, (tid, lv, cap, frac, late) in enumerate(a._bars[:2]):
        if tid not in ("attack", "defense"):
            continue
        y = 20 + i * 16
        paste(image, tid, 100, y, 14)
        fill, light = ("#b26231", GOLD) if tid == "attack" else ("#2388a6", CYAN)
        if late:
            fill, light = "#bb3541", RED
        for j in range(min(3, cap)):
            x = 110 + 24 * j
            pen.rounded_rectangle(
                rect(x, y - 4.4, x + 21.5, y + 4.4), radius=6, fill="#363347"
            )
            key = "Mengsk:" + tid
            if (
                key in a._uncertain
                and a.cfg["auto_upgrades"]
                and a.track_levels.get(key, 0) <= j < lv - 1
            ):
                pen.ellipse(rect(x + 8, y - 2, x + 12, y + 2), fill=GOLD)
                continue
            n = min(1, max(0, lv - 1 + frac - j))
            if n:
                end = x + 0.5 + 20.5 * n
                pen.rounded_rectangle(
                    rect(x + 0.5, y - 3.8, end, y + 3.8), radius=5, fill=fill
                )
                pen.rounded_rectangle(
                    rect(x + 0.5, y - 3.8, end, y - 0.25), radius=4, fill=light
                )
        if late:
            pen.ellipse(rect(181.5, y - 2, 185.5, y + 2), fill=RED)
    e = panel.reading.points
    pen.line(rect(110, 69, 182, 69), fill="#634152", width=8)
    if e is not None:
        if e[1]:
            pen.line(rect(110, 69, 110 + e[1] * 0.72, 69), fill="#a47959", width=8)
        if e[0]:
            pen.line(rect(110, 69, 110 + e[0] * 0.72, 69), fill=GOLD, width=8)
    for x in (128, 146, 164):
        pen.line(rect(x, 67, x, 71), fill="#201623", width=5)
    return image


def roster(l, r, picture, text):
    w, x, y = rack(l)
    strip = art(f"p3-{w}").copy()
    words = []
    for i, left, top, width in slots(w):
        n = r.counts[i]
        size = 23 if width >= 52 else 21
        center = left + width / 2
        icon = center - (size * 0.52)
        paste(strip, "slot" + str(i), icon, top + 14, size, not n)
        words.append(
            (
                center + size * 0.51,
                top + 14,
                str(n) if n is not None else "—",
                (WARM if i < 4 else GOLD) if n else DIM,
                min(width - 26, 34),
            )
        )
    picture(strip, x, y, l.g, "imperial_roster")
    for i, (tx, ty, n, col, width) in enumerate(words):
        text(
            x + tx * l.g, y + ty * l.g, n, col, 15, width, l.g, "imperial_slot" + str(i)
        )


def rail(l, panel, picture, text):
    r = panel.reading
    key, spec = cells(panel)
    s, x, y = l.g, l.gx, l.gy + round(84 * l.g)
    strip = art(f"p{key}").copy()
    pen = ImageDraw.Draw(strip)
    words = []
    pos = 0
    for w, k in spec:
        if k == -3:
            paste(strip, "draft", pos + 13, 17, 21, not r.draft)
            value = f"{r.draft.amount}/4" if r.draft else "—"
            words.append(
                (
                    pos + 12 + w / 2,
                    value,
                    WARM if r.draft and r.draft.amount else DIM,
                    w - 24,
                )
            )
        elif k == -4:
            paste(strip, "nuke", pos + 12, 17, 20, r.nuke is None)
            value = "—" if r.nuke is None else str(r.nuke) + "s" if r.nuke else "0s"
            words.append(
                (
                    pos + 10 + w / 2,
                    value,
                    (GREEN if not r.nuke else GOLD) if r.nuke is not None else DIM,
                    w - 21,
                )
            )
        elif k == -5:
            value = imperial.NOTE[r.reserve][0]
            color = {
                "hold": GOLD,
                "cooldown": RED,
                "short": RED,
                "projected": GREEN,
                "marginal": GOLD,
            }.get(r.reserve, DIM)
            # 两级缩小后中文仍有左右各 1 像素的边距，预留完整的“征后够”三字。
            label_width = w - 8 if s < 0.5 else 40
            offset = 0 if value == "—" else 42 if s < 0.5 else 34
            words.append((pos + (w - offset) / 2, value, color, label_width, True))
        elif k == -6:
            state = r.sample.tech
            paste(strip, "stabilizer", pos + 15, 14, 19, state == "unknown")
            if state != "unknown":
                pen.ellipse(
                    rect(pos + 13, 24, pos + 17, 28),
                    fill={"missing": GOLD, "research": CYAN, "done": GREEN}[state],
                )
        elif k == -7:
            n = r.counts[3]
            building = r.sample.building if r.sample else None
            paste(strip, "slot3", 17, 17, 24, not n)
            words.extend(
                [
                    (47, f"×{n}" if n is not None else "—", GOLD if n else DIM, 35),
                    (
                        87,
                        "+" + str(building) if building is not None else "—",
                        CYAN if building else DIM,
                        37,
                    ),
                ]
            )
            pen.line(rect(66, 7, 66, 27), fill="#83584a", width=5)
        elif k == -8:
            paste(
                strip, "strike", pos + 16, 17, 23, r.strike_state in ("empty", "locked")
            )
            col = {"projected": GREEN, "short": RED, "cooldown": GOLD}.get(
                r.strike_state, DIM
            )
            value = "—" if r.strike is None else f"{r.strike}s"
            if r.strike_state == "locked":
                value = "Lv4"
            words.append((pos + 47, value, col, 34))
            pen.ellipse(
                rect(pos + 66, 13, pos + 74, 21), fill=col, outline="#251828", width=4
            )
            if r.strike_state == "projected":
                pen.line(
                    rect(pos + 67.5, 17, pos + 69.5, 19, pos + 73, 15),
                    width=6,
                    fill="#153227",
                )
        pos += w
    picture(strip, x, y, s, "imperial_rail")
    for i, (cx, value, col, width, *cn) in enumerate(words):
        text(
            x + cx * s,
            y + 17 * s,
            value,
            col,
            12 if cn else 14,
            width,
            s,
            "imperial_cell" + str(i),
            bool(cn) and value != "—",
        )


def interface(a, l, speech, eta, view, hidden, panel):
    r = panel.reading
    c = a.pet
    face = a.avatar("Mengsk", a._face)
    c.create_image(l.ax, l.ay, image=face, tags="avatar")
    if a._face == "wave" and r.p in (1, 3):
        buddy = a.avatar("Mengsk", "cover" if r.p == 1 else "arms")
        c.create_image(
            l.ax + l.avatar * 0.49,
            l.ay + l.avatar * 0.50,
            image=buddy,
            anchor="se",
            tags="aide",
        )
    picture, text = swarm_panel.draw(
        a,
        l,
        speech,
        eta,
        view.urgent,
        gauge(a, panel, view, hidden),
        lambda k: art("speech-" + k),
    )
    if not panel.running:
        return
    s = l.g
    meter = r.sample.meter if r.sample else None
    energy = r.energy
    rate = f"+{round(60 / meter.period)}/m" if meter and meter.period else "—"
    # 双重缩小至四成以下时，优先保留所有数字和每分钟单位。
    tiny = s < 0.4
    if tiny and len(rate) > 5:
        rate = rate.removeprefix("+")
    text(
        l.gx + 127 * s,
        l.gy + 59 * s,
        energy,
        GOLD if r.points else DIM,
        14,
        42 if tiny else 39,
        s,
        "imperial_energy",
    )
    text(
        l.gx + 166 * s,
        l.gy + 59 * s,
        rate,
        CYAN if meter and meter.period else DIM,
        10.5,
        44 if tiny else 39,
        s,
        "imperial_rate",
    )
    if r.p == 3:
        roster(l, r, picture, text)
    else:
        rail(l, panel, picture, text)
    if panel.board:
        z = l.avatar / 162
        word = "计划之中" if z < 0.72 else panel.board
        x, y = l.ax - 47 * z, l.ay + 56 * z
        picture(art("board"), x, y, z, "cue_board")
        text(x + 20 * z, y + 11 * z, word, WARM, 13, 63, z, "imperial_line", True)
