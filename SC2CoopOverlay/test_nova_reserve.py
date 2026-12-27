"""狮鹫号先看余额、近期支出和短锁，再看红点时刻。全用虚构快照。"""
from dataclasses import replace
from types import SimpleNamespace

import griffin
from nova import Sample
from nova_reserve import Reserve, checkpoint, adjust


def frame(at, stock, earned, spent, *, p=0, slot=0, **kw):
    row = Sample(p, stock, 1200, 30, 0, 0, 0, slot=slot, at=at, flow=(earned, spent))
    return replace(row, **kw)


def app(now, rv, *arrivals):
    raw = rv.previous
    return SimpleNamespace(
        game_time=now, in_game=True, demo=False, _nova=raw, _live_time=raw.at,
        _nova_reserve=rv, cfg={"lead_seconds":15}, task_inputs={}, skills={},
        _current_prestige_index=lambda:raw.p,
        active_schedule=lambda:{"events":[dict(t=t,wave=True) for t in arrivals]},
    )


def main():
    assert checkpoint(300,315) is None
    assert checkpoint(300,345) == 300 and checkpoint(300,346) == 330
    assert checkpoint(300,350,30) == 300
    assert checkpoint(300,270) is None
    rv = Reserve()
    one = frame(270,500,2000,1500)
    rv.observe(one)
    assert rv.forecast(one, 270, None, [25], 700, 0, 0).first is None
    assert rv.forecast(None, 270, 270, [25], 700, 0, 0).first is None
    single = griffin.visible(app(270,rv,300),0)
    assert single.result == "看余额" and single.reserve.first is None
    assert "不计后续支出" in single.hover(-2)[2]
    # 当前 200 矿，30 秒采 600；但近期每分钟还有 1800 的开销。
    new = frame(300,200,2600,2400)
    rv.observe(new)
    high = app(300,rv,330)
    plan = griffin.visible(high,0)
    a = plan.reserve
    assert (a.spending, a.reserve, a.first, a.ceiling, a.check) == (1800,100,0,800,300)
    assert plan.result == "约差700" and "花约1800" in plan.hover(-2)[2]
    assert "照常花差700矿" in a.bubble
    assert rv.prompt("a",300,a) and rv.prompt("a",304.99,a)
    assert not rv.prompt("a",305,a)
    assert not rv.prompt("a",306,a)
    assert rv.prompt("b",307,a)
    assert not rv.prompt("c",308,None)
    high.game_time = 316
    assert not griffin.visible(high,0).reserve.bubble
    high.game_time = 346
    assert griffin.visible(high,0).minerals is None
    rv.observe(new)
    assert len(rv.recent)==1
    # 单次大额支出不能永久带偏预估。收支回退、跳帧、换人、威望换错都重新采样。
    rv.observe(frame(330,750,3200,2450))
    rv.observe(frame(360,1300,3800,2500))
    assert rv.spending(rv.previous) == 100
    for row in [frame(390,1900,3000,2500),frame(460,2000,3600,3000),
                frame(490,1900,4200,3700,slot=1),frame(520,2000,4800,4200,p=2,slot=1)]:
        rv.observe(row)
        assert rv.spending(row) is None
    rv.observe(None)
    assert not rv.recent and not rv.previous

    # 已确认的空袭不能作为今后每半分钟都要发生的开销。手计和同刻快照只扣一次。
    rv.observe(frame(270,900,2100,1200))
    rv.observe(frame(300,800,2700,1900,strike=30,lift=5))
    x = app(300,rv,330,360)
    griffin.mark(x,"strike")
    griffin.mark(x,"lift")
    assert ("Nova",0,"lift") not in x.skills
    hit = griffin.visible(x,0)
    assert hit.reserve.spending == 0 and hit.reserve.first == 1400 and hit.reserve.second == 1300
    assert hit.result=="预计可炸" and "两波" in hit.next_action
    x.game_time = 305
    griffin.mark(x,"lift")
    assert griffin.visible(x,0).reserve.first == 1200
    # 只有另一项的短锁不会扣掉一笔不存在的空运。
    rv.observe(frame(330,1200,3300,2100,strike=0,lift=95))
    assert rv.spending(rv.previous) == 0
    y = app(330,rv,356,356)
    assert griffin.visible(y,0).result=="选一路炸"
    y.active_schedule=lambda:{"events":[dict(t=357,wave=True,window=True)]}
    assert not griffin.visible(y,0).due
    assert griffin.visible(app(330,rv,426),0).result=="待复核"
    z = rv.forecast(rv.previous,330,330,(27,),700,0,40)
    assert z.bubble and "冷却晚13秒" in z.bubble[-1]
    assert adjust("冷却中","还没转好",z,(27,),700,30,40)[0]=="冷却中"
    for p in range(4):
        rv = Reserve()
        rv.observe(frame(570,400,13000,12600,p=p))
        rv.observe(frame(600,600,13600,13000,p=p))
        g = griffin.visible(app(600,rv,630,670),p)
        assert g.reserve.first==800 and g.reserve.second==366
        assert g.result=="可炸一波"
        assert g.next_action == ("可空运转场" if p==2 else "第二波约差334矿")
    print("诺娃 · 4 威望 · 收支 / 同步 / 共享锁 / 手计 / 双波 / 提示时限通过")


if __name__ == "__main__":
    main()
