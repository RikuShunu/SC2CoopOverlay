"""雷诺的舰桥仪表。形状来自 SVG，动态填充在离屏层，数字保持系统字体清晰度。"""

from functools import lru_cache
from PIL import Image, ImageDraw, ImageTk
from engine import DATA
from dial import paint as paint_ring, steps as ring_steps
from petview import Layout, REACTIONS


@lru_cache(maxsize=8)
def panel(name):
    with Image.open(DATA / "bridge" / (name + ".png")) as src:
        return src.convert("RGBA")


def fit_actor(c, frame, side, height_ratio):
    # 在原图上按透明边界取有效区域，保留插画比例。
    box = frame.getchannel("A").point([0] * 112 + [255] * 144).getbbox()
    if box:
        frame = frame.crop(box)
    width = min(side - 2, round(height_ratio * side * frame.width / frame.height))
    return texture(c, frame, width)


def reaction(c, cid, state, side):
    with Image.open(DATA / "crew" / f"{cid.lower()}-{state}.png") as im:
        frame = im.convert("RGBA")
    if state == "regroup":
        return texture(c, frame, side)
    return fit_actor(c, frame, side, 1.236)


def artwork(c, state, side):
    if state in REACTIONS["Raynor"]:
        return reaction(c, "Raynor", state, side)
    with Image.open(DATA / "crew" / "raynor.png") as im:
        cell = {"normal": 0, "idle": 2}[state]
        w, h = im.size
        frame = im.crop(
            (round(w * cell / 3), 0, round(w * (cell + 1) / 3), h)
        ).convert("RGBA")
    return fit_actor(c, frame, side, 1.2)


def texture(c, source, width, *, fixed=None, cutoff=112, layer=None):
    # 固定底图按画布和用途各留一张。缩放或换角色会替换，不保存动态条、表盘和读数。
    if fixed is not None:
        if not hasattr(c, "_fixed_art"):
            c._fixed_art = {}
        old = c._fixed_art.get(fixed)
        if old and old[0] is source and old[1] == width and old[3] == cutoff:
            return old[2]
    # 动态条常有几秒只变文字。只在像素、尺寸和透明阈值全相同时复用上次的 Tk 图片。
    # 每个画布最多保留三层（表盘和两条仪表），不积累历史帧。
    reuse = layer is not None and fixed is None and source.mode == "RGBA"
    if reuse:
        if not hasattr(c, "_layers"):
            c._layers = {}
        layers = c._layers
        key = (width, cutoff, source.size, source.tobytes())
        old = layers.get(layer)
        if old and old[0] == key:
            return old[1]
    image = source.resize(
        (max(1, width), max(1, round(width * source.height / source.width))),
        Image.Resampling.LANCZOS,
    )
    # Windows Tk 的透明色只支持二值边界。使用 PNG 真透明通道，不按发色/白色抠图。
    image.putalpha(image.getchannel("A").point([0] * cutoff + [255] * (256 - cutoff)))
    result = ImageTk.PhotoImage(image, master=c)
    if fixed is not None:
        c._fixed_art[fixed] = source, width, result, cutoff
    if reuse:
        if layer not in layers and len(layers) >= 3:
            del layers[next(iter(layers))]
        layers[layer] = key, result
    return result


def layout(cfg, dpi, sw, sh, rail):
    from petview import percent, SIZES

    z, a, g, b = [percent(cfg.get(k, 100)) / 100 for k in SIZES]
    field = max(g, b) * 196
    height = 52 * b + (109 if rail else 84) * g
    w, h = 114 * a + field + 4, max(146 * a, height) + 4
    scale = min(z * dpi, (sw - 4) / w, (sh - 40) / h)
    p = lambda n: round(n * scale)
    top = (h - height) / 2
    return Layout(
        p(w),
        p(h),
        p(114 * a),
        p(57 * a),
        p(h / 2),
        p(114 * a + (field - 196 * g) / 2),
        p(top + 52 * b),
        g * scale,
        p(114 * a + (field - 196 * b) / 2),
        p(top),
        b * scale,
    )


def hit(x, y, n, rail, p3):
    if rail and 84 <= y < 109 and 8 <= x < 189:
        return (-2 if x < (63 if p3 else 98) else -4 if p3 and x >= 107 else -3), False
    row = int((y - 42 + n * 6.65) // 13.3) if 92 < x < 189 else -1
    return (row if 0 <= row < n else -1), 0 <= x < 190 and 1 <= y <= 81


def hover(index, r):
    def count(v):
        return "等待有效快照" if v is None else str(v) + " 座"

    if index == -2:
        return ("cyan", "轨道控制基地总数", count(r.total))
    if index == -3:
        return ("gold", "已满 200 能量", count(r.full))
    if index == -4:
        return (
            "cyan",
            "面板冷却速度",
            "等待有效快照"
            if r.bonus is None
            else f"+{r.bonus}%  ·  {1 + r.bonus / 100:.2f} 倍",
        )
    return None


def interface(a, l, speech, eta, sec, urgent, active, hidden, r, p3):
    c = a.pet
    mode = "red" if urgent else "gold" if active else "cyan"
    s = l.g
    x, y = l.gx, l.gy
    c._deck_images = []

    def image(src, x, y, scale, tag):
        fixed = tag if tag in ("speech", "bay") else None
        photo = texture(c, src, round(src.width / 5 * scale), fixed=fixed, layer=tag)
        c._deck_images.append(photo)
        c.create_image(x, y, image=photo, anchor="nw", tags=tag)

    def text(
        x, y, txt, color, size, w, scale, tag="deck", anchor="center", font="Consolas"
    ):
        item = c.create_text(
            round(x),
            round(y),
            text=txt,
            fill=color,
            anchor=anchor,
            tags=(tag, tag + "_text"),
        )
        for px in range(max(5, round(size * scale)), 2, -1):
            c.itemconfigure(item, font=(font, -px, "bold"))
            x0, _, x1, _ = c.bbox(item)
            if x1 - x0 <= w * scale:
                break
        while txt and x1 - x0 > w * scale:
            txt = txt[:-1]
            c.itemconfigure(item, text=txt + "…")
            x0, _, x1, _ = c.bbox(item)
        return item

    if speech:
        theme, head, detail = speech
        bg = "gold" if theme == "danger" else theme
        image(panel("radio-" + bg), l.bx, l.by, l.b, "speech")
        for line, offset, offset_y, col, size in [
            (head, 22, 14.2, "#ffffff", 14.5),
            (detail, 13, 34.5, "#def2ff", 13),
        ]:
            text(
                l.bx + l.b * offset,
                l.by + l.b * offset_y,
                line,
                col,
                size,
                182 - offset,
                l.b,
                "speech",
                "w",
                "Microsoft YaHei UI",
            )
    face = panel("bridge-" + mode).copy()
    pen = ImageDraw.Draw(face)

    def rect(X, Y, X1, Y1):
        return tuple(round(t * 5) for t in (X, Y, X1, Y1))

    def polygon(coords, color, edge=None):
        pen.polygon([round(t * 5) for t in coords], fill=color, outline=edge, width=3)

    def line(coords, color, width):
        pen.line(
            [round(t * 5) for t in coords],
            fill=color,
            width=round(5 * width),
            joint="curve",
        )

    tint = {"red": "#ff5c55", "gold": "#ffb54c", "cyan": "#42dfff"}[mode]
    bright = {"red": "#fff3de", "gold": "#ffe2a0", "cyan": "#c1faff"}[mode]
    # 30 段，每段为最近 60 秒中的 2 秒。表盘进入战斗后显示已过时间。
    ticks = ring_steps(sec, active)
    for rad, weight, ink in ((31.65, 3.8, tint), (31, 1.1, bright)):
        paint_ring(
            face, rect(46 - rad, 42 - rad, 46 + rad, 42 + rad),
            ticks, ink, round(5 * weight), end=-79.2,
        )
    if hidden:
        polygon([37, 56, 46, 51, 55, 56, 46, 61], "#ffd986")
        pen.ellipse(rect(42, 52, 50, 60), fill="#151b32")
        pen.ellipse(rect(44, 54, 48, 58), fill="#ffe5a7")
    elif ticks:
        line([40, 55, 46, 58, 52, 55], tint, 1.3)
    else:
        line([41, 55, 51, 55], "#478bb4", 1.1)
    for i, (tid, lv, cap, progress, late) in enumerate(a._bars):
        cy = 42 + (i - (len(a._bars) - 1) / 2) * 13.3
        attack = tid.endswith("attack")
        mech = tid.startswith("vehicle")
        color = "#ffc477" if attack else "#91e9ff"
        if mech:
            polygon([95, cy, 111, cy, 109, cy + 5, 97, cy + 5], color)
            polygon([97, cy, 100, cy - 5, 106, cy - 5, 109, cy], color)
            line([98, cy + 2.3, 108, cy + 2.3], "#193458", 1.4)
            if attack:
                line([103, cy - 1, 112, cy - 5], color, 2)
            else:
                polygon(
                    [101, cy - 3, 105, cy - 3, 105, cy, 103, cy + 2, 101, cy], "#193458"
                )
        elif attack:
            for j in [-4, 0, 4]:
                polygon(
                    [
                        102 + j,
                        cy + 4,
                        102 + j,
                        cy - 2,
                        103.3 + j,
                        cy - 5,
                        104.6 + j,
                        cy - 2,
                        104.6 + j,
                        cy + 4,
                    ],
                    color,
                )
                line([102 + j, cy + 5, 105 + j, cy + 5], "#ffe7bf", 0.8)
        else:
            polygon(
                [
                    97,
                    cy - 4,
                    103,
                    cy - 6,
                    109,
                    cy - 4,
                    108,
                    cy + 2,
                    103,
                    cy + 6,
                    98,
                    cy + 2,
                ],
                color,
            )
            polygon([103, cy - 4, 107, cy - 3, 106, cy + 1, 103, cy + 4], "#193458")
        key = "Raynor:" + tid
        for j in range(cap):
            step = 61 / cap
            X = 116 + j * step
            right = X + step - 2
            polygon(
                [X + 2, cy - 4, right + 2, cy - 4, right, cy + 4, X, cy + 4],
                "#172333",
                "#61758a",
            )
            f = max(0, min(1, lv - 1 + progress - j))
            if (
                key in a._uncertain
                and a.cfg["auto_upgrades"]
                and a.track_levels.get(key, 0) <= j < lv - 1
            ):
                pen.ellipse(rect(X + 8, cy - 1.8, X + 11.6, cy + 1.8), fill="#ffca66")
            elif f:
                e = X + 1 + max(0.7, (step - 4) * f)
                polygon(
                    [X + 3, cy - 3, e + 2, cy - 3, e, cy + 3, X + 1, cy + 3],
                    "#ff8c3b" if late else "#189ebd",
                )
                polygon(
                    [X + 3, cy - 3, e + 2, cy - 3, e + 1, cy, X + 2, cy],
                    "#ffe18a" if late else "#80f4ff",
                )
                line(
                    [X + 3, cy - 2.5, e + 2, cy - 2.5],
                    "#fff7c5" if late else "#ecfcff",
                    0.75,
                )
        if late:
            pen.ellipse(rect(179, cy - 1.8, 182.6, cy + 1.8), fill="#ff813c")
    image(face, x, y, s, "dial")
    text(
        x + 46 * s,
        y + 42 * s,
        eta,
        bright,
        17 if len(eta) <= 5 else 14.4,
        51,
        s,
        "time",
    )
    if r:
        image(panel("bay-3" if p3 else "bay-2"), x, y + round(84 * s), s, "bay")
        vals = [
            (48 if p3 else 73, r.total, "#e2faff"),
            (94 if p3 else 140, r.full, "#ffda7f" if r.full else "#d3e4f4"),
        ]
        if p3:
            vals.append((156, None if r.bonus is None else f"+{r.bonus}%", "#a8f5ff"))
        for i, (pos, v, col) in enumerate(vals):
            text(
                x + pos * s,
                y + 98 * s,
                "—" if v is None else str(v),
                col if v != None else "#98aabe",
                13.5,
                24 if i < 2 else 42,
                s,
                "readout",
            )
