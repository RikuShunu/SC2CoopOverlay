"""先知的星盘。保留一个红点计时器，方位和血盾沿用通用数据。"""

from functools import lru_cache

from PIL import Image, ImageDraw
import bridge
import dial
import swarm_panel
from engine import DATA


@lru_cache(maxsize=13)
def art(key):
    folder = "crew" if key.startswith("zeratul-") else "prophet"
    with Image.open(DATA / folder / (key + ".png")) as image:
        return image.convert("RGBA")


def artwork(canvas, state, side):
    image = art("zeratul-" + state)
    return bridge.fit_actor(canvas, image, side, 1.13)


def hit(layout, x, y):
    x = (x - layout.gx) / layout.g
    y = (y - layout.gy) / layout.g
    return -1, (x - 98) ** 2 + (y - 42) ** 2 <= 42**2


@lru_cache(maxsize=5)
def _clock(segments, urgent, hidden):
    image = art("dial").copy()
    dial.paint(
        image,
        swarm_panel.rect(63, 7, 133, 77),
        segments,
        "#ff8073" if urgent else "#7affc9",
        16,
        unlit="#385069",
    )
    pen = ImageDraw.Draw(image)
    if urgent:
        pen.rounded_rectangle(
            swarm_panel.rect(72, 33, 124, 51), radius=21, fill="#752439"
        )
    if hidden:
        pen.polygon(swarm_panel.rect(88, 58, 98, 52, 108, 58, 98, 64), "#ffe586")
        pen.ellipse(swarm_panel.rect(94, 54, 102, 62), "#591630")
        pen.ellipse(swarm_panel.rect(97, 56, 99, 60), "#fffec4")
    else:
        pen.polygon(swarm_panel.rect(92, 55, 98, 58, 104, 55, 98, 62), "#95ffe4")
    return image


def interface(a, layout, speech, eta, view, hidden):
    clock = _clock(dial.steps(view.seconds, view.active), view.urgent, hidden)
    swarm_panel.draw(
        a, layout, speech, eta, view.urgent, clock, lambda theme: art("speech-" + theme)
    )
    a.pet.move("time", round(52 * layout.g), 0)
