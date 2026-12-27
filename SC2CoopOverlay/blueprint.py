"""斯旺的蓝图挂件。底图在 data/workshop，随局变化的数字在这里画。"""

from functools import lru_cache
from dial import paint as paint_ring, steps as ring_steps

from PIL import Image, ImageDraw

import bridge
import petview
from engine import DATA
from swann import FLEET_MIN


def layout(cfg, dpi, sw, sh):
    z, a, g, b = [petview.percent(cfg.get(key, 100)) / 100 for key in petview.SIZES]
    side, body = 122 * a, 52 * b + 102 * g
    pad = 196 * max(g, b)
    w, h = side + pad + 4, max(148 * a, body) + 4
    s = min(z * dpi, (sw - 4) / w, (sh - 40) / h)
    px = lambda n: round(n * s)
    top = (h - body) / 2
    return petview.Layout(
        px(w),
        px(h),
        px(side),
        px(1 + side / 2),
        px(h / 2),
        px(side + 2 + (pad - 196 * g) / 2),
        px(top + 52 * b),
        s * g,
        px(side + 2 + (pad - 196 * b) / 2),
        px(top),
        s * b,
    )


def hit(x, y, bars, ingame):
    if ingame and 103 <= x <= 185:
        if 9 <= y < 37:
            return -2, True
        if 37 <= y < 65:
            return -3, True
        if 65 <= y <= 94:
            tid = "vehicle_attack" if y < 80 else "vehicle_armor"
            for idx, bar in enumerate(bars):
                if bar[0] == tid:
                    return idx, True
    return -1, 10 <= x < 103 and 5 <= y <= 98


@lru_cache(maxsize=11)
def art(name):
    root = DATA / ("crew" if name.startswith("swann-") else "workshop")
    with Image.open(root / (name + ".png")) as f:
        return f.convert("RGBA")


def artwork(canvas, pose, side):
    return bridge.fit_actor(canvas, art("swann-" + pose), side, 1.19)


def draft(a, view, hidden, reading):
    paper = art("plan").copy()
    pen = ImageDraw.Draw(paper)

    def xy(*coords):
        return tuple(round(n * 5) for n in coords)

    # 一圈 60 秒，每两秒一格。红色表示临战，接敌后转为金色，中央显示已过时间。
    count = ring_steps(view.seconds, view.active)
    color = "#ff6252" if view.urgent else "#ffbe4a" if view.active else "#48f2fa"
    if view.urgent:
        pen.ellipse(
            xy(30.8, 24.8, 83.2, 77.2), fill="#531e30", outline="#ffaf92", width=5
        )
    paint_ring(paper, xy(26.6, 20.6, 87.4, 81.4), count, color, 14, unlit="#385986")
    if hidden:
        pen.polygon(xy(48, 70, 57, 65.8, 66, 70, 57, 74.2), fill="#ffdf8a")
        pen.ellipse(xy(53.5, 66.5, 60.5, 73.5), fill="#092538")
        pen.ellipse(xy(55.6, 68.6, 58.4, 71.4), fill="#feffff")
    # 四个勾选框对应固定的工程站研究项。队列中是琥珀色空框，完成后才填满。
    for j in range(4):
        x = 148 + 8 * j
        state = reading.bay.states[j] if reading and reading.bay else -1
        pen.rectangle(
            xy(x, 60, x + 6, 62.5),
            outline="#ffbb5a" if state == 2 else "#b9def7",
            fill="#72fbdf" if state == 1 else "#123770",
            width=3,
        )
    # 攻防互相独立，换位置、关闭其中一路都不影响另一路。
    active = {bar[0]: bar for bar in a._bars}
    for tid, y in (("vehicle_attack", 73.5), ("vehicle_armor", 87)):
        _, lv, cap, progress, late = active.get(tid, (tid, 0, 3, 0, False))
        ink = "#ff7059" if late else "#ffcc61" if tid == "vehicle_attack" else "#70f6f7"
        w = 57 / cap
        for j in range(cap):
            x = 125 + w * j
            pen.polygon(
                xy(x, y + 3.7, x + 2, y - 3.7, x + w - 1, y - 3.7, x + w - 3, y + 3.7),
                fill="#0b274d",
                outline="#91c5e2" if tid in active else "#577d9b",
                width=3,
            )
            f = min(1, max(0, lv - 1 + progress - j))
            if (
                "Swann:" + tid in a._uncertain
                and a.cfg["auto_upgrades"]
                and (a.track_levels.get("Swann:" + tid, 0) <= j < lv - 1)
            ):
                pen.ellipse(xy(x + 6, y - 2, x + 10, y + 2), fill="#ffdf65")
            elif f:
                length = (w - 5) * f
                pen.polygon(
                    xy(
                        x + 1,
                        y + 2.9,
                        x + 3,
                        y - 2.9,
                        x + 3 + length,
                        y - 2.9,
                        x + 1 + length,
                        y + 2.9,
                    ),
                    fill=ink,
                )
                pen.line(
                    xy(x + 3, y - 2.35, x + 3 + length, y - 2.35),
                    fill="#fff8dc",
                    width=3,
                )
        if late:
            pen.ellipse(xy(180, y - 1.8, 183.6, y + 1.8), fill="#ff6457")
    return paper


def interface(a, L, speech, eta, view, hidden, reading):
    c = a.pet
    c._workshop_images = []

    def put(img, x, y, scale, tag):
        fixed = "speech" if tag == "speech" else None
        photo = bridge.texture(c, img, round(196 * scale), fixed=fixed, layer=tag)
        c._workshop_images.append(photo)
        c.create_image(x, y, image=photo, anchor="nw", tags=tag)

    def text(x, y, msg, ink, size, width, tag, speech_row=False):
        ox, oy, s = (L.bx, L.by, L.b) if speech_row else (L.gx, L.gy, L.g)
        item = c.create_text(
            ox + round(x * s),
            oy + round(y * s),
            text=msg,
            fill=ink,
            anchor="w" if speech_row else "center",
            tags=("speech", "speech_text") if speech_row else tag,
        )
        font = "Microsoft YaHei UI" if speech_row else "Consolas"
        for px in range(max(5, round(size * s)), 1, -1):
            c.itemconfigure(item, font=(font, -px, "bold"))
            left, _, right, _ = c.bbox(item)
            if right - left <= width * s:
                break

    put(draft(a, view, hidden, reading), L.gx, L.gy, L.g, "dial")
    digits = "#fff0c8" if view.urgent or view.active else "#efffff"
    text(57, 51, eta, digits, 16.7, 53, "time")
    f = reading.factory if reading else None
    b = reading.bay if reading else None
    text(
        163,
        23,
        "×" + str(f.total) if f else "—",
        "#ffdb68" if f and f.total >= FLEET_MIN else "#f7ffff",
        18.5,
        40,
        "factory_count",
    )
    text(
        163,
        50,
        b.label() if b else "—",
        "#86ffce" if b and all(x == 1 for x in b.states) else "#f7ffff",
        17.5,
        40,
        "bay_count",
    )
    if speech:
        theme, head, line = speech
        put(art("bubble-" + theme), L.bx, L.by, L.b, "speech")
        fleet = theme == "fleet"
        text(26, 14.5, head, "#163255" if fleet else "#fffdf1", 15, 163, None, True)
        text(
            14,
            36,
            line,
            "#dffcff" if fleet else "#152841",
            13.6,
            116 if fleet else 170,
            None,
            True,
        )
