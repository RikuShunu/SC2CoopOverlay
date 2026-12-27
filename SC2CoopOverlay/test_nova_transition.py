"""诺娃 P1 首次消耗过渡与双槽运输记录。纯离线合成，不读玩家资料。"""

from dataclasses import replace
from struct import pack, pack_into
from types import SimpleNamespace as NS

import coop_state
import ghost_ui
import griffin
import live
import nova
from spear import MODIFIERS
from test_nova import key
from test_primal_pack import zone


def row(slot):
    return [(int(i == slot), 0, 0) for i in range(4)]


def frame(slot, t, s):
    return live.Frame(t, None, cid="Nova", prestige=s.p, slot=slot, lines={}, ghost=s)


def inventory(slot):
    unit = nova.ROSTER["星港"][2]

    def sample(t, count, left, span=150, issue=""):
        data = bytearray(36)
        debt = 5 - count
        pack_into(
            "<II", data, 0, round(left * 65536), 4096 * debt + int(issue == "debt")
        )
        pack_into("<II", data, 17, span * 65536, debt)
        if issue == "reserved":
            data[12] = 1
        record = key(unit.link.encode()) + data
        own = zone(record * (2 if issue == "duplicate" else 1))
        other = zone(b"")
        entries = {"CommanderPrestigeNovaBioStarportFirst": row(slot)}
        if issue == "first":
            entries["CommanderPrestigeNovaBioFactoryFirst"] = row(slot)
        b = other + own if slot else own + other
        return frame(slot, t, nova.measure(b, entries, slot, 1, set(), seconds=t))

    def item(s):
        return dict(s.stocks)[unit.icon]

    start = sample(390, 2, 227.625, 300).ghost
    raw = sample(420, 1, 197.625)
    assert item(raw.ghost).count is None
    for bad in (
        None,
        replace(start, slot=1 - slot),
        replace(start, first="兵营"),
        replace(start, p=2),
        replace(start, at=420),
        replace(start, at=300),
    ):
        assert item(griffin.synced(bad, raw)).count is None
    assert griffin.synced(start, replace(raw, cid="Raynor")) is None
    assert griffin.synced(start, replace(raw, lines=None)) is None
    for issue in ("debt", "duplicate", "first", "reserved"):
        assert (
            item(griffin.synced(start, sample(420, 1, 197.625, issue=issue))).count
            is None
        )
    for count, left in ((2, 197.625), (3, 197.625), (1, 301), (1, 196), (1, 197.64)):
        assert item(griffin.synced(start, sample(420, count, left))).count is None
    seen = start
    for when, count, left, period in (
        (420, 1, 197.625, 300),
        (450, 0, 167.625, 300),
        (480, 0, 137.625, 300),
        (510, 0, 107.625, 300),
        (540, 0, 77.625, 300),
        (570, 0, 47.625, 300),
        (600, 0, 17.625, 300),
        (630, 1, 137.625, 150),
    ):
        seen = griffin.synced(seen, sample(when, count, left))
        v = item(seen)
        assert (v.count, v.remaining, v.period) == (count, left, period)
        if when in (420, 450, 480, 630):
            # 读取挂件实际进度条颜色，确认跨过 150 秒时没有错误清空。
            rail = ghost_ui.unit_strip(NS(units=((unit, v),)))
            limit = 30 + 39 * (1 - left / period)
            assert rail.getpixel(ghost_ui.rect(limit - 1, 18))[:3] == (255, 202, 115)
            assert rail.getpixel(ghost_ui.rect(limit + 1, 18))[:3] == (45, 73, 100)


def panel(slot, tags, issue):
    """用三个面板引用、施法者、技能表相互核实，不依赖具体对局的 tag。"""
    fields = {
        b"ZeratulProphecyArtifactNumber": 840,
        b"ZeratulProphecyCamera": 792,
        b"ZeratulProphecyHintUnit": 832,
        b"ZeratulPlayer": 1117,
        b"Fenix_ChampionAvengingProtocolBuffStackMaxCount": 48,
        b"GlobalCasterUnit": 216,
        b"GlobalCasterUnitSecondary": 280,
        b"SoACasterUnit": 354,
    }
    labels = b"".join(
        key(coop_state.PREFIX + k) + pack("<II", v, 2) for k, v in fields.items()
    )
    labels += key(b"libCOUI_gv_cU_GPUnit") + pack("<II", 546, 2)
    block = bytearray(1250)
    block[48:76] = coop_state.MARK
    block[796:832] = coop_state.HINTS
    caster = (32 << 18) | 7
    for base in (216, 354, 546):
        pack_into(
            "<I",
            block,
            base + 4 * (slot + 1),
            caster + int(issue == "panel" and base == 546),
        )
    u = bytearray(576)
    pack_into("<I", u, 0, caster)
    u[8:20] = pack("<HB", 881, slot + 1) * 2 + bytes(4) + b"\x40\x41"
    u[63:65] = bytes((slot + 1, slot + 1))
    j = 270
    u[j - 34 : j - 32] = b"\xff\xff"
    u[j : j + 48] = MODIFIERS
    u[j + 172 : j + 176] = b"   \x03"
    pack_into("<3I", u, j + 176, *tags)
    return labels + pack("<I", len(block)) + block + u


def flight(slot):
    tags = tuple(((41 + i) << 18) | 3 for i in range(3))

    def make(t, left, span, air, airspan, issue=""):
        def cd(i, name, remaining, duration):
            h = bytearray(36)
            pack_into("<I", h, 0, tags[i] + int(i == 2 and issue == "unlinked"))
            for offset in (8, 19):
                owner = (
                    2 - slot
                    if i == 2 and issue == "owner" and offset == 19
                    else slot + 1
                )
                pack_into("<HB", h, offset, 710 + i, owner)
            return (
                h
                + key(name)
                + pack(
                    "<III",
                    round(remaining * 65536),
                    round(duration * 65536),
                    int(i == 2 and issue == "flags"),
                )
            )

        b = zone(b"") * 2 + panel(slot, tags, issue)
        b += cd(0, nova.STRIKE, air, airspan)
        b += cd(1, b"Abil/NovaGriffinBombingRunTargetingDummy", 0, 0.25)
        b += cd(2, nova.LIFT, left, span) * (2 if issue == "duplicate" else 1)
        entries = {"NovaCommander": row(slot)}
        units = {"CoopCasterNova": row(1 - slot if issue == "caster" else slot)}
        invalid = {("entry", "NovaCommander")} if issue == "invalid" else set()
        s = nova.measure(b, entries, slot, 1, invalid, units=units, seconds=t)
        return frame(slot, t, s)

    ready = nova.Sample(1, strike=0, lift=0, slot=slot, at=750)
    first = make(780, 103.4375, 119.875, 0, 5)
    assert first.ghost.transport == 103.4375 and first.ghost.lift is None
    for prev in (
        None,
        replace(ready, at=690),
        replace(ready, slot=1 - slot),
        replace(ready, lift=65),
    ):
        assert griffin.synced(prev, first).lift is None
    for issue in (
        "panel",
        "owner",
        "caster",
        "unlinked",
        "duplicate",
        "invalid",
        "flags",
    ):
        broken = make(780, 103.4375, 119.875, 0, 5, issue)
        assert broken.ghost.transport is None and broken.ghost.lift is None, issue
    for left, span in (
        (83.625, 110.625),  # 若刚刚才运输，上一帧仍就绪，30 秒内不可能转完 36 秒。
        (103.4375, 104.3125),  # 按重写时刻还应存在短锁。
        (103.45, 119.875),
        (95, 91.25),
        (103, 121.0),
        (0, 82.5),
    ):
        assert griffin.synced(ready, make(780, left, span, 0, 5)).lift is None, (
            left,
            span,
        )
    active = griffin.synced(ready, first)
    assert active.lift == 103.4375
    assert griffin.synced(active, make(810, 74.4375, 81.75, 18, 25.3125)).lift is None
    assert griffin.synced(active, make(810, 73.4375, 81.75, 18, 25.3125)).lift is None
    for t, left, strike in (
        (810, 73.4375, 18),
        (840, 43.4375, 0),
        (870, 13.4375, 0),
        (900, 0, 0),
    ):
        active = griffin.synced(active, make(t, left, 80.75, strike, 25.3125))
        assert (active.lift, active.strike) == (left, strike)
    lock = griffin.synced(active, make(930, 1.3125, 5, 24.375, 28.0625))
    assert (lock.lift, lock.strike, lock.transport) == (1.3125, 24.375, None)
    assert griffin.synced(lock, make(960, 0, 91.5, 0, 28.0625)).lift is None


if __name__ == "__main__":
    for player in (0, 1):
        inventory(player)
        flight(player)
    print(
        "P1 transition, real strip, caller binding, variable transport, shared lock and rejection cases OK"
    )
