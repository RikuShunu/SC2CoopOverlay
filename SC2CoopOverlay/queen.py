"""凯瑞甘挂件。量谱底图在 data/queen，时间和等级在 Tk 中更新。"""

from dial import paint as paint_ring, steps as ring_steps
from functools import lru_cache

from PIL import Image, ImageDraw

from bridge import fit_actor, reaction
from engine import DATA
from petview import REACTIONS
from swarm_panel import draw, hit, rect, tracks


@lru_cache(maxsize=12)
def panel(name):
    with Image.open(DATA / "queen" / (name + ".png")) as fp:
        return fp.convert("RGBA")


def artwork(canvas, state, side):
    if state in REACTIONS["Kerrigan"]:
        return reaction(canvas, "Kerrigan", state, side)
    # 原稿首段透明间隔在 x=610，按三等份取会带到第二格发梢。
    with Image.open(DATA / "crew" / "kerrigan.png") as src:
        art = src.crop((0, 0, 610, src.height)).convert("RGBA")
    return fit_actor(canvas, art, side, 1.236)


def click(app, ev):
    if (
        not app.in_game
        or not app.collapsed
        or app.locked
        or app._current_commander()["id"] != "Kerrigan"
    ):
        return False
    l = app.pet_layout()
    index, _ = hit(
        (ev.x - l.gx) / l.g,
        (ev.y - l.gy) / l.g,
        len(app._bars),
        True,
        app._current_prestige_index() == 1,
    )
    key = {-2: "worm", -3: "aura", -4: "wave"}.get(index)
    if not key:
        return False
    app.cast(key)
    return True


def dial(a, mode, sec, active, hidden):
    face = panel("nest-" + mode).copy()
    pen = ImageDraw.Draw(face)
    glow = {"red": "#ff6258", "gold": "#ffbf68", "cyan": "#f489ea"}[mode]

    steps = ring_steps(sec, active)
    paint_ring(face, rect(14, 10, 78, 74), steps, glow, 15, unlit="#653656")
    paint_ring(face, rect(15, 11, 77, 73), steps, "#ffefd7", 5, end=-80)
    tracks(a, pen, hidden, "Kerrigan", "#b54ab9", "#f4a1f0", glow)
    return face


def rail(view):
    triple = view.worm is not None
    base = panel("three" if triple else "pair").copy()
    pen = ImageDraw.Draw(base)
    if triple:
        base.alpha_composite(panel("worm"), rect(4, 3))
    for spell, cx in zip((view.aura, view.wave), (92, 149) if triple else (34, 121)):
        icon = panel(spell.key)
        if spell.lo > 0:
            icon = icon.point(lambda v: v * 0.66 if v > 0 else 0)
        base.alpha_composite(icon, rect(cx - 12, 3))
        ticks = min(1, max(0, 1 - spell.hi / spell.cd))
        col = "#83ffdd" if spell.key == "aura" else "#9cbcff"
        if spell.label == "?":
            col = "#b094b6"
        if ticks:
            pen.arc(
                rect(cx - 13, 2, cx + 13, 28), -90, -90 + ticks * 360, fill=col, width=7
            )
        if spell.key == "aura" and view.p == 3:
            for jump in (-1, 3):
                x = cx + 8 + jump
                pen.polygon(
                    rect(x, 19, x + 2.7, 23, x, 27, x - 2.7, 23),
                    fill="#ffdd88",
                    outline="#5b270b",
                )
        if spell.label == "✓":
            # Windows 各字体的勾形不一致，直接画在底图。
            x = cx + (29 if triple else 37)
            pen.line(
                rect(x - 5, 15, x - 1, 19, x + 6, 11), fill=col, width=12, joint="curve"
            )
    return base


def interface(a, l, speech, eta, sec, urgent, active, hidden, v):
    mode = "red" if urgent else "gold" if active else "cyan"
    picture, text = draw(
        a,
        l,
        speech,
        eta,
        urgent,
        dial(a, mode, sec, active, hidden),
        lambda theme: panel("whisper-" + theme),
    )
    x, y, s = l.gx, l.gy, l.g
    if v:
        picture(rail(v), x, y + round(85 * s), s, "bay")
        triple = v.worm is not None
        if triple:
            color = "#ffb0a0" if v.worm.split("/")[0] in ("0", "≈0") else "#fff0b4"
            text(x + 53 * s, y + 100 * s, v.worm, color, 13.5, 43, s, "readout")
        for spell, pos in zip((v.aura, v.wave), (121, 178) if triple else (71, 158)):
            if spell.label != "✓":
                col = "#ffd989" if spell.label == "?" or spell.hi <= 5 else "#eee5ff"
                text(
                    x + pos * s,
                    y + 100 * s,
                    spell.label,
                    col,
                    13.5,
                    30 if triple else 46,
                    s,
                    "readout",
                )
