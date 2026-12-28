"""只用发布版时间表测试独立雷达，包含计时边界和无坐标分支。"""
from types import SimpleNamespace

import engine
import radar_face as face
import radar_window
import wave_radar as radar


def check():
    data = engine.Tables()
    clear = SimpleNamespace(is_closed=lambda mapname, event: bool(event.get("closed")))
    m = "往日神庙-A"
    rows = data.schedules[m]["events"]

    def signals(t, lead=15, events=rows):
        return tuple((x.bearing, x.seconds) for x in radar.forecast(events, t, lead, m, clear))

    assert not signals(1396.99, 30)
    assert signals(1397) == (("左上", 15),)
    assert not signals(1397, 10)
    assert not signals(1400, 0)
    assert signals(1406.99) == (("左上", 6),)
    assert signals(1407) == (("左上", 5), ("右下", 15))
    assert signals(1411.99) == (("左上", 1), ("右下", 11))
    assert signals(1412) == (("右下", 10),)
    assert not signals(1422)
    assert not signals(float("nan"))
    assert not radar.bearings("空投·随机方位")
    assert not radar.bearings("攻基地 · 两处随机（估）")
    assert radar.bearings("左侧空投点") == (("左", False, True),)
    assert radar.bearings("左＋右") == (("左", False, False), ("右", False, False))
    assert all(c for _, c, _ in radar.bearings("左上或左下"))
    assert radar.bearings("攻基地 · 右上（估）") == (("右上", False, False),)
    event = {"wave": True, "t": 10, "label": "红点-右"}
    events = [dict(event, t=13), event, dict(event, t=9, closed=True), dict(event, wave=False, t=8)]
    assert signals(5, events=events) == (("右", 5),)
    assert signals(10, events=events) == (("右", 3),)
    assert not signals(13, events=events)
    assert not radar.landmarks("不存在的地图")
    assert radar.landmarks("往日神庙-B") == radar.landmarks(m)
    locks = radar.landmarks("天界封锁")
    assert len(locks) == 5 and locks[1][1] == 0 and locks[1][2] > 0
    assert locks[0][1] < 0 < locks[3][1] and locks[2][2] < 0 < locks[4][2]
    assert len(radar.landmarks("营救矿工")) == 9
    maps = set()
    counted = 0
    for title, schedule in data.schedules.items():
        for e in schedule["events"]:
            if not e.get("wave"):
                continue
            marks = radar.forecast([e], e["t"]-15, 15, title, clear)
            assert not radar.forecast([e], e["t"], 15, title, clear)
            assert all(k.seconds == 15 for k in marks)
            if not marks:
                continue
            counted += 1
            base = title.partition("-")[0]
            if base not in maps:
                maps.add(base)
                samples = [face.render(158, title, marks, phase) for phase in (1, 7)]
                assert all(pic.size == (158, 158) and pic.mode == "RGBA" and
                           pic.getpixel((0, 0))[3] == 0 for pic in samples)
                assert samples[0].tobytes() != samples[1].tobytes()
    # 两张图须用本局任务进度或路线证据才有方位，原始表不写死方向。
    for title, label in (("升格之链", "卫队＋左或右下"), ("死亡摇篮", "红点-左上（估）")):
        assert title not in maps
        marks = radar.forecast([{"t": 25, "wave": True, "label": label}],10,15,title,clear)
        assert marks and all(s.candidate for s in marks)
        image = face.render(158, title, marks, 1)
        assert image.mode == "RGBA" and image.getpixel((0,0))[3] == 0
        maps.add(title)
    assert maps == set(radar.LANDMARKS), maps
    assert len(maps) == 14
    # 负坐标副屏、贴边换侧、屏幕没有足够空间。
    assert radar.placement((-900, 50, 300, 200), (-1920, 0, 0, 1080), 180, 8) == (-1088, 60, 180)
    assert radar.placement((0, 0, 300, 170), (0, 0, 900, 500), 180, 8) == (308, 0, 180)
    assert radar.placement((0, 0, 300, 170), (0, 0, 300, 500), 180, 8) == (60, 178, 180)
    assert not radar.placement((0, 0, 300, 170), (0, 0, 301, 180), 180, 8)
    # 本用例无需打开新窗口。必须在获取坐标、创建原生资源之前拦下这些情形。
    flags = dict(collapsed=True, in_game=True, _closing=False, cfg={"wave_radar": True},
                 current_map=m, demo=False, api_status="已连接")
    satellite = radar_window.Satellite()
    for key, value in (("collapsed", False), ("in_game", False), ("_closing", True),
                       ("current_map", ""), ("cfg", {"wave_radar": False}), ("api_status", "无响应")):
        satellite.update(SimpleNamespace(**{**flags, key: value}))
        assert not satellite.failed and not satellite.hwnd
    satellite.close()
    print(len(maps), "maps,", counted, "directional entries / separate clocks / hide / placement OK")


if __name__ == "__main__":
    check()
