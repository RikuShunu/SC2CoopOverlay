"""霍纳与汉 · 舰桥、婚戒与两队科技。所有命中区与画面共用仪表坐标。"""

from functools import lru_cache

from PIL import Image, ImageDraw

import bridge
import swarm_panel
from dial import paint, steps
from engine import DATA
from swarm_panel import rect

CYAN, PINK = "#82efff", "#ff9aaa"
DIM, GOLD, GREEN = "#99aac2", "#ffca70", "#67ffc8"
WIDTH = 192


@lru_cache(maxsize=18)
def art(name):
    with Image.open(DATA / "couple" / (name + ".png")) as image:
        return image.convert("RGBA")


@lru_cache(maxsize=10)
def actor(state, han=False):
    name = "horner-" + ("han-" if han else "") + state
    with Image.open(DATA / "crew" / (name + ".png")) as image:
        return image.convert("RGBA")


def artwork(canvas, state, side, han=False):
    pic = actor(state, han)
    width = min(side - 2, round((side - 2) * pic.width / pic.height))
    # 婚戒辉光带半透明底，Tk 色键窗口只保留实心轮廓。
    return bridge.texture(
        canvas, pic, width, fixed="couple_actor", cutoff=185 if state == "full" else 112
    )


def hit(l, x, y, n, p, running):
    x, y = (x - l.gx) / l.g, (y - l.gy) / l.g
    if running and 2 <= x < 194:
        if 84 <= y < 116:
            return (-2 if x < 80 else -4 if x >= 116 else -3), False
        if 116 <= y < 148:
            return -5 - int((x - 2) * (8, 4, 4, 3)[p] / WIDTH), False
    return swarm_panel.hit(x, y, n, False, False)


def dial(a, view, hidden):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    if view.urgent:
        pen.ellipse(rect(20, 16, 72, 68), fill="#631734")
    tint = "#ff5c4e" if view.urgent else GOLD if view.active else CYAN
    paint(
        base,
        rect(14, 10, 78, 74),
        steps(view.seconds, view.active),
        tint,
        16,
        unlit="#2b4160",
    )
    swarm_panel.tracks(a, pen, hidden, "Horner", "#058bbb", CYAN, tint)
    return base


def _symbol(pen, i, fallback, color):
    x = 16 if not i else 180
    if fallback:  # 仅有阵营人口时改为人形，不能沿用增益符号
        pen.ellipse(rect(x - 3, 7, x + 3, 13), fill=color)
        pen.polygon(rect(x - 6, 20, x - 5, 16, x, 14, x + 5, 16, x + 6, 20), fill=color)
    elif i == 0:
        pen.polygon(
            rect(x - 7, 8, x, 6, x + 7, 8, x + 6, 16, x, 21, x - 6, 16), fill=color
        )
        pen.line(rect(x, 9, x, 17), fill="#112649", width=10)
        pen.line(rect(x - 4, 13, x + 4, 13), fill="#112649", width=10)
    else:
        for shift in (-5, 1):
            xx = x + shift
            pen.polygon(
                rect(xx - 3, 7, xx + 1, 7, xx + 6, 13, xx, 19, xx - 4, 19, xx + 1, 13),
                fill=color,
            )


def bond(state, rings):
    src = art("bond-full" if state.full or rings else "bond").copy()
    pen = ImageDraw.Draw(src)
    for i, side in enumerate(state.sides):
        fallback = side.gain is None
        color = DIM if fallback else (CYAN, PINK)[i]
        _symbol(pen, i, fallback, color)
        progress = 0 if fallback else min(1, side.score / 100)
        for k in range(10):
            x = 17 + k * 6.1 if i == 0 else 173 - k * 6.1
            pen.rectangle(
                rect(x, 22, x + 5.2, 25), fill="#3a465e" if i == 0 else "#653d59"
            )
            frac = min(1, progress * 10 - k)
            if frac > 0:
                xe = x if i == 0 else x + 5.2 * (1 - frac)
                pen.rectangle(rect(xe, 22, xe + 5.2 * frac, 25), fill=color)
                pen.line(rect(xe, 22, xe + 5.2 * frac, 22), fill="#fffce4", width=4)
    return src


def lamp(pen, x, y, r, flag):
    b = rect(x - r, y - r, x + r, y + r)
    if flag == "?":
        pen.line(rect(x - r, y, x + r, y), fill=DIM, width=7)
    elif flag == "0":
        pen.ellipse(b, outline=DIM, width=5)
    elif flag == "~":
        pen.ellipse(b, outline=GOLD, width=5)
        pen.pieslice(b, 90, 270, fill=GOLD)
    else:
        pen.ellipse(b, fill=GREEN)
        pen.ellipse(rect(x - r * 0.6, y - r * 0.65, x, y), fill="#ebfff7")


def roster(state, compact=False):
    src = Image.new("RGBA", (196 * 5, 32 * 5))
    pen = ImageDraw.Draw(src)
    cells = state.systems.cells
    p = state.p
    w = WIDTH / len(cells)
    for i, cell in enumerate(cells):
        x = 2 + i * w
        accent = PINK if p == 1 or (p == 0 and i < 4) else CYAN
        if p == 3:
            accent = (GOLD, PINK, CYAN)[i]
        outline = accent if cell.lit else "#667892"
        pen.polygon(
            rect(
                x + 0.8,
                6,
                x + 5,
                2,
                x + w - 4,
                2,
                x + w - 0.8,
                5,
                x + w - 0.8,
                25,
                x + w - 5,
                30,
                x + 4,
                30,
                x + 0.8,
                26,
            ),
            fill="#121d34",
            outline=outline,
            width=5,
        )
        pen.line(
            rect(x + 6, 4, x + w - 5, 4),
            fill="#362239" if accent == PINK else "#213455",
            width=6,
        )
        icon = art(cell.icon)
        if compact and p == 2 and cell.stock is None:
            # 无库存数据时必须保留“场”，小格改为图标在上、在场数在下。
            icon = icon.resize((60, 60), Image.Resampling.LANCZOS)
            src.alpha_composite(icon, (round((x + w / 2) * 5) - 30, 10))
            continue
        if p == 0:
            icon = icon.resize((96, 96), Image.Resampling.LANCZOS)
        src.alpha_composite(icon, (round((x + 2.4) * 5), 15 if p == 0 else 20))
        if p in (0, 1):
            for j, flag in enumerate(cell.tech):
                offset = j - (len(cell.tech) - 1) / 2
                if p == 0:
                    lamp(pen, x + w / 2 + offset * 8, 25.2, 2.25, flag)
                else:
                    lamp(pen, x + 35 + offset * 9, 16, 3.4, flag)
        if p == 2:
            if cell.catch is not None:
                color = GREEN if cell.catch else "#ff955d"
                pen.polygon(
                    rect(
                        x + 29,
                        23,
                        x + 36,
                        23,
                        x + 40,
                        20,
                        x + 42,
                        23,
                        x + 39,
                        26,
                        x + 29,
                        26,
                    ),
                    fill=color,
                )
            if cell.stock is not None:
                for j in range(5):
                    xx = x + 26 + j * 3.55
                    pen.rectangle(
                        rect(xx, 5, xx + 2.5, 7),
                        fill=CYAN if j < cell.stock else "#4d5c76",
                    )
    return src


def interface(a, l, speech, eta, view, hidden, state, rings):
    han = state.p == 1
    pose = "full" if rings else a._face
    pic = artwork(a.pet, pose, l.avatar, han)
    a.pet.create_image(
        l.ax,
        l.ay,
        image=pic,
        tags=("avatar", "han" if han else "horner", "pair_" + pose),
    )
    picture, text = swarm_panel.draw(
        a,
        l,
        speech,
        eta,
        view.urgent,
        dial(a, view, hidden),
        lambda t: art("speech-" + t),
    )
    if not state.running:
        return
    x, s = l.gx, l.g
    y = l.gy + round(84 * s)
    picture(bond(state, rings), x, y, s, "bond")
    for i, side in enumerate(state.sides):
        color = DIM if side.gain is None else (CYAN, PINK)[i]
        value = side.text
        if s < 0.5 and side.gain is not None and len(value) > 6:
            value = f"{value[0]}{side.gain:.1f}%"
        text(x + (52 + i * 92) * s, y + 13.4 * s, value, color, 15, 54, s, "bond")
    y = l.gy + round(116 * s)
    compact = s < 0.5
    picture(roster(state, compact), x, y, s, "squadron")
    if state.p not in (2, 3):
        return
    for i, cell in enumerate(state.systems.cells):
        if state.p == 3:
            color = {"warn": "#ff9989", "ready": GREEN, "pending": GOLD}.get(
                cell.status, DIM
            )
            text(
                x + (27 + i * 64) * s,
                y + 16 * s,
                cell.text,
                color,
                11.5,
                36,
                s,
                "squadron",
                True,
            )
        elif cell.stock is None:
            text(
                x + ((26 if compact else 24) + i * 48) * s,
                y + (22 if compact else 16) * s,
                cell.text,
                DIM,
                11.5,
                44 if compact else 22,
                s,
                "squadron",
                not compact,
            )
        else:
            color = GREEN if cell.stock else GOLD
            text(
                x + (36 + i * 48) * s,
                y + 14.5 * s,
                cell.text,
                color,
                15,
                19,
                s,
                "squadron",
            )
