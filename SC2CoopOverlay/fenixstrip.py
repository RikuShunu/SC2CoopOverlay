"""菲尼克斯的微缩备用栏。和战术页共用六个读数，不依赖气泡开关。"""

from PIL import Image, ImageDraw, ImageTk

import fenix
from battle import RESERVES
from bridge import reaction
from icons import unit

SHORT = ("军团", "使徒", "不朽", "巨像", "侦察", "航母")
HEROES = fenix.HEROES


def artwork(c, state, side):
    return reaction(c, "Fenix", state, side)


def counts(app):
    result = []
    numbers = fenix.numbers(app)
    for name in RESERVES:
        manual = app.task_inputs.get(("Fenix", name), "—")
        result.append(int(manual) if manual and manual != "—" else numbers.get(name))
    return tuple(result)


def index(layout, x, y):
    if not layout.strip or not (
        0 <= x < layout.w and layout.h - layout.strip <= y < layout.h
    ):
        return -1
    row = int((y - layout.h + layout.strip) * (layout.rows + 1) / layout.strip)
    if row == 0:
        return 6 + int(x * 3 / layout.w)
    cols = 6 // layout.rows
    return int(x * cols / layout.w) + (row - 1) * cols


def _projection(i, side):
    """简化成两片护肩、四足中央球舱和前掠弯月。保留游戏按钮的方向。"""
    im = Image.new("RGBA", (144, 144))
    d = ImageDraw.Draw(im)
    light = "#e6f6ff"
    tint = ("#ffa347", "#66e0ff", "#5ef3c9")[i]
    shadow = "#416181"

    def wing(points, color):
        for sign in (-1, 1):
            d.polygon(
                [((12 + (x - 12) * sign) * 6, y * 6) for x, y in points], fill=color
            )

    if i == 0:
        wing(
            [(12, 7), (8, 8), (3, 4), (0, 14), (4, 11), (6, 16), (8, 12), (12, 16)],
            light,
        )
        wing([(12, 14), (8, 12), (5, 21), (8, 22), (12, 17)], shadow)
        wing([(10, 1), (12, 1), (12, 7), (9, 6)], light)
        wing([(9, 4), (12, 5), (12, 7), (9, 6)], tint)
        wing([(5, 9), (0, 17), (4, 15)], tint)
        d.ellipse((60, 53, 84, 77), fill=tint)
    elif i == 1:
        wing([(12, 8), (5, 5), (0, 12), (2, 17), (3, 12), (7, 10), (12, 12)], tint)
        wing([(12, 11), (5, 11), (3, 16), (5, 23), (7, 16), (12, 14)], light)
        d.ellipse((37, 8, 107, 83), fill=shadow, outline=light, width=7)
        d.ellipse((46, 18, 98, 73), fill=tint)
        d.ellipse((53, 23, 78, 49), fill="white")
    else:
        wing([(12, 11), (7, 10), (1, 1), (2, 11), (7, 16), (12, 19)], light)
        wing([(12, 13), (5, 11), (1, 5), (4, 13), (12, 17)], shadow)
        wing([(12, 7), (9, 14), (12, 23)], tint)
        d.ellipse((59, 67, 85, 91), fill="white")
    return im.resize((side, side), Image.Resampling.LANCZOS)


def _hangar(c, l, state, ch):
    y0 = l.h - l.strip
    width = l.w / 3
    side = max(6, round(min(ch * 0.91, width * 0.31)))
    if getattr(c, "_suit_size", None) != side:
        c._suits = [
            ImageTk.PhotoImage(_projection(i, side), master=c) for i in range(3)
        ]
        c._suit_size = side
    for i in range(3):
        x = round(i * width) + 1
        right = round((i + 1) * width) - 1
        mid = round(y0 + ch * 0.5)
        top = round(y0) + 1
        low = round(y0 + ch) - 1
        shift = max(1, round(ch * 0.24))
        active = state.deployed == i
        value = state.status[i] if state.p == 1 else fenix.NAMES[i]
        live = value == "可"
        edge = "#ffb14e" if active else "#68e5cb" if live else "#516683"
        fill = "#422315" if active else "#0d353d" if live else "#151f32"
        c.create_polygon(
            x,
            mid,
            x + shift,
            top,
            right - shift,
            top,
            right,
            mid,
            right - shift,
            low,
            x + shift,
            low,
            fill=fill,
            outline=edge,
            tags="suit",
        )
        if active:
            c.create_line(
                x + shift,
                top,
                right - shift,
                top,
                width=max(1, round(ch * 0.095)),
                fill="#ffdf85",
                tags="suit",
            )
        c.create_image(
            round(x + width * 0.21), mid, image=c._suits[i], tags=("suit", "suit_icon")
        )
        tag = c.create_text(
            round(x + width * 0.64),
            mid,
            text=value,
            fill="#ffdc8b" if active else "#8dffe5" if live else "#c9d8ef",
            tags=("suit", "suit_text"),
        )
        for px in range(max(5, round(0.54 * ch)), 2, -1):
            c.itemconfigure(tag, font=("Microsoft YaHei UI", -px, "bold"))
            a, b, d, e = c.bbox(tag)
            if d - a <= width * 0.56 and b >= y0 and e <= y0 + ch:
                break


def draw(c, l, values, state=None):
    if not l.strip:
        return
    cols = 6 // l.rows
    cw = l.w / cols
    ch = l.strip / (l.rows + 1)
    state = state or fenix.Reading(0)
    _hangar(c, l, state, ch)
    scale = min(cw / 51, ch / 25)
    side = max(7, round(min(cw * 0.47, ch * 0.86)))
    if getattr(c, "_icon_size", None) != side:
        c._reserve_icons = [
            ImageTk.PhotoImage(unit(i, side), master=c) for i in range(6)
        ]
        c._icon_size = side

    def label(x, y, value, color, size, width):
        tag = c.create_text(
            round(x), round(y), text=value, fill=color, tags=("reserve", "reserve_text")
        )
        for px in range(max(6, round(size * scale)), 3, -1):
            c.itemconfigure(tag, font=("Microsoft YaHei UI", -px, "bold"))
            left, _, right, _ = c.bbox(tag)
            if right - left <= width:
                break

    for i, (name, value) in enumerate(zip(SHORT, values)):
        x = (i % cols) * cw
        y = l.h - l.strip + (1 + i // cols) * ch
        empty = value == 0
        tint = "#ff8a89" if empty else "#8396ab" if value is None else "#6cecf4"
        shade = "#431e2c" if empty else "#101e32" if value is None else "#102c41"
        gap = max(1, round(scale))
        r = round(4 * scale)
        a, b, d, e = (
            round(x) + gap,
            round(y) + gap,
            round(x + cw) - gap,
            round(y + ch) - gap,
        )
        c.create_polygon(
            a + r,
            b,
            d - r,
            b,
            d,
            b,
            d,
            b + r,
            d,
            e - r,
            d,
            e,
            d - r,
            e,
            a + r,
            e,
            a,
            e,
            a,
            e - r,
            a,
            b + r,
            a,
            b,
            smooth=True,
            fill=shade,
            tags="reserve",
        )
        if state.active[i] is True:
            # 把在役指示灯放在格子上沿，避免盖住军团士兵的双刃。
            mid = round(x + cw * 0.5)
            span = max(2, round(cw * 0.30))
            height = max(1, round(ch * 0.08))
            c.create_polygon(
                mid - span,
                b,
                mid + span,
                b,
                mid + span - height,
                b + height,
                mid - span + height,
                b + height,
                fill="#ffcf68",
                tags=("reserve", "hero_live"),
            )
        c.create_image(
            round(x + 0.32 * cw),
            round(y + ch / 2),
            image=c._reserve_icons[i],
            tags=("reserve", "reserve_icon"),
        )
        label(
            x + 0.76 * cw,
            y + ch / 2,
            "—" if value is None else str(value),
            tint,
            15,
            cw * 0.42,
        )
