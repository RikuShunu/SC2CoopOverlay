"""只用合成追踪事件复验。每种单位保留创建标签、控制者、变形、敌方/自行消失的区别。"""
from collections import Counter
from types import SimpleNamespace

from act_buildings import BETTY_UPGRADE
from act_loss import Tracker, Death, adjust
from act_model import counted, Score
from act_outlaws import DISCOUNT, ITEMS, GEAR, LONE, PERK, Outlaws
from act_estimate import Estimate, Details
from tychus import HEROES


def ev(k, i, name="", owner=1, source=None, killer=3, ability="", recycle=1):
    return dict(_eventid=k, _gameloop=0, m_unitTagIndex=i, m_unitTagRecycle=recycle,
                m_unitTypeName=name.encode(), m_controlPlayerId=owner,
                m_creatorUnitTagIndex=source, m_creatorUnitTagRecycle=1,
                m_creatorAbilityName=ability.encode(), m_killerPlayerId=killer)


def tech(key, player=1, n=1):
    return dict(_eventid=5,m_playerId=player,m_upgradeTypeName=key.encode(),m_count=n)


def ledger(c,p=0):
    book = Tracker(((c,p),("Swann",0)))
    book.settle(0,(0,0))
    book.settle(1,(0,0))
    return book


def send(book, tick, *events):
    book.group(tick,[dict(e,_gameloop=tick) for e in events])


def score(book, raw):
    free, unsure, alt = book.settle(0,raw)
    return Score(1000,counted(*raw),0,0,0,0,0,0,free=free,uncertain=unsure,
                 buildings=book.buildings[0],replacement=alt)


def towers():
    b=ledger("Zeratul")
    send(b,1, ev(6,1,"ZeratulPhotonCannon"),ev(7,1),ev(1,2,"ZeratulPhotonCannonProjection",source=1),
         ev(1,3,"ZeratulKhaydarinMonolithProjection"),ev(1,4,"ZeratulKhaydarinMonolith"),
         ev(6,5,"ZeratulPhotonCannon"))
    send(b,2, ev(2,2),ev(2,3),ev(2,4),ev(2,5,killer=None))
    assert score(b,(0,0)).loss == 0
    send(b,3,ev(1,6,"ZeratulPhotonCannonProjection",source=1),ev(2,1),ev(2,6),ev(2,1))
    assert score(b,(0,0)).buildings==300
    b=ledger("Swann")
    send(b,0,tech(BETTY_UPGRADE),ev(6,20,"PerditionTurret"),ev(7,20),
         ev(4,20,"PerditionTurretUnderground"),ev(1,3,"KelMorianGrenadeTurret"),
         ev(1,4,"KelMorianMissileTurret"),ev(1,5,"KelMorianMissileTurret"),
         ev(1,6,"KelMorianMissileTurret",owner=2),ev(1,7,"KelMorianMissileTurret"))
    send(b,55,ev(2,3),ev(2,4),ev(2,20),ev(2,5,killer=1),ev(2,6),ev(3,7,owner=2),ev(2,7))
    assert b.buildings == [325,100]  # 75 + 150 + 100，回收与换主不计
    for c,n,v in (("Karax","PhotonCannon",150),("Karax","KhaydarinMonolith",400),
                  ("Karax","ShieldBattery",100),("Mengsk","ArtilleryMengsk",250),
                  ("Zagara","BileLauncherZagara",225),("Horner","HHBomberPlatform",400),
                  ("Dehaka","DehakaNydusDestroyerTimedNoFood",0),("Nova","NovaACLaserTurret",0),
                  ("Tychus","TychusWarhoundAutoTurret",0),("Tychus","TychusSCVAutoTurret",150)):
        b=ledger(c,3)
        send(b,10,ev(1,8,n),ev(2,8))
        assert score(b,(0,0)).buildings==v, n


def stukov():
    for p in range(4):
        b = ledger("Stukov",p)
        for i,unit in enumerate(("SIInfestedCivilian","SIInfestedTrooper","SIInfestedMarine",
                                 "SIVolatileInfested","StukovInfestBroodling","SIVolatileInfestedBurrowed")):
            send(b,i,ev(1,i,unit),ev(2,i))
        assert score(b,(40,0)).loss==0
        send(b,10,ev(1,12,"StukovInfestedSiegeTankUprooted"),ev(4,12,"StukovInfestedSiegeTank"),
             ev(1,13,"SIVolatileInfested",source=12),ev(2,13,killer=1),
             ev(1,20,"SIInfestedBunker"),ev(4,20,"SIInfestedBunkerUprooted"))
        assert score(b,(840,0)).loss==0
        send(b,20,ev(2,12),ev(2,20),ev(2,12),ev(1,21,"SIInfestedBunker"),ev(2,21,killer=1))
        row=score(b,(1040,100))
        assert row.buildings==400 and row.units==(210 if p==1 else 300)
        assert row.loss==row.units+400
        # 局内一帧间只有大量感染步兵战损时，绝不按总价摊入。
        est=Estimate()
        def snap(m,g,counts):
            s=Score(800,m+g,0,0,0,0,0,0)
            return est.update(("Stukov",p),s,Details((m,g),(0,0),counts,frozenset()),len(counts)+m/50)
        assert snap(0,0,{"StukovInfestedSiegeTank":1}).units==0
        assert snap(250,0,{"StukovInfestedSiegeTank":1}).units==0
        assert snap(450,100,{"StukovInfestedSiegeTank":0}).units==row.units


def mengsk():
    for p in range(4):
        b=ledger("Mengsk",p)
        send(b,10,ev(1,1,"ZerglingMengsk"),ev(1,2,"MutaliskMengsk"),ev(1,3,"TrooperMengsk"),
             ev(1,4,"BunkerDepotMengskDrop"),ev(4,4,"BunkerDepotMengsk"),ev(1,5,"TrooperMengsk"))
        send(b,11,ev(2,1),ev(2,2,killer=1),ev(2,3),ev(2,4))
        assert score(b,(65,0)).loss==40
        send(b,15,ev(4,5,"TrooperMengskImproved"),ev(1,6,"TrooperMengsk"))
        send(b,20,ev(2,5),ev(1,7,"TrooperMengskWeaponImprovedPickup",source=5))
        x = score(b,(265,0)if p!=3 else (145,20))
        assert x.uncertain == (p!=3)
        send(b,22,ev(2,7,killer=None),ev(4,6,"TrooperMengskImproved"))
        row = score(b,(265,0)if p!=3 else (145,20))
        assert row.loss==(80 if p!=3 else 140) and not row.uncertain
        if p!=3:
            send(b,30,ev(2,6),ev(1,8,"TrooperMengskWeaponImprovedPickup",source=6))
            assert score(b,(465,0)).uncertain
            send(b,4830,ev(2,8,killer=1))
            assert score(b,(465,0)).loss==160
    # 只有同一帧、来源兵死亡的武器可被抵扣，主动丢弃或无主掉落不算。
    b=ledger("Mengsk",0)
    send(b,1,ev(1,5,"TrooperMengskAA"),ev(1,6,"TrooperMengsk"))
    send(b,2,ev(1,7,"TrooperMengskWeaponAAPickup",source=5))
    send(b,3,ev(2,7,killer=None),ev(4,6,"TrooperMengskAA"))
    assert score(b,(200,0)).loss==200


def tychus():
    assert set(GEAR)==set(HEROES) and len(ITEMS)==36
    for p in range(4):
        for name, items in GEAR.items():
            b=ledger("Tychus",p)
            send(b,0,tech(DISCOUNT),tech("TychusOutlawWeaponsLevel1"),tech("TychusSquadHealth"),
                 tech("TychusOdinRedButton"),tech("Tychus"+items[1],2))
            if p==2:
                send(b,1,tech(PERK),tech(LONE))
            send(b,2,ev(1,100,name),tech("Tychus"+items[0]),tech("Tychus"+items[0]))
            send(b,3,ev(2,100),tech("Tychus"+items[2]))
            bill = (0,0) if name=="TychusCoop" else (1000,200)
            row = score(b,bill)
            price = 938 if p==2 else 750
            assert row.units == price and not row.uncertain, (p,name,row)
            send(b,5,ev(1,100,name,recycle=2),tech("Tychus"+items[1]))
            if p!=2:send(b,6,tech("Tychus"+items[3]))
            send(b,8,ev(2,100,recycle=2))
            assert score(b,tuple(v*2 for v in bill)).units==4*price+(1600 if p!=2 else 0)
    b=ledger("Tychus")
    send(b,0,tech("TychusWarhoundFear"),ev(1,1,"TychusWarhound"))
    send(b,1,ev(2,1))
    assert score(b,(1000,200)).units==950
    row = score(b,(2000,400))
    assert row.units==950 and row.uncertain
    send(b,2,ev(1,2,"TychusOdin"),ev(2,2))
    assert score(b,(2800,600)).units==950
    # 只有角色在场行变化、装备在两帧间一致、招募计分能吻合时才尝试估计。
    est=Estimate()
    flags=frozenset({DISCOUNT, LONE, PERK, "TychusWarhoundFear"})
    for sec, losses, active in [(30,(0,0),1),(60,(1000,200),0),(90,(1000,200),0)]:
        evidence=Details(losses,(0,0),{"TychusWarhound":active},flags)
        row=est.update(("Tychus",2),Score(5000,sum(losses),0,0,0,0,0,0),evidence,sec)
    assert row.units==938 and row.uncertain


def zagara():
    for p in range(4):
        b=ledger("Zagara",p)
        send(b,0,ev(1,1,"BanelingNest"),
             ev(1,2,"Baneling",source=1,ability="ZagaraVoidCoopBanelingSpawnerTrain"),
             ev(1,3,"Zergling"),ev(4,3,"Baneling"),
             ev(1,4,"Roach",ability="ZagaraVoidCoopMassRoachDrop"))
        send(b,2,ev(2,2),ev(2,3),ev(2,4))
        row=score(b,(158,51))
        assert (row.free,row.loss)==(150,59)
        assert score(b,(100,20)).uncertain
        # 先死母体再出子代，并且二者同段计分，不能抵掉母体自身。
        b=ledger("Zagara",p)
        send(b,0,ev(1,8,"InfestedAbomination"))
        send(b,1,ev(2,8),ev(1,9,"Baneling",source=8))
        send(b,2,ev(2,9,killer=1))
        bm,bg=[(180,68),(180,68),(135,51),(225,85)][p]
        row=score(b,(bm+45,bg+14))
        assert row.free==59 and row.loss==bm+bg and not row.uncertain
    q=Counter({Death("Baneling","Baneling","BanelingNest","ZagaraVoidCoopBanelingSpawnerTrain","self"):2,
               Death("Baneling","Baneling","","","self"):1})
    assert adjust("Zagara",1,q,90,28)==(59,True)
    # 冲销导致原始战损为负时留空，不显示假无损。
    row=score(ledger("Zeratul"),(-560,0))
    assert row.loss is None and row.ratio is None and row.uncertain


if __name__=="__main__":
    towers()
    stukov()
    tychus()
    mengsk()
    zagara()
    print("投影、回收、弹药、36 项装备、掉枪与免费兵核算通过")
