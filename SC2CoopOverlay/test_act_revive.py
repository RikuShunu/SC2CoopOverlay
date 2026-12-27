"""复活指令、恢复在场、计分、个人科技必须相互一致。"""
from dataclasses import replace
from act_model import Point, Score
from act_outlaws import Outlaws, DISCOUNT
from act_revive import verify, SLOTS
from test_act_loss import ledger, send, tech, ev, score

LINK = 3055
TAG = (100, 2)
UID = 6


def command(t, slot, uid=UID, link=LINK):
    return dict(_gameloop=t*16,_userid={"m_userId":uid},
                m_abil={"m_abilLink":link,"m_abilCmdIndex":slot},m_data={"None":None})


def alive(t, uid=UID, recycle=2):
    return dict(_gameloop=t*16,_userid={"m_userId":uid},
                m_delta={"m_addUnitTags":[(100 << 18) | recycle]})


def example(slot=3, *, bought=145, counted=True, empty=False):
    o = Outlaws(0)
    o.upgrade(DISCOUNT,1)
    o.upgrade("TychusFirebatPremiumPetroleum" if slot else "TychusACImplosionGrenades",1,970)
    o.death(SLOTS[slot],100*16,TAG,"enemy" if counted else "other")
    if bought:
        o.upgrade("TychusFirebatBlueFlameOil" if slot else "TychusACPiercingRounds",1,bought*16)
    o.settle((1000,200) if slot else (0,0),0,110*16)
    o.settle((0,0),0,150*16)
    if slot and not empty:
        o.settle((1000,200),0,160*16)
    return o


def run(o,*events):
    other = Score(0,0,0,0,0,0,0,0)
    me = replace(other,replacement=o.total)
    points = tuple(Point(t,(other,me)) for t in range(110,191,10))
    result = verify(o,1,points,events,UID,LINK,lambda:None)
    assert all(pt.pair[0]==other for pt in result)
    return [pt.pair[1] for pt in result]


def test():
    # 天狼星自爆。只有本人装备，复活和炮台均不增加数值。
    for trained in [False, True]:
        b=ledger("Tychus")
        send(b,0,tech(DISCOUNT),tech("TychusWarhoundFear"),ev(1,5,"TychusWarhound"))
        if trained:
            send(b,1,tech("TychusWarhoundDeathExplosion"))
        send(b,2,ev(2,5,killer=1))
        assert score(b,(1000,200)).units==(1500 if trained else 0)
    first, sight, second = command(106,3),alive(140),command(165,3)
    events = [first,sight,second]
    result = run(example(),*events)
    assert result[4].units == 750 and result[5].units == 2250 and result[5].uncertain
    assert run(example(bought=155),*events)[-1].units == 750
    assert run(example(bought=163),*events)[-1].units == 1500
    assert run(example(empty=True),*events)[-1].units == 750
    assert run(example(counted=False),first)[-1].units == 750
    # 没有敌杀的批量离场不能判为团灭。
    assert run(example(counted=False))[-1].units == 0
    for cmds in ([first,second], [first,alive(115),second], [first,alive(140,recycle=3),second],
                 [first,alive(141,uid=7),second], [first,sight,command(165,3,link=3056)],
                 [first,sight,command(165,3,uid=7)], [first,sight,command(165,2)],
                 [first,command(107,3),command(112,3)], [first,sight,command(191,3)]):
        assert run(example(),*cmds)[-1].units == 750
    dup=example()
    dup.unassigned.append((160*16,170*16))
    assert run(dup,*events)[-1].units==750
    same=example()
    same.death("TychusWarhound",100*16,(101,1))
    both=alive(140)
    both["m_delta"]["m_addUnitTags"].append((101 << 18)|1)
    assert run(same,first,command(108,2),both,second,command(166,2))[-1].units==750
    # 本体没有招募计分。只能用再次在场到按下复活之前都不变的个人装备。
    main=[command(106,0),sight,command(165,0)]
    result=run(example(0,bought=139),*main)
    assert result[5].units==750 and result[6].units==2250 and result[6].uncertain
    assert run(example(0,bought=148),*main)[-1].units==750
    print("个人装备、重选标签、复活连点、重复阵亡、不同用户、同段歧义通过")


if __name__ == "__main__":
    test()
