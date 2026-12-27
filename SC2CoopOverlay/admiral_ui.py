"""斯托科夫的两排读数。每格的绘制和悬停都从同一份描述生成。"""

from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageDraw

import bridge
import hierarch
import stukov
from dial import paint, steps
from engine import DATA
from stukov import num, span
from swarm_panel import draw, rect

GREEN = "#baff86"
GOLD = "#ffd38d"
DIM = "#a79ab2"
WHITE = "#f5efff"
VIOLET = "#d7b1ff"


def artwork(canvas, pose, side):
    return bridge.reaction(canvas, "Stukov", pose, side)


@lru_cache(maxsize=32)
def art(key):
    with Image.open(DATA / "admiral" / (key + ".png")) as im:
        return im.convert("RGBA")


@lru_cache(maxsize=8)
def muted(key):
    im = art(key)
    dim = im.convert("L").point(lambda x: int(x * 0.68)).convert("RGBA")
    dim.putalpha(im.getchannel("A"))
    return dim


@dataclass(frozen=True)
class Tile:
    icon: str
    value: str
    title: str
    note: str
    color: str = WHITE
    lamps: str = ""
    dark: bool = False


def lights(s, i):
    return " · ".join(
        name + dict(zip("01~?", ("○", "✓", "◐", "?")))[state]
        for (_, name), state in zip(stukov.TECH[i], s.tech[i])
    )


def columns(p):
    return (3, 2) if p == 3 else (4, 3)


def rows(s):
    bases = f"地堡 {num(s.bunkers)} · 扎根 {num(s.root)}"
    bunker = Tile(
        "bunker", num(s.bunkers), bases, lights(s, 4), VIOLET, s.tech[4], s.bunkers == 0
    )
    if s.p == 3:
        b = s.budget()
        rate = span(b.rate)
        target = f"需 {span(b.need)} 座"
        if (
            b.need is not None
            and b.need[0] == b.need[1]
            and s.root is not None
            and s.root < b.need[0]
        ):
            target += f" · 差 {b.need[0] - s.root}"
        first = (
            Tile(
                "bunker",
                f"扎根 {num(s.root)}",
                bases,
                lights(s, 4),
                GREEN,
                s.tech[4],
                s.root == 0,
            ),
            Tile(
                "walk",
                f"移动 {num(s.walk)}",
                f"移动地堡 {num(s.walk)} 座",
                "同志，房地产开始进攻了。"
                if (s.walk or 0) >= 3
                else "重新扎根后再算产兵",
                VIOLET,
                dark=s.walk == 0,
            ),
            Tile(
                "marine",
                rate + "/分",
                "预计每分钟产兵 " + rate,
                "只算扎根 · 留一半推进",
                GREEN,
            ),
        )
        second = (
            Tile(
                "tank",
                f"{num(s.tanks)} 辆 · 建议 {span(b.support)}",
                f"坦克 {num(s.tanks)} · 架起 {num(s.sieged)}",
                lights(s, 1),
                GOLD,
                s.tech[1],
            ),
            Tile(
                "rally",
                target,
                f"按现有坦克 · {b.shortage(s.root)}",
                "不含平民 · 需就近补弹",
                GREEN
                if b.need and s.root is not None and s.root >= b.need[1]
                else GOLD,
            ),
        )
        return first, second

    first = tuple(
        Tile(
            icon,
            num(n),
            label + "　" + num(n),
            lights(s, i),
            GREEN if n else DIM,
            s.tech[i],
            n == 0,
        )
        for i, ((icon, label, _), n) in enumerate(zip(stukov.FLEET, s.mech))
    )
    if s.p == 1:
        auto = "—" if s.regen is None else ("10 秒/发" if s.regen else "未启动")
        second = (
            Tile(
                "tank",
                "架起 " + num(s.sieged),
                "架起 " + num(s.sieged) + " 辆",
                "含移动共 " + num(s.tanks) + " 辆",
                GOLD,
            ),
            Tile(
                "ammo",
                auto,
                "自行裂生 · 每辆坦克",
                "自动补弹 " + num(s.regen) + " 发/分",
                GREEN,
            ),
            Tile(
                "clip",
                "上限 " + num(s.magazine),
                "单车弹仓容量上限",
                "当前余弹待核对",
                VIOLET,
            ),
        )
    elif s.p == 2:
        second = (
            Tile(
                "banshee",
                "潜地 " + num(s.buried),
                "潜地女妖 " + num(s.buried) + " 架",
                "已计入女妖总数",
                VIOLET,
            ),
            Tile(
                "capacity",
                "上限 " + num(s.capacity),
                "全队运力上限 " + num(s.capacity),
                "每架 16 · 实载看游戏",
                GOLD,
            ),
            bunker,
        )
    else:
        second = (
            Tile(
                "colony",
                stukov.timer(s.spawn),
                "平民集结冷却",
                lights(s, 7),
                GOLD,
                s.tech[7],
            ),
            Tile("leap", "平民", "被感染的平民", lights(s, 5), GREEN, s.tech[5]),
            Tile("marine", "士兵", "士兵与陆战队员", lights(s, 6), VIOLET, s.tech[6]),
        )
    return first, second


def hit(l, x, y, n, p):
    if l.rows:
        left, top = hierarch.rail_origin(l)
        dx, dy = (x - left) / l.g, (y - top) / l.g
        if 0 <= dx < 306 and 0 <= dy < 50:
            j = int(dy // 25)
            widths = columns(p)
            return -2 - sum(widths[:j]) - int(dx * widths[j] / 306), True
    return bridge.hit((x - l.gx) / l.g, (y - l.gy) / l.g, n, False, False)


def present(app, view, speech, alerts, idx):
    state = stukov.visible(app, app._current_prestige_index())
    if not alerts and not view.urgent and not view.active and idx <= -2:
        cells = sum(rows(state), ())
        if -2 - idx < len(cells):
            tile = cells[-2 - idx]
            speech = ("cyan", tile.title, tile.note)
    return state, speech


def dial(a, view, hidden):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    if view.urgent:
        pen.ellipse(rect(20, 16, 72, 68), fill="#61192b")
    paint(
        base,
        rect(14, 10, 78, 74),
        steps(view.seconds, view.active),
        "#ff624b" if view.urgent else GOLD if view.active else GREEN,
        15,
        unlit="#423556",
    )
    if hidden:
        pen.polygon(rect(35, 56, 46, 50, 57, 56, 46, 62), fill=GOLD)
        pen.ellipse(rect(42, 52, 50, 60), fill="#361341")
        pen.ellipse(rect(44, 54, 48, 58), fill=GREEN)
    hierarch.tracks(
        a, base, pen, rect, "Stukov", ("#54485c", "#63bb8b", GREEN), icons=art
    )
    return base


def strip(cells):
    face = art("rail").copy()
    pen = ImageDraw.Draw(face)
    width = 306 / len(cells)
    labels = []
    for i, c in enumerate(cells):
        x = i * width
        if i:
            pen.line(rect(x, 4, x, 21), fill="#735679", width=4)
        face.alpha_composite((muted if c.dark else art)(c.icon), rect(x + 6, 2))
        end = x + width - 5
        for j, v in enumerate(reversed(c.lamps)):
            m = end - 5 - 10 * j
            r = rect(m - 3.5, 9, m + 3.5, 16)
            if v == "?":
                labels.append((m, "?", DIM, 11, 10, False))
                continue
            pen.ellipse(
                r,
                fill=GREEN if v == "1" else "#130f20",
                outline=WHITE if v == "1" else DIM,
                width=4,
            )
            if v == "~":
                pen.pieslice(r, 90, 270, fill=GOLD)
        space = end - 10 * len(c.lamps) - x - 28
        if len(cells) == 4:
            labels.append((x + 28 + space / 2, c.value, c.color, 15, space, False))
        else:
            labels.append((x + 29, c.value, c.color, 13, space, True))
    return face, labels


def interface(a, l, speech, eta, view, hidden, state):
    image, text = draw(a, l, speech, eta, view.urgent, dial(a, view, hidden), art)
    if state is None or not l.rows:
        return
    x, y = hierarch.rail_origin(l)
    s = l.g
    for j, cells in enumerate(rows(state)):
        face, labels = strip(cells)
        image(face, x, y + 25 * j * s, s, "fleet" if not j else "supply")
        for dx, value, col, size, width, cn in labels:
            # Tk 的文字边框左右各有 1 像素，最小缩放时别让它挤掉数字和问号。
            width += 2 / s
            if state.p == 3 and value.endswith("/分") and "~" in value and s < 0.75:
                # 保留完整产量范围。单位可悬停查看，末格再借右侧 3 个留白。
                value = value.removesuffix("/分")
                width += 3
            text(
                x + dx * s,
                y + (25 * j + 12) * s,
                value,
                col,
                size,
                width,
                s,
                "admiral",
                cn,
            )
