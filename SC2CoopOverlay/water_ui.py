"""大泵水枪。静态的蓝钢外壳、攻防水位、独立的游戏提醒和奥丁举牌。"""

from functools import lru_cache
from math import cos, radians, sin

from PIL import Image, ImageDraw

import bridge
import swarm_panel
import watergun
from engine import DATA
from swarm_panel import rect

GREEN, GOLD, DIM, ICE = "#74ffd1", "#ffcf77", "#aec1de", "#96edff"
# 小队只放铭牌，光标停留时显示国服昵称全称。颜色来自各自的兵种图标。
TAGS = {
    "泰凯斯": ("泰", "#88bfff"),
    "老油条": ("油", ICE),
    "天狼星": ("狼", GOLD),
    "弹头哥": ("弹", "#ffa1e3"),
    "布雷泽": ("火", "#ff996c"),
    "响尾蛇": ("蛇", "#b8ff90"),
    "尼卡拉中尉": ("医", GREEN),
    "纳克斯": ("纳", "#daaeff"),
    "维嘉": ("维", "#ffe392"),
}
Y = {"attack": 28, "defense": 56}


@lru_cache(maxsize=20)
def art(name):
    path = DATA / "pump" / (name + ".png")
    if name.startswith("tychus-"):
        path = DATA / "crew" / (name + ".png")
    with Image.open(path) as image:
        return image.convert("RGBA")


def artwork(c, state, side):
    im = art("tychus-" + state)
    width = min(side - 2, round((side - 2) * im.width / im.height))
    return bridge.texture(c, im, width, fixed="pump_actor")


def hit(l, x, y, bars, p, running):
    x, y = (x - l.gx) / l.g, (y - l.gy) / l.g
    if running and 2 <= x < 194:
        if 84 <= y < 116:
            return (-2 if x < 69 else -3 if x < 134 else -4), False
        if p == 2 and 116 <= y < 148:
            return (-5 if x < 70 else -6 - int((x - 70) // 25)), False
    over = 0 <= x < 194 and 0 <= y < 84
    if over and x >= 83:
        for i, bar in enumerate(bars):
            if abs(y - Y[bar[0]]) <= 14:
                return i, True
    return -1, over


def gauge(a, view, hidden, state):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    # 最后一分钟扫过彩弧。指针在数字窗上方，留出反隐标记的位置。
    if view.urgent:
        pen.rounded_rectangle(rect(19, 34, 73, 51), radius=18, fill="#782036")
    if view.wave:
        f = 1 if view.active else max(0, 1 - min(60, max(0, view.seconds)) / 60)
        angle = radians(-108 + 216 * f)

        def point(r, h=0):
            return (
                46 + r * sin(angle) + h * cos(angle),
                42 - r * cos(angle) + h * sin(angle),
            )

        tint = "#ff6546" if view.urgent else GOLD if view.active else ICE
        pen.polygon(
            rect(*point(34), *point(20, -2.2), *point(18, 0), *point(20, 2.2)),
            fill=tint,
        )
        pen.line(rect(*point(32), *point(21)), fill="#fff1be", width=4)
    if hidden:
        pen.polygon(rect(36, 60, 46, 54, 56, 60, 46, 66), fill="#ffe487")
        pen.ellipse(rect(42, 56, 50, 64), fill="#351937")
        pen.ellipse(rect(45, 57, 48, 60), fill="#fff6af")
    else:
        pen.polygon(rect(46, 54, 50, 60, 42, 60), fill=ICE)
        pen.ellipse(rect(42, 57, 50, 65), fill=ICE)
        pen.ellipse(rect(43, 59, 45, 61), fill="white")
    for i, (tid, lv, cap, frac, late) in enumerate(a._bars):
        cy = Y[tid]
        col, light = (
            ("#fe8738", "#ffe08e") if tid == "attack" else ("#1397dc", "#87fbff")
        )
        key = "Tychus:" + tid
        for j in range(min(cap, 5)):
            x = 108 + 13.8 * j
            if state.marks[i] == "?" and a.track_levels.get(key, 0) <= j < lv:
                pen.ellipse(rect(x + 4, cy - 2, x + 8, cy + 2), fill=GOLD)
                continue
            part = max(0, min(1, lv - 1 + frac - j))
            if not part:
                continue
            end = x + 12 * part
            pen.rectangle(rect(x, cy - 5, end, cy + 5), fill=col)
            pen.rectangle(rect(x, cy - 4, end, cy - 0.4), fill=light)
            if part > 0.3:
                pen.line(rect(x + 1, cy - 3, end - 1, cy - 3), fill="#fffcef", width=4)
        if state.marks[i]:
            y = cy + (-14 if tid == "attack" else 14)
            pen.rounded_rectangle(
                rect(127, y - 7, 159, y + 7),
                radius=22,
                fill="#9f3038" if late else "#144477",
                outline=GOLD,
                width=5,
            )
    return base


def _actor(a, l, state):
    c = a.pet
    s = l.avatar / 174
    pose = a._face
    if pose == "wave" and state.data.p == 3:
        pose = "tow"
    if state.joke == "storm":
        pose = "wave"
    sign = state.joke == "sign"
    pic = artwork(c, pose, round((149 if sign else 174) * s))
    c.create_image(
        l.ax - (27 * s if sign else 0),
        l.ay - (8 * s if sign else 0),
        image=pic,
        tags=("avatar", "pump_" + pose),
    )
    if not sign:
        return
    # 牌面用系统字，机甲的炮口顶住边框。立绘、牌、机甲按照同一个头像比例缩放。
    x, y = l.ax + 30 * s, l.ay + 12 * s
    plaque = bridge.texture(c, art("plaque"), round(111 * s), fixed="pump_sign")
    mini = bridge.texture(c, art("tychus-odin"), round(49 * s), fixed="pump_odin")
    c.create_image(x, y + 12 * s, image=mini, anchor="n", tags="odin_mini")
    c.create_image(x, y, image=plaque, tags="odin_sign")
    c.create_text(
        x,
        y,
        text=watergun.SIGN,
        font=("Microsoft YaHei UI", -max(3, round(13 * s)), "bold"),
        fill="#402034",
        tags="odin_sign_text",
    )


def _rail(canvas, state, picture, text, x, y, s):
    d = state.data
    picture(art("rail"), x, y, s, "pump_rail")
    can = state.available
    tint = GREEN if can else GOLD if can is False else DIM
    for icon, cx in (
        ("odin", 16),
        ("glass" if d.p == 3 else "button" if d.button else "off", 83),
        ("flight", 147),
    ):
        picture(art(icon), x + (cx - 11) * s, y + 5 * s, s, "pump_" + icon)
    text(
        x + 45 * s,
        y + 11.5 * s,
        watergun.clock(d.odin),
        GREEN if d.odin == 0 else ICE,
        14,
        42,
        s,
        "odin",
    )
    # 绿灯只表示预计有覆盖或可空投，灰色无明确出兵时间或数据不足。
    cx, cy, r = x + 45 * s, y + max(6.75, 25 * s), max(0.75, 2.4 * s)
    canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=tint, outline="", tags="match")
    if d.p == 3:
        text(
            x + 111 * s,
            y + 16 * s,
            watergun.clock(d.active),
            GREEN if state.covers else GOLD if d.active else DIM,
            14,
            38,
            s,
            "active",
        )
    else:
        value = {None: "?", False: "○", True: "✓"}[d.button]
        text(
            x + 100 * s,
            y + 16 * s,
            value,
            GREEN if d.button else DIM,
            16,
            32,
            s,
            "button",
            True,
        )
    text(
        x + 174 * s,
        y + 16 * s,
        state.flight,
        GREEN if d.ready else GOLD if d.ready == 0 and d.platforms else DIM,
        14,
        32,
        s,
        "flight",
    )
    if d.p != 2:
        return
    y += 32 * s
    picture(art("tags"), x, y, s, "dogtags")
    picture(art("wolf"), x + 6 * s, y + 6 * s, s, "wolf")
    value = f"+{state.boost}%" if state.boost is not None else "—"
    if s >= 0.65:
        text(x + 28 * s, y + 9 * s, "分散时", DIM, 9, 38, s, "condition", True)
    text(
        x + 45 * s,
        y + (21 if s >= 0.65 else 16) * s,
        value,
        GOLD,
        13,
        42,
        s,
        "potential",
    )
    for i in range(5):
        if d.heroes is not None and i < len(d.heroes):
            label, col = TAGS[d.heroes[i]]
        else:
            label, col = ("?" if d.heroes is None else "·"), DIM
        text(x + (75 + 25 * i) * s, y + 16 * s, label, col, 14, 23, s, "team", True)


def interface(a, l, speech, eta, view, hidden, state):
    _actor(a, l, state)
    picture, text = swarm_panel.draw(
        a,
        l,
        speech,
        eta,
        view.urgent,
        gauge(a, view, hidden, state),
        lambda theme: art("speech-" + theme),
    )
    x, y, s = l.gx, l.gy, l.g
    for i, mark in enumerate(state.marks):
        if not mark:
            continue
        tid = a._bars[i][0]
        ty = 14 if tid == "attack" else 70
        text(
            x + (137 if mark == "停" else 143) * s,
            y + ty * s,
            mark,
            "#fff8c8",
            12,
            30,
            s,
            "mark_" + tid,
            mark == "停",
        )
    if state.running:
        _rail(a.pet, state, picture, text, x, y + round(84 * s), s)
