"""缓存和原版画法逐像素比对。测试不启动游戏、不保存配置。"""

import tkinter as tk
from unittest.mock import patch

from PIL import Image, ImageDraw
import bridge
import dial


def segments():
    assert [dial.steps(t, False) for t in (None, 100, 60, 59, 58, 57, 1, 0)] == [
        0,
        0,
        0,
        1,
        1,
        2,
        30,
        30,
    ]
    assert dial.steps(None, True) == 30
    # 五个仪表共九条圆弧，坐标与设计图一样使用五倍画布。
    lines = [
        ((14.35, 10.35, 77.65, 73.65), 19, -79.2, None),
        ((15, 11, 77, 73), 6, -79.2, None),
        ((14, 10, 78, 74), 15, -79, "#653656"),
        ((15, 11, 77, 73), 5, -80, None),
        ((17, 13, 75, 71), 16, -79, None),
        ((17.6, 13.6, 74.4, 70.4), 4, -79, None),
        ((26.6, 20.6, 87.4, 81.4), 14, -79, "#385986"),
        ((15, 11, 77, 73), 14, -79, "#564171"),
        ((16.9, 12.9, 75.1, 71.1), 3, -79, None),
    ]
    for bounds, width, end, off in lines:
        box = tuple(round(v * 5) for v in bounds)
        for n in range(31):
            source = Image.new("RGBA", (460, 420), (32, 12, 22, 128))
            expected = source.copy()
            pen = ImageDraw.Draw(expected)
            ink = "#ff6266" if n % 2 else "#83ffd1"
            for i in range(30 if off else n):
                pen.arc(
                    box,
                    12 * i - 89,
                    12 * i + end,
                    fill=ink if i < n else off,
                    width=width,
                )
            dial.paint(source, box, n, ink, width, unlit=off, end=end)
            assert source.tobytes() == expected.tobytes(), (box, n)
    print("9 arcs x 31 states equal in all RGBA channels")


def textures():
    root = tk.Tk()
    root.withdraw()
    try:
        c, other = tk.Canvas(root), tk.Canvas(root)
        red = Image.new("RGBA", (36, 23), "red")
        gold = Image.new("RGBA", (36, 23), "gold")
        one = bridge.texture(c, red, 22, fixed="speech")
        assert one is bridge.texture(c, red, 22, fixed="speech")
        assert one is not bridge.texture(other, red, 22, fixed="speech")
        assert one is not bridge.texture(c, gold, 22, fixed="speech")
        assert bridge.texture(c, gold, 28, fixed="speech").width() == 28
        assert len(c._fixed_art) == 1
        assert bridge.texture(c, gold, 28) is not bridge.texture(c, gold, 28)
    finally:
        root.destroy()
    print("fixed textures respect owner, art and width; dynamic images independent")


def clock():
    import main
    import eclipse
    from test_zhcn import choose

    app = main.create(["--test"])
    app.root.attributes("-alpha", 0)
    try:
        choose(app, "Vorazun", 3)
        app.enter_demo()
        with patch.object(eclipse, "interface", wraps=eclipse.interface) as draw:
            # 每秒即使请求两次，数字也必须跟上。刻度、文字和头像都没变时不重绘整幅。
            for second in range(1, 31):
                app.game_time = 1378.2 + second
                app.refresh_clock()
                before = draw.call_count
                app.refresh_clock()
                assert draw.call_count == before
                assert app.pet.itemcget("time", "text") == app._dial_text
            assert 0 < draw.call_count <= 30, draw.call_count
        assert app._face == "wave"
    finally:
        app.shutdown()
    print("30 game seconds / 60 refresh requests / no stale time or double draws")


if __name__ == "__main__":
    segments()
    textures()
    clock()
