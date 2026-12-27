"""挂件公用布局、攻防、悬停区域和文字。各指挥官自行提供表盘与底栏。"""

from bridge import texture
from petview import SIZES, Layout, percent


def layout(cfg, dpi, sw, sh, rail, actor_width=114, *, actor_height=146, rail_height=32):
    z, a, g, b = [percent(cfg.get(k, 100)) / 100 for k in SIZES]
    right = max(g, b) * 196
    deck = 52 * b + (84 + (rail_height if rail else 0)) * g
    w, h = actor_width * a + right + 4, max(actor_height * a, deck) + 4
    s = min(z * dpi, (sw - 4) / w, (sh - 40) / h)
    u = lambda n: round(n * s)
    top = (h - deck) / 2
    return Layout(
        u(w),
        u(h),
        u(actor_width * a),
        u(actor_width * a / 2),
        u(h / 2),
        u(actor_width * a + (right - 196 * g) / 2),
        u(top + 52 * b),
        g * s,
        u(actor_width * a + (right - 196 * b) / 2),
        u(top),
        b * s,
    )


def hit(x, y, n, rail, pair):
    if rail and 85 <= y < 116 and 3 <= x <= 193:
        if pair:
            return (-3 if x < 98 else -4), False
        return (-2 if x < 75 else -3 if x < 132 else -4), False
    i = int((y - 42 + 6.45 * n) // 12.9) if 91 < x < 189 else -1
    return (i if 0 <= i < n else -1), 0 <= x <= 193 and 0 < y < 84


def rect(*values):
    return tuple(round(v * 5) for v in values)


def tracks(a, pen, hidden, cid, base, highlight, glow):
    def line(xy, color, w=1):
        pen.line(rect(*xy), fill=color, width=round(5 * w), joint="curve")

    def poly(xy, color):
        pen.polygon(rect(*xy), fill=color)

    if hidden:
        # 菱形反隐标志独立于上方常驻的竖瞳装饰。
        poly([37, 57, 46, 51, 55, 57, 46, 63], "#ffe791")
        pen.ellipse(rect(42, 53, 50, 61), fill="#4d1431")
        pen.ellipse(rect(45, 55, 48, 58), fill="#fff6af")
    else:
        line([40, 55, 46, 59, 52, 55], glow, 1.2)
    for i, (tid, lv, cap, progress, late) in enumerate(a._bars):
        cy = 42 + (i - (len(a._bars) - 1) / 2) * 12.9
        color = "#ffca87" if tid.endswith("attack") else "#87eeff"
        if tid in ("melee_attack", "ground_attack", "attack"):
            for j in range(3):
                x = 95 + 4 * j
                poly(
                    [x - 1, cy + 4, x + 1, cy - 3, x + 5, cy - 6, x + 2, cy + 3], color
                )
        elif tid == "missile_attack":
            line([94, cy + 3, 105, cy - 2], color, 1.8)
            poly([100, cy - 3, 111, cy - 6, 105, cy + 1], color)
            line([96, cy + 5, 105, cy + 1], color)
        else:
            if tid.startswith("air"):
                for sign in [-1, 1]:
                    poly(
                        [
                            102,
                            cy,
                            102 + 9 * sign,
                            cy - 6,
                            102 + 7 * sign,
                            cy,
                            102,
                            cy + 3,
                        ],
                        color,
                    )
                    line([102, cy + 3, 102 + 6 * sign, cy + 2], color)
            if tid.endswith("armor") or tid == "defense":
                r = 4 if tid.startswith("air") else 6
                poly(
                    [
                        102 - r,
                        cy - 4,
                        102,
                        cy - 5,
                        102 + r,
                        cy - 4,
                        102 + r - 1,
                        cy + 2,
                        102,
                        cy + 6,
                        103 - r,
                        cy + 2,
                    ],
                    color,
                )
                line([102, cy - 4, 102, cy + 3], "#342244", 1.1)
            else:
                poly([100, cy, 104, cy, 102, cy + 6], color)
        key = cid + ":" + tid
        for j in range(cap):
            x = 114 + j * 21.7
            pen.rounded_rectangle(
                rect(x, cy - 3.6, x + 20, cy + 3.6),
                radius=17 if cid == "Kerrigan" else 9,
                fill="#3f2444",
                outline="#845677",
                width=3,
            )
            part = min(1, max(0, lv - 1 + progress - j))
            if (
                key in a._uncertain
                and a.cfg["auto_upgrades"]
                and a.track_levels.get(key, 0) <= j < lv - 1
            ):
                pen.ellipse(rect(x + 8, cy - 2, x + 12, cy + 2), fill="#ffbf77")
            elif part:
                end = x + 1 + 18 * part
                pen.rounded_rectangle(
                    rect(x + 0.6, cy - 3, end, cy + 3),
                    radius=14,
                    fill="#fa5935" if late else base,
                )
                pen.rounded_rectangle(
                    rect(x + 1, cy - 2.6, end, cy),
                    radius=6,
                    fill="#ffdf79" if late else highlight,
                )
                if part > 0.25:
                    line([x + 3, cy - 2, end - 1, cy - 2], "#ffefd8", 0.8)
        if late:
            pen.ellipse(rect(180, cy - 2, 184, cy + 2), fill="#ff9142")


def draw(a, l, speech, eta, urgent, face, bubble):
    c = a.pet
    c._deck_images = []

    def picture(src, x, y, scale, tag):
        fixed = "speech" if tag == "speech" else None
        f = texture(c, src, round(src.width / 5 * scale), fixed=fixed, layer=tag)
        c._deck_images.append(f)
        c.create_image(x, y, image=f, anchor="nw", tags=tag)

    def text(x, y, value, col, size, width, scale, tag, cn=False):
        font = "Microsoft YaHei UI" if cn else "Consolas"
        # Tk 的文字包围框左右各多出 1 个像素。双重缩小时不让边距挤掉数字。
        available = width * scale + (2 if scale < 0.5 and not cn else 0)
        item = c.create_text(
            round(x),
            round(y),
            text=value,
            fill=col,
            anchor="w" if cn else "center",
            tags=(tag, tag + "_text"),
        )
        for px in range(
            max(5, round(size * scale)), max(2, round(size * scale * 0.69) - 1), -1
        ):
            c.itemconfigure(item, font=(font, -px, "bold"))
            box = c.bbox(item)
            if box[2] - box[0] <= available:
                return
        while value and box[2] - box[0] > available:
            value = value[:-1]
            c.itemconfigure(item, text=value + "…")
            box = c.bbox(item)

    if speech:
        theme, head, detail = speech
        bg = "gold" if theme == "danger" else theme
        picture(bubble(bg), l.bx, l.by, l.b, "speech")
        for value, offset, color, size in [
            (head, 15, "#fff8df", 14),
            (detail, 35, "#ffe4f7", 12.8),
        ]:
            text(
                l.bx + 19 * l.b,
                l.by + offset * l.b,
                value,
                color,
                size,
                159,
                l.b,
                "speech",
                True,
            )
    x, y, s = l.gx, l.gy, l.g
    picture(face, x, y, s, "dial")
    text(
        x + 46 * s,
        y + 42 * s,
        eta,
        "#fff8cb" if urgent else "#fff2fe",
        17 if len(eta) <= 5 else 14.5,
        52,
        s,
        "time",
    )
    return picture, text
