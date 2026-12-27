"""五个分段表盘共用的刻度。只缓存几何形状，不存时间、颜色、指挥官或 Tk 对象。"""

from functools import lru_cache
from math import ceil
from PIL import Image, ImageDraw


def steps(seconds, active):
    if active:
        return 30
    return 0 if seconds is None else min(30, max(0, ceil((60 - seconds) / 2)))


def retime(canvas, previous, value):
    """分段表盘本身没变时只动数字。布局或字体变化、文字被截断时交回整幅绘制。"""
    items = canvas.find_withtag("time")
    if len(items) != 1 or canvas.type(items[0]) != "text":
        return False
    item = items[0]
    if canvas.itemcget(item, "text") != previous or len(previous) != len(value):
        return False
    canvas.itemconfigure(item, text=value)
    return True


@lru_cache(maxsize=12)
def _sectors(w, h, width, end):
    # 每个像素存刻度号 1..30，空白为 0。保留原设计的线宽和弧长。
    image = Image.new("L", (w + 1, h + 1))
    draw = ImageDraw.Draw(image)
    for i in range(30):
        draw.arc((0, 0, w, h), 12 * i - 89, 12 * i + end, fill=i + 1, width=width)
    return image


def paint(target, bounds, count, ink, width, *, unlit=None, end=-79):
    """在调用方自己的底图上着色。时间变化只做灰度查表，避免逐段重新绘弧。"""
    if not count and unlit is None:
        return
    x, y, right, bottom = bounds
    mask = _sectors(right - x, bottom - y, width, end)
    if unlit and count < 30:
        target.paste(unlit, (x, y), mask.point(lambda n: 255 if n > count else 0))
    if count:
        target.paste(ink, (x, y), mask.point(lambda n: 255 if 0 < n <= count else 0))
