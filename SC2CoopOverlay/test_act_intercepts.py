"""局内主力拦截的独立构造样本。计价写死在这里，不从被测算法反推。"""
from collections import Counter
from types import SimpleNamespace

from act_waves import Intercepts

PRICE = {"Marine": (50, 0), "Hellion": (100, 0), "Medivac": (100, 100),
         "SiegeTank": (150, 125), "SiegeTankSieged": (150, 125),
         "Adept": (125, 50), "Battlecruiser": (400, 300), "HybridNemesis": (600, 0)}


def wave(t=240, **opts):
    return dict(t=t, wave=True, **opts)


class Scene:
    def __init__(self):
        self.slots = [[0]*4 for _ in range(13)]
        self.scores = [[0, 0], [0, 0]]
        self.units = Counter({(i, "Marine"): 0 for i in range(2, 6)})
        self.frames = []

    def spawn(self, n, name="Marine", slot=2):
        self.units[slot, name] += n
        for r, amount in enumerate(PRICE[name]):
            self.slots[slot-2][r] += amount*n
        return self

    def kill(self, n, side, name="Marine", slot=2):
        self.units[slot, name] -= n
        assert self.units[slot, name] >= 0
        for r, amount in enumerate(PRICE[name]):
            self.slots[slot-2][2+r] += amount*n
            if side is not None:
                self.scores[side][r] += amount*n
        return self

    def snap(self, t, cut=13):
        slots = tuple(tuple(s) for s in self.slots[:cut])
        kills = tuple(tuple(s) for s in self.scores)
        enemy = tuple(tuple(sum(row[i]+row[i+1] for row in slots[j:j+2]) for i in (0, 2))
                      for j in (0,2) if j+2 <= cut)
        raw = SimpleNamespace(pair=tuple(SimpleNamespace(killed=sum(v)) for v in kills),
                              enemy=enemy, components=(kills,slots))
        def roster(slot):
            return {k:(v,v) for k,v in self.units.items() if slot <= k[0] < slot+2}
        self.frames.append(SimpleNamespace(t=t, act=raw, hostile=roster(2), molten_hostile=roster(4)))
        return self

    def check(self, expected=None, *, events=None, title="天界封锁", earliest=0):
        tr = Intercepts()
        for frame in self.frames:
            tr.observe(title, frame, (wave(),) if events is None else events)
        winners = [int(a < b) for _, end, a, b in tr.confirmed]
        assert winners == ([] if expected is None else [expected]), (expected, tr.confirmed, events)
        assert all(t >= earliest for _,t,_,_ in tr.confirmed), tr.confirmed


def concurrent():
    for me in (0,1):
        # 同时清护卫，给任一方扣尽多出来的击杀，依然只有我超过红点的一半。
        z = Scene().spawn(4,slot=6).snap(240).spawn(20).snap(270)
        z.kill(15,me).kill(5,1-me).kill(4,1-me,slot=6).snap(300)
        z.check(me)
        # 全图领先的一方可能只在清营，证据不能决定主力。
        z = Scene().spawn(20,slot=6).snap(240).spawn(20).snap(270)
        z.kill(12,me).kill(8,1-me).kill(20,1-me,slot=6).snap(300).check()
        # 驻军价值与红点相同，但红点在场数没有下降。
        z = Scene().spawn(5,"Hellion").snap(240).spawn(10).snap(270)
        z.kill(5,me,"Hellion").snap(300).check()
        z.kill(10,1-me).snap(330).check(1-me,earliest=330)
        # 同槽同种同价。无法区分谁击杀原有的枪兵。
        z = Scene().spawn(12).snap(240).spawn(10).snap(270)
        z.kill(10,me).snap(300).kill(10,1-me).snap(330).check()
        # 跨槽价值相同，但红点由 NPC 击杀。
        z = Scene().spawn(10,slot=6).snap(240).spawn(10).snap(270)
        z.kill(10,None).kill(10,me,slot=6).snap(300).check()
        # 换主四个枪兵同时击杀一架运输机，总价相同但矿、气不对应。
        z = Scene().spawn(1,"Medivac").snap(240).spawn(4).snap(270)
        z.units[2,"Marine"] = 0
        z.kill(1,me,"Medivac").snap(300).check()
        # 瞬清后只有一个新槽贡献了一台高价单位，不构成整波。
        Scene().snap(240).spawn(1,"Battlecruiser").kill(1,me,"Battlecruiser").snap(270).check()
        Scene().snap(240).spawn(6).spawn(6,slot=3).kill(6,me).kill(6,me,slot=3).snap(270).check(me)
        # 部分兵提前阵亡，另有一笔无法由可见兵种解释的收入，剩余使徒双方各杀两只。
        z = Scene().snap(240).spawn(2,"Adept").spawn(2,"Adept",3)
        z.spawn(1,"Hellion").kill(1,me,"Hellion").snap(270)
        z.kill(2,me,"Adept").kill(2,1-me,"Adept",3).snap(300).snap(330).check()


def boundaries():
    # 两路同时进攻算一次；相邻秒混在一个区间且无法拆分时不计。
    scene = Scene().snap(240).spawn(8).spawn(4,slot=3).snap(270)
    scene.kill(8,0).kill(4,1,slot=3).snap(300)
    scene.check(0, events=(wave(), wave(base=250)))
    for events in ((), (wave(window=[225,260]),), (wave(), wave(250))):
        scene.check(events=events)
    # 覆盖过采样点前后各 4 秒、首路更重或次路更重，以及仍有前一批留场。
    count = 0
    for t in (236, 239, 239.9375, 240, 240.0625, 241, 244):
        for heavy in (0,1):
            for slot in (2,3):
                for old in (False,True):
                    z = Scene()
                    events = ()
                    if old:
                        z.snap(120).spawn(8,"Hellion").snap(150).snap(180)
                        events = (wave(120),)
                    z.snap(210).spawn(8,slot=slot).snap(240)
                    z.kill(8,heavy,slot=slot).spawn(4,slot=5-slot).snap(270)
                    z.kill(4,1-heavy,slot=5-slot).snap(300)
                    for label in ("红点-左＋右", "红点-左或右", "红点-右", ""):
                        z.check(heavy if "＋" in label else None,
                                events=events+(wave(t,label=label),),earliest=300)
                        count += 1
    return count


def guards():
    z = Scene().snap(240).spawn(2,"SiegeTank").snap(270)
    z.units[2,"SiegeTank"] = 0
    z.units[2,"SiegeTankSieged"] = 2
    z.snap(300).check()
    z.kill(2,1,"SiegeTankSieged").snap(330).check(1,earliest=330)
    for cut in (2,4,6,12):
        Scene().snap(240).spawn(8).snap(270,cut).kill(8,0).snap(300).check()
    Scene().snap(240).spawn(8).snap(300).kill(8,0).snap(330).check()
    Scene().snap(240).spawn(8).snap(270).kill(4,1).kill(4,0).snap(300).check()
    # 熔火危机取第五、六槽，不能串到第三、四槽。
    z = Scene().snap(210).spawn(10,slot=4).snap(240).kill(10,1,slot=4).snap(270)
    z.check(1,title="熔火危机",events=(wave(210),))
    z.check(title="天界封锁",events=(wave(210),))


def garrisons():
    for me in (0, 1):
        for slot in (2, 3):
            for n in (4, 10, 16):
                # 旧兵和新兵完全同型，双方各杀 n 只。中间隔了一整帧也不能先猜。
                z = Scene().spawn(n+2, slot=slot).snap(240).spawn(n, slot=slot).snap(270)
                z.kill(n, me, slot=slot).snap(300).snap(330).check()
                z.kill(n, 1-me, slot=slot).snap(360).check()
                # 反过来，同价但不同名的旧兵不会阻止识别真正的拦截。
                z = Scene().spawn(n//2, "Hellion", slot).snap(240).spawn(n, slot=slot).snap(270)
                z.kill(n//2, me, "Hellion", slot).snap(300).check()
                z.kill(n, 1-me, slot=slot).snap(330).check(1-me, earliest=330)
            # 进攻波与原有空中混合体在同一帧消失。扣完驻军后仍满足两项计分才认。
            z = Scene().spawn(1, "HybridNemesis", slot).snap(240)
            z.spawn(3, "Adept", slot).spawn(3, slot=slot)
            z.kill(3, me, "Adept", slot).kill(3, me, slot=slot)
            z.kill(1, me, "HybridNemesis", slot).snap(270).check()
            z.snap(300).check(me, earliest=300)
            # 两路秒清恰逢双方分别作战，后续帧出现等价反证时，不先记给全图领先方。
            z = Scene().spawn(12, slot=slot).snap(240)
            z.spawn(8, slot=slot).spawn(4, slot=5-slot)
            z.kill(8, me, slot=slot).kill(4, 1-me, slot=5-slot).snap(270).check()
            z.kill(8, 1-me, slot=slot).snap(300).check()


if __name__ == "__main__":
    concurrent()
    guards()
    garrisons()
    print("ACT 拦截、同价清营、形态、缺槽和 %s 组跨帧场景通过" % boundaries())
