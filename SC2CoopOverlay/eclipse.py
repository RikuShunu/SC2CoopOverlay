"""沃拉尊的月蚀量谱。两条技能栏共用绘制和鼠标命中的尺寸。"""

from functools import lru_cache
from dial import paint as paint_ring, steps as ring_steps
from PIL import Image, ImageDraw

import bridge
import hierarch
from engine import DATA
from swarm_panel import draw, rect
from spear import clock
from vorazun import PERIOD

MINT = "#83ffd1"
SUN = "#ffcf76"
WHITE = "#fff4fa"
DIM = "#af9fc3"
SLOTS = ((0, 81, 156, 231, 306), (0, 89, 196, 306))


def artwork(canvas, pose, side):
    return bridge.reaction(canvas, "Vorazun", pose, side)


@lru_cache(maxsize=16)
def art(key):
    with Image.open(DATA / "eclipse" / (key + ".png")) as im:
        return im.convert("RGBA")


def hit(l, x, y, n):
    left, top = hierarch.rail_origin(l)
    dx, dy = (x - left) / l.g, (y - top) / l.g
    if 0 <= dy < l.rows * 25 and 0 <= dx < 306:
        j = int(dy // 25)
        return -2 - 4 * j - next(
            i for i, end in enumerate(SLOTS[j][1:]) if dx < end
        ), True
    return bridge.hit((x - l.gx) / l.g, (y - l.gy) / l.g, n, False, False)


def click(app, event):
    if not app.in_game or app.locked or not app.collapsed:
        return False
    key = {-5: "guard", -6: "main"}.get(
        hit(app.pet_layout(), event.x, event.y, len(app._bars))[0]
    )
    if not key:
        return False
    app.cast(key)
    return True


def present(state, view, speech, alerts, idx):
    if not state or view.urgent:
        return speech
    if (
        idx <= -2
        and (
            not alerts
            or alerts[0]
            in (
                "时停落点召回卫队",
                "这波可留时间停止",
                "空军来袭？留25能量",
                "时停即将就绪",
            )
        )
    ):
        return state.hover(idx) or speech
    if alerts and alerts[0] == "空军来袭？留25能量":
        return "gold", "当心空军 · 留黑洞", "开黑洞要留25能量"
    if alerts and alerts[0] in ("时停落点召回卫队", "这波可留时间停止"):
        return (
            "gold",
            view.header,
            (
                "时停约返场 " + state.echoes + " 名"
                if state.p == 3 and state.reserve is not None
                else "这波可留时间停止"
            ),
        )
    return speech


def dial(a, view, hidden):
    base = art("dial").copy()
    pen = ImageDraw.Draw(base)
    n = ring_steps(view.seconds, view.active)
    tint = "#ff6266" if view.urgent else SUN if view.active else MINT
    if view.urgent:
        pen.ellipse(rect(22, 18, 70, 66), fill="#541634")
    paint_ring(base, rect(15, 11, 77, 73), n, tint, 14, unlit="#564171")
    paint_ring(base, rect(16.9, 12.9, 75.1, 71.1), n, "#fff3d4", 3)
    if hidden:
        pen.polygon(rect(36, 55, 46, 50, 56, 55, 46, 60), fill=SUN)
        pen.ellipse(rect(42, 51, 50, 59), fill="#190e28")
        pen.ellipse(rect(44, 53, 48, 57), fill=WHITE)
    hierarch.tracks(a, base, pen, rect, "Vorazun", ("#544166", "#06a785", "#81ffd7"))
    return base


@lru_cache(maxsize=1)
def _rail_base():
    plate = Image.new("RGBA", rect(306, 50))
    plate.alpha_composite(art("power"))
    plate.alpha_composite(art("fleet"), rect(0, 25))
    return plate


@lru_cache(maxsize=10)
def _icon(name):
    return art(name).resize((100, 100), Image.Resampling.LANCZOS)


def rails(state):
    plate = _rail_base().copy()
    pen = ImageDraw.Draw(plate)

    def icon(index, name, part=None, tint=MINT):
        row = 0 if index < 4 else 1
        x = SLOTS[row][index % 4] + 15
        y = 12.5 + 25 * row
        if part is not None and part > 0:
            pen.arc(
                rect(x - 11.4, y - 11.4, x + 11.4, y + 11.4),
                -90,
                -90 + 360 * min(1, part),
                fill=tint,
                width=7,
            )
        plate.alpha_composite(_icon(name), rect(x - 10, y - 10))

    icon(0, "energy", state.energy / state.maximum if state.maximum else None)
    for i, s in enumerate(state.skills):
        span = (30 if state.p == 1 else 60, 25 / 0.28125, PERIOD)[i]
        part = None if s.seconds is None else 1 - s.seconds / span
        icon(
            1 + i,
            s.key,
            part,
            SUN if s.reason == "冷" or (s.key == "hole" and state.air) else MINT,
        )
    icon(4, "main", None if state.stop is None else 1 - state.stop / state.period)
    if state.p == 1:
        r = state.recall
        icon(
            5,
            "recall",
            sum(r.ready) / sum(r.counts) if r and r.ready and sum(r.counts) else None,
        )
        icon(6, "hourglass", 1 - r.next_in / 240 if r and r.next_in else None, SUN)
    else:
        icon(5, "corsair", 1 if state.air else None, SUN)
        icon(
            6,
            "guard" if state.p == 3 else "hole",
            1 if state.p != 3 and state.air else None,
            SUN,
        )
        if state.p == 3:
            for i in range(min(9, state.batches)):
                x = 228 + i * 7
                pen.polygon(
                    rect(x, 45.5, x + 2.5, 43.7, x + 5, 45.5, x + 2.5, 47.3), fill=MINT
                )
    return plate


def interface(a, l, speech, eta, view, hidden, state):
    picture, text = draw(
        a,
        l,
        speech,
        eta,
        view.urgent,
        dial(a, view, hidden),
        lambda k: art("speech-" + k),
    )
    if not state:
        return
    x, y = hierarch.rail_origin(l)
    s = l.g
    picture(rails(state), round(x), round(y), s, "eclipse")

    def label(cx, cy, value, tint, size, w, tag):
        text(x + s * cx, y + s * cy, value, tint, size, w, s, tag)

    # 最小字号下两行至少需要 4 像素中心距，原间距足够时不移动。
    spread = max(0, (4 / s - (18 - 8.3)) / 2)
    label(
        51,
        8.3 - spread,
        str(state.energy) if state.energy is not None else "—",
        WHITE,
        13,
        40,
        "power",
    )
    label(51, 18 + spread, "+0.28" if s < 0.35 else "+0.28/s", MINT, 9, 44, "rate")
    for i, skill in enumerate(state.skills):
        cx = SLOTS[0][i + 1] + 48
        if skill.seconds is None:
            label(cx, 12.5, "—", DIM, 15, 40, "spell")
        elif not skill.seconds:
            # 可用时只画勾。格子按同一份能量单独计算。
            a.pet.create_line(
                round(x + (cx - 7) * s),
                round(y + 12 * s),
                round(x + (cx - 2) * s),
                round(y + 17 * s),
                round(x + (cx + 7) * s),
                round(y + 7 * s),
                fill=MINT,
                width=max(1, round(2.3 * s)),
                tags="spell_ok",
            )
        else:
            tint = SUN if skill.reason == "冷" else MINT
            label(cx, 12.5, clock(skill.seconds), tint, 13.6, 40, "spell")
    label(55, 37.5, state.ready, MINT if state.stop == 0 else WHITE, 14, 51, "stop")
    if state.p == 1:
        r = state.recall
        label(
            152,
            37.5,
            r.fraction if r else "—",
            MINT if r and r.ready else DIM,
            15,
            65,
            "recall",
        )
        wait = (
            f"+{r.batch} {clock(r.next_in)}"
            if r and r.next_in
            else "OK"
            if r and r.ready and sum(r.ready)
            else "—"
        )
        label(
            260,
            37.5,
            wait,
            SUN if r and r.next_in else MINT if wait == "OK" else DIM,
            13,
            72,
            "batch",
        )
    else:
        label(
            152,
            37.5,
            f"×{state.ships}" if state.ships is not None else "—",
            WHITE,
            15,
            56,
            "ships",
        )
        if state.p == 3:
            label(
                260,
                35.8 if state.batches else 37.5,
                state.echoes,
                MINT,
                15,
                64,
                "echoes",
            )
        else:
            label(
                260,
                37.5,
                (
                    "25"
                    if state.air
                    else f"×{state.energy // 25}"
                    if state.energy is not None
                    else "—"
                ),
                SUN if state.air else MINT,
                15,
                64,
                "reserve",
            )
