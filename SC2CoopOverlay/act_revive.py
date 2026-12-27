"""只用已核对的酒吧指令和存活证据补充泰凯斯战损。不会把点击复活当作一次死亡。"""

from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import replace

# CommanderTychus.xml / TychusFakeReviveTrain 的槽序。与装备图标顺序不同。
SLOTS = ("TychusCoop", "TychusReaper", "TychusWarhound", "TychusFirebat", "TychusMarauder",
         "TychusHERC", "TychusGhost", "TychusSpectre", "TychusMedic")
# 只接受实测过的具体客户端版本，不沿用到未来版本。
LINKS = {77661:3035, 78285:3036,
         **dict.fromkeys((93333,95435,95556,95621,95687,95740,97579,98370),3055)}


def _trace(events, uid, link, tags, check):
    """只保留指定槽位的复活时刻和该玩家已核实英雄的再次入选时刻。"""
    commands, seen = defaultdict(list), defaultdict(list)
    for i, event in enumerate(events):
        if not i % 256:
            check()
        if i >= 350000:
            raise ValueError("指令记录过长")
        if event.get("_userid", {}).get("m_userId") != uid:
            continue
        tick = event["_gameloop"]
        delta = event.get("m_delta")
        if isinstance(delta,dict):
            for tag in delta.get("m_addUnitTags", ()):
                if tag in tags:
                    seen[tags[tag]].append(tick)
        ability = event.get("m_abil")
        if not ability or ability.get("m_abilLink") != link or event.get("m_data") != {"None":None}:
            continue
        index = ability.get("m_abilCmdIndex", -1)
        if 0 <= index < len(SLOTS):
            commands[SLOTS[index]].append(tick)
    return commands, seen


def _extra(ledger, commands, seen):
    used = Counter(f[1] for f in ledger.falls)
    candidates = []
    additions = []
    for tick, hero, tag, recorded, value in ledger.falls:
        if used[hero] != 1:
            continue  # 已有多次独立的死亡记录，直接信任追踪事件
        presses = [t for t in commands.get(hero,()) if t >= tick]
        if not presses:
            continue
        if not recorded:
            # 无击杀者的离场会混入结算清场。必须另外有该名英雄的复活操作。
            additions.append((tick,value,False))
        last = presses[0]
        sightings = seen.get(hero,())
        changes = [(t,price) for t,name,price in ledger.orders if name == hero]
        for press in presses[1:]:
            # 只认上一条复活命令至少 25 秒后又在新选区里出现过的同一实体。
            # 点击失败、取消排队或连续下令不能当作再次阵亡。
            j = bisect_right(sightings,press)-1
            alive = sightings[j] if j>=0 else -1
            prev, last = last, press
            if alive < prev + 25*16 or alive >= press:
                continue
            if hero == "TychusCoop":
                # 本体阵亡不增加招募计分。按新复活指令的时刻计入下界，绝不往前猜时刻。
                total = sum(cost for when,cost in changes if when < alive)
                if any(alive <= when <= press for when,_ in changes):
                    total = 0
                additions.append((press,total,True))
                continue
            windows = [(start,end) for start,end in ledger.unassigned
                       if alive < end and start <= press <= end + 30*16]
            # 首尾任一侧存在歧义，保留待核。不能把倒下之后买的装备追溯给之前的阵亡。
            candidates.append((windows,changes,alive,press))
    # 一笔未归属计分也可能同时遇到两位英雄复活，必须一一对应。
    uses = Counter(t for times,*_ in candidates for t in times)
    for times,changes,alive,press in candidates:
        if len(times)==1 and uses[times[0]]==1:
            start,end = times[0]
            earliest = max(start,alive)
            if not any(earliest <= t <= min(end,press) for t,_ in changes):
                additions.append((end-1,sum(c for t,c in changes if t < earliest),True))
    return sorted(additions)


def verify(ledger, side, points, events, uid, link, check):
    tags = {(index << 18) | recycle: name for _,name,(index,recycle),_,_ in ledger.falls}
    additions = _extra(ledger,*_trace(events,uid,link,tags,check))
    if not additions:
        return points
    index = total = 0
    pending = False
    output = []
    for pt in points:
        while index < len(additions) and additions[index][0] < pt.t * 16:
            _,cost,uncertain = additions[index]
            total += cost
            pending |= uncertain
            index += 1
        if total or pending:
            pair = list(pt.pair)
            s = pair[side]
            pair[side] = replace(s,replacement=s.replacement+total,uncertain=s.uncertain or pending)
            pt = replace(pt,pair=tuple(pair))
        output.append(pt)
    return output
