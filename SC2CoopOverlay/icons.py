"""为微缩机体栏画六枚简笔兵种徽标。运行此文件可重做两个托盘图标。"""

from PIL import Image, ImageDraw
from pathlib import Path


def unit(index, size):
    canvas = Image.new("RGBA", (192, 192))
    d = ImageDraw.Draw(canvas)
    white = "#fff9e1"
    gold = "#ffba57"
    ice = "#72ecff"
    dark = "#174371"
    light = "#b0ccef"

    def poly(col, *points, mirror=False):
        pairs = list(zip(points[::2], points[1::2]))
        for rev in range(2 if mirror else 1):
            d.polygon([((24 - x if rev else x) * 8, y * 8) for x, y in pairs], fill=col)

    def both(col, *pts):
        poly(col, *pts, mirror=True)

    if index == 0:  # 军团士兵，交叉腕刃和头冠
        both(ice, 1, 2, 7, 6, 18, 19, 16, 21, 4, 9)
        both(white, 1, 2, 7, 6, 17, 19, 5, 8)
        both(gold, 2, 17, 6, 17, 8, 20, 6, 23, 4, 20)
        poly(gold, 8, 6, 12, 0, 16, 6, 12, 11)
        poly(white, 11, 5, 12, 1, 13, 6, 12, 8)
    elif index == 1:  # 使徒，环刃
        d.arc((10, 10, 180, 180), 203, 510, fill=gold, width=28)
        d.arc((15, 15, 176, 176), 224, 374, fill=white, width=13)
        poly(ice, 3, 10, 14, 7, 17, 11, 10, 18, 11, 13)
        poly(white, 3, 10, 14, 7, 12, 11)
        poly(gold, 1, 15, 8, 18, 11, 23, 4, 21)
    elif index == 2:  # 不朽者，肩炮和四足底盘
        both(white, 3, 2, 7, 2, 7, 12, 2, 14)
        both(gold, 1, 9, 6, 7, 9, 14, 4, 17, 1, 22, 1, 15)
        both(light, 8, 14, 12, 11, 11, 18, 6, 22)
        poly(dark, 6, 9, 12, 5, 18, 9, 12, 18)
        poly(ice, 8, 10, 12, 6, 16, 10, 12, 15)
    elif index == 3:  # 巨像，高脚和横向热能枪
        both(gold, 10, 7, 5, 10, 1, 23, 1, 13, 6, 5)
        both(white, 10, 10, 7, 13, 6, 22, 10, 15)
        both(ice, 1, 2, 11, 4, 10, 7, 3, 6)
        poly(white, 8, 4, 12, 0, 16, 4, 12, 11)
        poly(gold, 10, 5, 12, 2, 14, 5, 12, 9)
    elif index == 4:  # 侦察机，后掠翼
        both(ice, 12, 5, 2, 13, 0, 20, 9, 16)
        both(white, 10, 9, 1, 15, 2, 12, 12, 5)
        poly(gold, 12, 0, 16, 13, 14, 20, 10, 20, 8, 13)
        poly(white, 12, 0, 13, 12, 10, 15)
        both(ice, 8, 18, 10, 18, 9, 24)
    else:  # 航母，侧视甲板与机库
        poly(gold, 0, 12, 6, 5, 19, 4, 24, 9, 14, 8, 7, 11)
        poly(white, 0, 12, 6, 5, 19, 4, 13, 7, 7, 8)
        poly(ice, 2, 13, 11, 10, 22, 10, 19, 13, 9, 15)
        poly(gold, 1, 15, 9, 17, 20, 14, 23, 17, 14, 20, 7, 19)
        poly(white, 1, 15, 9, 17, 17, 16, 10, 19)
        both(light, 5, 1, 8, 1, 7, 3, 4, 3)
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def tray_icons():
    for locked, name in enumerate(("assistant", "passthrough")):
        im = Image.new("RGBA", (128, 128))
        d = ImageDraw.Draw(im)
        tint = "#ffc059" if locked else "#56e8ff"
        d.ellipse((2, 2, 125, 125), fill="#0e223d", outline=tint, width=10)
        if locked:
            d.arc((41, 23, 87, 85), 175, 365, fill="white", width=12)
            d.rounded_rectangle((31, 54, 97, 96), 8, fill=tint)
            d.ellipse((56, 65, 72, 84), fill="#102541")
        else:
            d.polygon(
                [
                    (64, 16),
                    (82, 48),
                    (106, 64),
                    (82, 76),
                    (64, 110),
                    (46, 76),
                    (22, 64),
                    (46, 48),
                ],
                fill=tint,
            )
            d.polygon([(64, 31), (80, 64), (64, 92), (48, 64)], fill="white")
            d.polygon([(64, 49), (73, 64), (64, 78), (55, 64)], fill="#194073")
        im.save(
            Path(__file__).parent / "data" / (name + ".ico"),
            sizes=[(i, i) for i in (16, 20, 24, 32, 48, 64, 128)],
        )


if __name__ == "__main__":
    tray_icons()
