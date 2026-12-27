"""ACT 全图、拦截、匿名历史和读取许可。离线合成数据，不读取用户目录。"""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
import time

import act_graph
import act_live
import act_jobs
import act_model as am
import act_replay
from act_demo import sample
from act_store import Store
from act_wave_replay import Waves
from act_strip import placement
import engine
import overlay


def score(k, loss=100, uncertain=False):
    return am.Score(k,loss,200,100,40,600+k,140,15,uncertain=uncertain)


def mk(t, a=200, b=400, made=0, dead=0, counts=None):
    pair=score(a),score(b)
    return SimpleNamespace(cid="Raynor",ally="Swann",prestige=0,ally_p=1,slot=0,t=t,
                           lines={},hostile={"Marine":(counts or 0,0)},
                           act=act_live.Raw(pair,(b"own",b"partner"),((made,dead),)))


def observe():
    S=act_live.Session()
    events=[dict(t=120,wave=True), dict(t=200,wave=True)]
    def add(frame,name="湮灭快车"):
        return S.observe(frame,name,events)
    assert add(mk(90))
    assert not add(mk(90)) and not add(mk(60))
    alt=mk(100)
    alt.slot=None
    assert not add(alt)
    alt.slot=0
    alt.act=replace(alt.act,tags=(b"partner",b"own"))
    assert not add(alt)
    assert not add(mk(110,140,400))
    assert add(mk(120,500,400))
    assert add(mk(150,500,400,500,0,10))
    assert add(mk(180,650,750,500,500))
    # 全图歼敌保留清营，双方峰值可落在不同的 60 秒内。拦截仅由录像提供。
    latest=S.points[-1]
    assert (latest.pair[0].killed,latest.pair[1].killed)==(650,750)
    assert tuple(s.burst for s in latest.pair)==(300,350)
    assert am.BURST.lead(latest.pair)==1 and not S.snapshot().awards
    assert add(mk(210,1200,750,1000,1000))
    assert tuple(s.burst for s in S.points[-1].pair)==(700,350)
    assert add(mk(240,1600,1000,1000,1000),"天界封锁")
    assert not S.snapshot().awards and all(p.pair[0].stops is None for p in S.points)
    switched=act_live.Session()
    assert switched.observe(mk(90,0,0),"天界封锁",events) and switched.spawns
    assert switched.observe(mk(120,0,0),"亡者之夜",()) and not switched.spawns
    for k,(a,b) in enumerate(((220,0),(200,200),(0,345))):
        s=act_live.Session()
        assert s.observe(mk(90,0,0),"天界封锁",events)
        assert s.observe(mk(120,0,0),"天界封锁",events)
        assert s.observe(mk(150,a,b,a+b,a+b),"天界封锁",events)
        assert not s.snapshot().awards
        assert tuple(p.burst for p in s.points[-1].pair)==(a,b)
    # 回收使战损数值跳回，仍保留全图击杀，停止交换比排名。
    u=mk(270,1900,1000)
    u.act=replace(u.act,pair=(score(1900,20),score(1000)))
    assert add(u,"天界封锁")
    assert am.RATIO.lead(S.points[-1].pair) is None and am.KILLS.lead(S.points[-1].pair)==0


def wave_recheck():
    def event(k,i,side=3,name="Marine"):
        return dict(_eventid=k,m_unitTagIndex=i,m_unitTagRecycle=1,
                    m_unitTypeName=name.encode(),m_controlPlayerId=side,m_killerPlayerId=side)
    w=Waves("湮灭快车",(120,180,240,300),(1,0))
    w.observe(120*16,[event(1,1,3,"Thor"),event(1,2,4),event(1,3,4),event(1,8,6,"Carrier")])
    # 归属按价值。本机在二号位；队友击杀两只枪兵，额外的非波次航母不参与。
    w.observe(130*16,[event(2,1,2),event(2,2,1),event(2,3,1),event(2,8,1)])
    w.observe(180*16,[event(1,4,3,"Thor"),event(1,5,3)])
    w.observe(190*16,[event(2,4,None),event(2,5,1)])
    w.observe(240*16,[event(1,6),event(1,7)])
    w.observe(255*16,[event(2,6,1),event(2,7,2)])
    w.observe(300*16,[event(1,9),event(1,10)])
    w.observe(310*16,[event(2,9,1)])
    pts=[am.Point(t,(score(500),score(1600))) for t in range(90,360,10)]
    out,result=w.result(pts)
    assert result==((120,130,500,100),)
    assert out[4].pair[0].stops is None and out[5].pair[0].stops==1
    assert am.KILLS.lead(out[-1].pair)==1 and am.STOPS.lead(out[-1].pair)==0


def words():
    w=[0]*159
    w[0]=w[4]=20*4096
    w[1]=2300*4096
    for j,v in ((38,200),(43,150),(58,25),(63,10),(60,300),(65,100),(157,-20),(158,150)):
        w[j]=v
    buf=b"\0"*(2489+6)+act_live._VECTOR.pack(*w)
    row=act_live.vector(buf,0)
    assert row==tuple(w) and act_live.vector(buf[:-1],0) is None
    s=act_live._score(row,"Zagara",{},0,1)
    assert (s.killed,s.raw,s.buildings,s.army)==(350,35,400,None)
    assert am.RATIO.lead((s,score(60))) is None
    for p in range(4):
        risk=act_live._score(row,"Mengsk",{"TrooperMengskImproved":(1,0)},0,p)
        w2=list(row);w2[60]=w2[65]=0
        assert act_live._score(w2,"Mengsk",{"TrooperMengskImproved":(1,0)},0,p).uncertain==(p!=3)
        assert risk.uncertain
        assert act_live._score(w2,"Mengsk",{"MutaliskMengsk":(1,0)},0,p).uncertain
    assert am.RATIO.lead((score(600,0),score(700))) is None
    assert am.KILLS.lead((score(0),score(0))) is None
    w[0]+=1
    assert act_live.vector(b"\0"*2489+act_live._VECTOR.pack(*w),0) is None
    assert placement((-725,350,300,200),(-1280,0,0,620),250,98)==(-675,247)
    assert placement((0,0,100,100),(0,0,100,100),256,102) is None


def history(folder):
    S=Store(folder/"stat.sqlite3")
    key=S.salt()
    assert S.salt()==key
    me=("Mengsk",1)
    ally=("Horner",2)
    def match(n,players,score1,score2,owner="abc",peer="fixed",end=120):
        return am.Match("往日神庙",players,
                        tuple(am.Point(t,(score(score1+t),score(score2+t)))for t in (30,60,end)),
                        am.REPLAY,f"game{n}",n,owner,peer)
    now=match(9,(me,ally),150,200)
    # 队友中位只取以往玩蒙斯克 P1 的所有队友。重复遇到同一人，每局仍是一个样本。
    several=[match(1,(me,ally),50,5300), match(2,(ally,me),80,900,peer="a"),
        match(3,(ally,me),90,500,peer="b"),match(4,(ally,me),820,600,peer="b"),
        match(5,(me,ally),150,999),match(6,(me,ally),400,800,end=85),
        match(7,(me,ally),1200,2000,owner="other"),match(8,(ally,("Mengsk",0)),15,25),
        now,match(10,(me,ally),3000,4000)]
    for row in several:
        assert S.save(row)
    stop=Event();stop.set()
    assert not S.save(match(11,(me,ally),50,90),stop)
    assert S.save(now) and len(S.known())==10
    assert len(S.note(now," 星区车友 "*60))==80
    S.note(now,"固定\n车友")
    info=S.review(now.key)
    assert info.current==now and info.older=="game8" and info.newer=="game10"
    assert info.peers==2 and info.meetings==5
    assert info.note=="固定 车友" and S.review("game7").note==""
    assert am.medians(info.mine,120,0)["killed"]==(220,2)
    assert am.medians(info.mine,60,0)["killed"]==(210,3)
    assert am.medians(info.allies,60,1)["killed"]==(660,3)
    assert am.medians(info.allies,119,1)["killed"]==(None,0)
    assert am.medians(info.allies,20,1)["killed"]==(None,0)
    S.note(now,"")
    assert not S.review(now.key).note
    assert S.review().current.when==10
    assert S.review(now.key,stop) is None
    S.clear()
    assert not S.known() and not S.review() and S.salt()!=key


def privacy(folder):
    S=act_jobs.Jobs(SimpleNamespace(),folder/"jobs")
    assert not S.browse() and not S.import_files()
    assert not S.store.path.exists() and not S.tasks
    assert act_jobs.root_for("relative") is None
    S.configure(True)
    msg=Event()
    def delayed(send,stop,*a):
        stop.wait(1)
        send("view","禁止投递")
        msg.set()
    assert S._start("browse",delayed)
    S.configure(False)
    assert msg.wait(3) and not list(S.drain())
    fake=folder/"fake.SC2Replay";fake.write_bytes(b"short")
    assert len(act_jobs.candidates(folder,True,Event()))==1
    assert not act_jobs.candidates(folder,True,Event(),time.time()+40)
    other=folder/"x.txt";other.write_bytes(b"no")
    try:
        act_replay._read(other)
        raise AssertionError()
    except act_replay.Skip:pass
    assert not act_replay.aligned(SimpleNamespace(points=()),sample().current)
    game=sample().current
    assert act_replay.aligned(SimpleNamespace(points=game.points[3:13]),game)
    assert not act_replay.aligned(SimpleNamespace(points=[game.points[3]]),game)
    assert not act_replay.aligned(SimpleNamespace(points=[am.Point(p.t,p.pair[::-1])for p in game.points[3:13]]),game)
    old=folder/"act-preview"/"sample.json";new=folder/"public"/"sample.json"
    old.parent.mkdir();new.parent.mkdir()
    old.write_text(json.dumps({"pet_zoom":135,"act_replays":True,"act_live":True,"act_summary":True,
                              "act_folder":"private","local_handle":"private"}),encoding="utf-8")
    with patch.object(overlay.config,"config_path",return_value=new):
        cfg=overlay.checked_config()
        assert cfg["pet_zoom"] == 135 and not new.exists()
        assert not any(cfg[k] for k in ("act_replays","act_live","act_summary","act_folder","local_handle"))
        for val in (1,"true","false",{},[],True,False):
            new.write_text(json.dumps({"act_replays":val}),encoding="utf-8")
            assert overlay.checked_config()["act_replays"] is (val is True)


if __name__=="__main__":
    observe()
    wave_recheck()
    words()
    with TemporaryDirectory()as d:
        history(Path(d))
        privacy(Path(d))
    m=sample().current
    assert all(a.pair[0].killed<=b.pair[0].killed for a,b in zip(m.points,m.points[1:]))
    assert act_graph.closest(m.points,0)==0 and act_graph.closest(m.points,2500)==len(m.points)-1
    print("ACT 核心、归属、局内不确定性、隔离存储、历史中位和授权撤销通过")
