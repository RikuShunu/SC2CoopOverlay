"""单分钟爆发独立口径检查。只用本地合成点和临时库。"""
from dataclasses import replace
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import zlib

from act_burst import MinutePeak, peak_index, series
from act_model import (BURST, HISTORY, KILLS, LIVE_ROWS, OVERVIEW, RATIO,
                       SNAPSHOT_ROWS, STOPS, Point, Score, medians)
from act_store import Store, REVISION


def point(t, a, b):
    return Point(t, tuple(Score(v, 100, 0, 0, 0, 0, 0, 0) for v in (a,b)))


def burst(pt):
    return tuple(s.burst for s in pt.pair)


def boundaries():
    assert LIVE_ROWS == (RATIO, KILLS, BURST)
    assert BURST.label == "单分钟爆发" and BURST in HISTORY
    assert STOPS in OVERVIEW and STOPS not in SNAPSHOT_ROWS and STOPS not in HISTORY
    # 首帧在游戏第 1 帧。非 30 秒边界的额外样本不参与窗口竞争。
    pts = [point(1/16,0,0), point(30,100,0), point(60,200,500),
           point(70,600,510), point(90,650,510), point(120,670,550),
           point(150,670,1020), point(180,670,1060), point(210,670,1060)]
    seq = list(series(pts))
    assert [burst(p) for p in seq] == [
        (None,None), (None,None), (200,500), (200,500), (550,510),
        (550,510), (550,510), (550,510), (550,510)]
    assert peak_index(seq,0)==4 and peak_index(seq,1)==4  # 后来追平不挪动
    assert BURST.lead(seq[0].pair) is None and BURST.show(None)=="—"
    assert BURST.lead(seq[2].pair)==1 and BURST.lead(seq[4].pair)==0
    assert not any(s.burst is not None for p in pts for s in p.pair)
    # 隔 10 秒看起来打了 1,900，但没有三个完整的 30 秒边界，不得提前授予峰值。
    later = list(series([point(t,v,0) for t,v in
                         ((30,0),(40,0),(60,1000),(90,1000),(100,1900),(120,1900))]))
    assert burst(later[-1]) == (1000,0)
    assert peak_index(later,0)==3 and peak_index(later,1) is None
    assert BURST.lead(later[-1].pair)==0
    assert BURST.lead(tuple(replace(s,burst=100) for s in later[-1].pair)) is None
    zeros = list(series([point(t,0,0) for t in (0,30,60)]))
    assert burst(zeros[-1]) == (0,0) and not BURST.lead(zeros[-1].pair)
    assert peak_index(zeros,0) is None


def gaps():
    p = MinutePeak()
    assert p.push(30,(3000,0))==(None,None)  # 中途开 ACT，首帧只是基线
    assert p.push(60,(5000,0))==(None,None)
    assert p.push(60,(8000,0))==(None,None)
    assert p.push(30,(9000,0))==(None,None)
    assert p.push(90,(5500,40))==(2500,40)
    assert p.push(150,(15500,1400))==(2500,40)  # 缺 120
    assert p.push(180,(15700,1450))==(2500,40)
    assert p.push(210,(16000,1700))==(2500,300)
    assert p.push(240,(0,0))==(2500,300)  # 回退不创造击杀
    assert p.push(270,(16300,1790))==(2500,300)
    assert p.push(300,(17250,1790))==(2500,300)
    assert p.push(330,(19600,1800))==(3300,300)
    assert MinutePeak().push(1/16,(0,0))==(None,None)


def cache():
    # 模拟测试版 2 的 15 项缓存，旧局进入新版不需重新导入。
    rows = []
    for t,a,b in ((30,50,100),(60,60,175),(90,1050,250),(120,1150,280)):
        rows.append([t,*[[k,100,0,0,0,0,0,0,0,0,0,False,None,0,None] for k in (a,b)]])
    payload=zlib.compress(json.dumps([rows,[]]).encode())
    with TemporaryDirectory() as tmp:
        st=Store(Path(tmp)/"local.sqlite3")
        with st.open() as db:
            db.execute("INSERT INTO matches VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       ("a",1,"测试地图","owner","peer","Stukov",3,"Dehaka",0,5,payload))
        m=st.review("a").current
        assert REVISION==5 and burst(m.points[-1])==(1090,150)
        assert medians([m],60,0)["burst"]==(None,0)
        assert medians([m],90,0)["burst"]==(1000,1)
        assert medians([m],120,1)["burst"]==(150,1)
        assert medians([m],121,0)["burst"]==(None,0)
        st.note(m,"好友")
        assert st.save(m)
        with st.open() as db:
            data=db.execute("SELECT series FROM matches").fetchone()[0]
        assert json.loads(zlib.decompress(data))==[rows,[]]
        assert st.review("a").note=="好友" and st.review("a").current==m


def randomized():
    rng=Random(287)
    for _ in range(90):
        a=b=0
        pts=[]
        for t in range(0,1801,10):
            a+=rng.randrange(9)*25
            b+=rng.randrange(10)*25
            if rng.random()>.12:
                pts.append(point(t,a,b))
        # 独立穷举所有完整窗口并逐时刻核对。双方互换后数值必须镜像。
        derived=list(series(pts))
        mirror=list(series(Point(p.t,p.pair[::-1]) for p in pts))
        grid={p.t:p.pair for p in pts if p.t%30==0}
        windows=[t for t in grid if t-30 in grid and t-60 in grid]
        for p,q in zip(derived,mirror):
            expected=tuple(max((grid[t][i].killed-grid[t-60][i].killed
                                for t in windows if t<=p.t),default=None) for i in (0,1))
            assert burst(p)==expected==burst(q)[::-1]


if __name__=="__main__":
    boundaries()
    gaps()
    cache()
    randomized()
    print("单分钟爆发已验证，覆盖首帧、滚动窗口、缺帧、回退、平局、旧版双向缓存和 90 条随机时间轴。")
