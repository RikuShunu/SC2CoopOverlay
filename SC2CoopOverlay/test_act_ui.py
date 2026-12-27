"""真实 Tk 测试，无外部录像、进程或网络。"""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import tkinter as tk
import traceback

import act_demo
import act_graph
import act_model
import act_live
import act_store
import act_strip
import engine
import live
import main


def strip_checks(point):
    # 底色透明时仍保留「无损」及其他行的皇冠，零战损本身不排名。
    left=replace(point.pair[0],killed=12000,raw=0,free=0,buildings=0,
                 replacement=None,uncertain=False,stops=None,burst=8000)
    point=replace(point,pair=(left,replace(left,killed=900,raw=50,burst=500)))
    for width in (225,256,371):
        def px(n):
            return round(n*width/act_strip.W)
        for bg in (0,45,100):
            image=act_strip.render(width,point,background=bg)
            assert image.getpixel((px(100),px(75)))[3]==round(bg*255/100)
            def gold(y):
                box=tuple(map(px,(73,y-7,91,y+7)))
                return sum(r>190 and g>170 and b<145 and a>190
                           for r,g,b,a in image.crop(box).getdata())
            assert not gold(36) and gold(60)>15 and gold(84)>15
            orange=image.crop(tuple(map(px,(23,27,61,45))))
            assert sum(r>155 and 75<g<185 and b<150 and a>185
                       for r,g,b,a in orange.getdata())>50

    # 计分矿、气分项各小于一千万，最宽的倍数也需完整显示。
    large=replace(left,killed=19_999_998,raw=1)
    small=replace(left,killed=900,raw=50)
    for pair in ((large,small),(small,large)):
        boxes=[]
        draw=act_strip.ImageDraw.ImageDraw
        original=draw.text
        def record(d,xy,text,**kwargs):
            if text in ("19999998.00×","19,999,998"):
                boxes.append(d.textbbox(xy,text,font=kwargs["font"],anchor=kwargs["anchor"],
                                        stroke_width=kwargs["stroke_width"]))
            return original(d,xy,text,**kwargs)
        act_strip.render.cache_clear()
        with patch.object(draw,"text",record), patch.object(act_strip,"crown",wraps=act_strip.crown) as crowns:
            act_strip.render(225,replace(point,pair=pair))
        assert len(boxes)==2
        for box,call in zip(boxes,crowns.call_args_list[::2]):
            x,_,s=call.args
            assert box[2]<x-7*s or box[0]>x+7*s,(box,call)


def review_sizes(w,base,cids):
    # 720p 小屏、100% 和 150% 三种布局。两侧分别领先，含德哈卡和汉的站位。
    left=replace(base.points[-1].pair[0],killed=19_999_998,raw=1,free=0,
                 replacement=None,buildings=0,uncertain=False)
    pair=(left,replace(left,killed=left.killed-1))
    roles=[(cid,j%4) for j,cid in enumerate(cids)]+[("Horner",0)]
    for scale in (616/698,1,1.5):
        with patch.object(w,"k",scale):
            for j,role in enumerate(roles):
                players=(role,roles[(j+1)%len(roles)])
                point=replace(base.points[-1],pair=pair if j%2 else pair[::-1])
                w.section=0
                w.load(act_store.Review(replace(base,players=players,points=(point,))))
                assert w.who(0)[0]==w.app.data.commander_by_id[role[0]]["zh"]
                assert len(w.pics)==2
                def boxes(kind):
                    return [w.c.bbox(n) for n in w.c.find_all() if w.c.type(n)==kind]
                me,ally=boxes("image")
                assert me[0]>=0 and me[2]<=w.px(154) and ally[0]>=w.px(648) and ally[2]<=w.px(820)
                assert me[1]==ally[1]==w.px(48)
                crowns=[r for r in boxes("polygon") if w.px(192)<=r[1]<w.px(396)]
                assert len(crowns)>=2
                for x,y,r,b in boxes("text"):
                    if w.px(192)<=y<w.px(396):
                        assert 0<=x<r<=w.px(820)
                        assert all(r<l or x>u or b<t or y>v for l,t,u,v in crowns)
                w._tab(1)
                portrait,=boxes("image")
                assert portrait[0]>=0 and portrait[2]<=w.px(130) and portrait[1]==w.px(48)
    w.section=0


def background_checks(a,p,update):
    a.page(6)
    update()
    session=p.session
    points=tuple(session.points)
    assert points and p.capture.is_set()
    default=engine.DEFAULTS["act_background"]
    with patch.object(a,"_save_settings") as save,patch.object(p.jobs,"configure") as jobs:
        for n in (0,45,100):
            p.bg_scale.set(n)
            update()
            assert a.cfg["act_background"]==n and p.bg_value.cget("text")==f"{n}%"
            assert p.session is session and tuple(p.session.points)==points
            assert p.capture.is_set() and not a.cfg["act_replays"] and not p.jobs.enabled
        p.bg_reset.invoke()
        update()
        assert a.cfg["act_background"]==default
        jobs.assert_not_called()
        a.root.after(420,a.root.quit)
        a.root.mainloop()
        save.assert_called_once_with()


def run(folder):
    a=main.create(["--test"])
    errors=[]
    a.root.report_callback_exception=lambda *e: errors.append(traceback.format_exception(*e))
    def update():
        a.root.update_idletasks()
        a.root.update()
    try:
        a.page(6)
        update()
        p=a._act
        assert len(a.tabs)==7 and a.tabs[6].cget("text")=="ACT"
        assert not p.capture.is_set() and not p.jobs.enabled and not p.jobs.tasks
        assert p.toggles["act_replays"].cget("state")=="disabled"
        assert not Path(p.jobs.store.path).exists()
        assert p.clear_button.cget("state")=="disabled"
        p.show(act_demo.sample())
        update()
        w=p.window
        def click(x,y):
            w.c.event_generate("<Button-1>",x=w.px(x),y=w.px(y))
            w.c.event_generate("<ButtonRelease-1>",x=w.px(x),y=w.px(y))
            update()
        def labels():
            return [w.c.itemcget(i,"text") for i in w.c.find_all() if w.c.type(i)=="text"]
        assert "本局复盘" in labels() and "历史数据" in labels()
        assert "其中建筑损失" in labels()
        assert "单分钟爆发" in labels() and "主力拦截" in labels()
        click(400,256)
        assert w.metric() == act_model.BURST and all(j is not None for j in w.peak_indices)
        click(400,643)
        assert w.index==w.peak_indices[0]
        click(555,643)
        assert w.index==w.peak_indices[1]
        click(752,643)
        assert w.sec==1440
        click(400,281)
        assert w.metric().key=="loss" and any("已抵扣" in k for k in labels())
        w.c.event_generate("<Button-1>",x=w.px(71),y=w.px(600))
        w.c.event_generate("<B1-Motion>",x=w.px(429),y=w.px(600))
        w.c.event_generate("<ButtonRelease-1>",x=w.px(429),y=w.px(600))
        update()
        assert w.sec==720 and not w.drag
        click(115,168)
        assert w.sub==1 and "采矿速率" in labels() and w.sec==720
        click(753,22)
        assert w.section==1 and w.sec==720
        for label in ("本局本人","本人中位","匹配队友中位"):
            assert label in labels()
        assert not w.input.winfo_ismapped()
        click(792,610)
        assert w.sec==1440
        click(627,21)
        assert w.sub==1 and w.sec==1440
        click(53,171)
        assert w.sub==0 and w.metric().key=="loss"
        # 实际加载全部人物头像，两侧轮换，覆盖霍纳与汉两种站位和主副界面。
        base=w.match
        all_ids=list(a.data.commander_by_id)
        assert len(all_ids)==18
        strip_checks(base.points[-1])
        review_sizes(w,base,all_ids)
        for pindex in (1,2,3):
            w.load(act_store.Review(replace(base,players=(("Horner",pindex),("Fenix",3)))))
        # 模拟导入完成，只有已在看的录像允许刷新，保持光标时刻与未提交备注。
        local=replace(base,source=act_model.REPLAY,key="example",owner="one",partner="two")
        view=act_store.Review(local,note="原备注",meetings=2)
        w.load(view)
        click(740,21)
        assert w.input.winfo_ismapped()
        w.seek_index(22)
        w.input.insert("end","修改")
        p._event("browse","refreshed",view)
        assert w.index==22 and w.input.get()=="原备注修改"
        w.close()
        p._event("import","imported",(3,1,5,""))
        assert not p.window and not p.jobs.tasks
        p.toggle("act_live")
        assert p.capture.is_set()
        a.api_status="已连接"
        a._start_game(engine.GameSnapshot(270,"湮灭快车"))
        update()
        pair=base.points[27].pair
        def feed(t):
            frame=live.Frame(t,None,cid="Mengsk",prestige=1,ally="Horner",ally_p=2,slot=0,
                             lines={},act=act_live.Raw(pair,(b"one",b"two"),()))
            a.apply_live(a._sync_token,frame)
            p.tick()
            update()
        feed(270)
        assert p.session.snapshot().points[-1].t==270
        assert len(act_model.LIVE_ROWS)==3 and not p.strip.failed
        background_checks(a,p,update)
        p.toggle("act_live")
        assert not p.session.points and not p.capture.is_set()
        p.toggle("act_summary")
        assert p.capture.is_set()
        a._apply_snapshot(engine.GameSnapshot(300,"湮灭快车"))
        feed(300)
        a._end_game()
        update()
        assert p.window and p.window.match.source==act_model.LIVE and p.window.match.end==300
        w=p.window
        assert "主力拦截" not in labels() and "单分钟爆发" in labels()
        a._start_game(engine.GameSnapshot(300,"湮灭快车"))
        assert not p.window and not p.session.points
        p.toggle("act_summary")
        p.toggle("act_live")
        feed(300)
        a._end_game()
        assert not p.window and p.latest and not p.jobs.tasks
        p.open_latest()
        assert p.window and p.window.match.source==act_model.LIVE
        p.window.close()
        assert not p.jobs.store.path.exists()
        # 演示预览不能把滑块留在演示值，或在退出演示后补写一次设置。
        default=a.cfg["act_background"]
        a.enter_demo()
        if a.collapsed:
            a._toggle_collapsed()
        a.page(6)
        update()
        p.bg_scale.set(100)
        update()
        assert a.cfg["act_background"]==100 and p._save_background is None
        a.toggle_demo()
        update()
        assert p.bg_scale.get()==a.cfg["act_background"]==default
        assert p.bg_value.cget("text")==f"{default}%"
        assert not errors, errors
        print("七标签、时间轴、三列历史、18 人三种布局、底色与皇冠、演示恢复和两局切换通过")
    finally:
        a.shutdown()


if __name__=="__main__":
    with TemporaryDirectory()as d, patch.object(engine,"STATE",Path(d)):
        run(Path(d))
