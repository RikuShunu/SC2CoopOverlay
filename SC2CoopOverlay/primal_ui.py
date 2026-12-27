"""原始虫群挂件。所有坐标按仪表尺寸计算，独立于立绘和气泡的缩放。"""

from functools import lru_cache

from PIL import Image, ImageDraw

import bridge
import swarm_panel
from dial import paint, steps
from engine import DATA
from swarm_panel import rect

GREEN = "#c6ff89"
VIOLET = "#dfbcff"


@lru_cache(maxsize=10)
def art(name):
    with Image.open(DATA / "primal" / (name + ".png")) as im:
        return im.convert("RGBA")


@lru_cache(maxsize=14)
def actor(name):
    with Image.open(DATA / "crew" / ("dehaka-" + name + ".png")) as im:
        return im.convert("RGBA")


def artwork(canvas, state, side):
    return bridge.fit_actor(canvas, actor(state), side, 1.236)


def hit(l, x, y, n, p, running):
    x, y = (x - l.gx) / l.g, (y - l.gy) / l.g
    if running and 85 <= y < 115 and 3 <= x < 193:
        if p == 2:
            return -2 - int((x - 3) // 64), False
        if p == 3:
            return (-3 if x < 98 else -4), False
        return -2, False
    return swarm_panel.hit(x, y, n, False, False)


def click(a, e, undo=False):
    if (
        not a.collapsed
        or a.locked
        or not a.in_game
        or a._current_commander()["id"] != "Dehaka"
        or a._current_prestige_index() != 2
    ):
        return False
    idx, _ = hit(a.pet_layout(), e.x, e.y, 0, 2, True)
    if idx not in (-2, -3, -4):
        return False
    if a._primal.pack.mark(-idx - 2, a.game_time, undo):
        a.changed()
    return True


def pair(heroes, pose):
    if pose != "normal":
        return pose, "twin-" + pose
    left, right = heroes
    if left.stage is None or right.stage is None or left.scale == right.scale:
        return "normal", "twin"
    return (
        ("left-full", "right") if left.scale > right.scale else ("left", "right-full")
    )


def draw_actors(a, l, state):
    c = a.pet
    pose = a._face
    if state.p != 3:
        if pose == "normal":
            pose = {1: "feed", 2: "oust"}.get(state.p, pose)
        src = actor(pose)
        width = min(l.avatar - 2, round(l.avatar * 1.236 * src.width / src.height))
        image = bridge.texture(c, src, width, fixed="primal_left")
        c.create_image(l.ax, l.ay, image=image, tags="avatar")
        return
    heroes = state.heroes
    poses = pair(heroes, pose) if heroes else ("normal", "twin")
    pics = [actor(key) for key in poses]
    # 同一地面、同一缩放系数。只在双满级时收紧占宽，不把较小的一方拉伸。
    w = l.avatar
    heights = [0.84 * w * h.scale for h in heroes] if heroes else [0.66 * w] * 2
    gap = max(1, round(w * 0.025))
    widths = [h * im.width / im.height for h, im in zip(heights, pics)]
    fit = min(1, (w - gap - 2) / sum(widths))
    images = [
        bridge.texture(c, im, int(size * fit), fixed="primal_" + side)
        for im, size, side in zip(pics, widths, ("left", "right"))
    ]
    x = l.ax - (images[0].width() + images[1].width() + gap) // 2
    y = l.ay + round(max(i.height() for i in images) / 2)
    for i, image in enumerate(images):
        c.create_image(
            x,
            y,
            anchor="sw",
            image=image,
            tags=("avatar", "dehaka" if i == 0 else "zweihaka"),
        )
        x += image.width() + gap


def dial(a, view, hidden):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    tint = "#ff664b" if view.urgent else "#ffce69" if view.active else GREEN
    if view.urgent:
        pen.ellipse(rect(20, 16, 72, 68), fill="#671b28")
    paint(
        base,
        rect(14, 10, 78, 74),
        steps(view.seconds, view.active),
        tint,
        16,
        unlit="#294943",
    )
    swarm_panel.tracks(a, pen, hidden, "Dehaka", "#439753", "#beff89", tint)
    return base


def rail(state):
    src = art("rail" + str(min(2, max(0, state.p - 1)))).copy()
    pen = ImageDraw.Draw(src)
    for j, h in enumerate(state.heroes):
        color = (GREEN, VIOLET)[j]
        for i in range(3):
            x = 15 + 10 * i + 97 * j
            filled = h.stage is not None and h.stage > i
            pen.polygon(
                rect(x, 22, x + 2, 13, x + 10, 8, x + 7, 18),
                fill=color if filled else "#273c42",
                outline=color if h.stage else "#71868f",
                width=4,
            )
    for j, row in enumerate(state.rows):
        x = 58 + j * 64
        color = {True: "#8bff95", False: "#ff9c56", None: "#768688"}[row.catch]
        pen.ellipse(rect(x - 3, 13, x + 3, 19), fill=color, outline="#101917", width=3)
        if row.catch is True:
            pen.ellipse(rect(x - 1, 14, x + 0.6, 15.6), fill="#ffffff")
    return src


def interface(a, l, speech, eta, view, hidden, state):
    draw_actors(a, l, state)
    picture, text = swarm_panel.draw(
        a,
        l,
        speech,
        eta,
        view.urgent,
        dial(a, view, hidden),
        lambda theme: art("speech-" + theme),
    )
    if not state.running:
        return
    s = l.g
    x, y = l.gx, l.gy + round(84 * s)
    picture(rail(state), x, y, s, "primal")

    def label(pos, value, color, width, cn=True, size=12):
        text(x + pos * s, y + 16 * s, value, color, size, width, s, "primal", cn)

    for j, h in enumerate(state.heroes):
        label(66 + j * 97, h.label, (GREEN, VIOLET)[j], 43, False, 14)
    for j, row in enumerate(state.rows):
        label(
            26 + j * 64,
            row.text,
            "#fff2c6" if row.seconds is not None else "#bbcec9",
            28,
            size=11.5,
        )
    if state.p < 2:
        prey = state.target
        if prey:
            label(29, "候选", "#b9cec3", 26, size=11)
            label(58, prey.name, "#fff2c6", 72)
            label(130, prey.team or prey.benefit, GREEN, 57, size=11.5)
        else:
            label(30, "吞食候选", "#cfe4d3", 82)
            label(154, "—", "#a4b8ae", 60, False, 16)
