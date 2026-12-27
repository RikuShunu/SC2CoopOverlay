"""本地录像解析。泰凯斯有阵亡记录时可进一步核对复活和英雄在场证据。"""

from dataclasses import dataclass
from hashlib import blake2b, sha256
from importlib import import_module
from io import BytesIO
from itertools import groupby
from pathlib import Path
import re
import stat

from act_burst import series
from act_live import tag
from act_loss import Tracker
from act_wave_replay import Waves, schedule
from act_model import Match, Point, REPLAY, Score, counted, title_of

MAX_BYTES = 24 * 1024**2
MAX_TRACKER = 64 * 1024**2
MAX_LOOPS = 6 * 3600 * 16
# 与 requirements.txt 锁定的协议包对应。显式导入，单文件运行时没有 .py 目录可枚举。
BUILDS = (77535, 77661, 78285, 80669, 80949, 81009, 82457, 82893, 83830, 84643,
          86383, 87702, 88500, 89634, 89720, 90136, 90779, 90870, 91115, 92028,
          92174, 92440, 93272, 93333, 95248, 95299, 97364, 97425, 97563, 98310, 98745)


class Skip(ValueError):
    """非支持地图、无法确定身份、缺失或不兼容的录像。"""


class Cancelled(Exception):
    pass


def check(stop):
    if stop and stop.is_set():
        raise Cancelled


def _protocol(n):
    return import_module("s2protocol.versions.protocol" + str(n))


def _payload(archive, name, limit):
    item = archive.get_hash_table_entry(name)
    if item is None or not 0 <= item.block_table_index < len(archive.block_table):
        raise Skip("文件不完整")
    block = archive.block_table[item.block_table_index]
    if not 0 < block.size <= limit or not 0 < block.archived_size <= MAX_BYTES:
        raise Skip("数据大小异常")
    data = archive.read_file(name)
    if not data or len(data) != block.size:
        raise Skip("文件尚未写完")
    return data


def _read(path):
    if path.suffix.casefold() != ".sc2replay":
        raise Skip("非录像")
    before = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_BYTES:
        raise Skip("文件无效")
    with path.open("rb") as stream:
        body = stream.read(before.st_size + 1)
    after = path.stat(follow_symlinks=False)
    if (before.st_mtime_ns != after.st_mtime_ns or before.st_size != len(body)
            or after.st_size != before.st_size):
        raise Skip("文件尚未写完")
    return body


@dataclass(frozen=True)
class Header:
    title: str
    players: tuple
    tags: tuple
    order: tuple
    when: int
    duration: float
    archive: object
    protocol: object
    build: int
    uids: tuple


def header(path, tables, handles, expected=None):
    import mpyq
    archive = mpyq.MPQArchive(BytesIO(_read(Path(path))), listfile=False)
    h = archive.header
    if (not 0 <= h["sector_size_shift"] <= 12
            or h["hash_table_entries"] > 2048 or h["block_table_entries"] > 2048):
        raise Skip("文件异常")
    newest = _protocol(BUILDS[-1])
    info = newest.decode_replay_header(h["user_data_header"]["content"])
    build = info["m_version"]["m_baseBuild"]
    duration = info["m_elapsedGameLoops"] / 16
    if build < BUILDS[0] or not 1 <= duration <= MAX_LOOPS/16:
        raise Skip("时长或版本不支持")
    protocol = _protocol(max(i for i in BUILDS if i <= build))
    details = protocol.decode_replay_details(_payload(archive, "replay.details", 1 << 20))
    title = title_of(details["m_title"].decode("utf8"))
    if not tables.resolve_map(title) or int(details.get("m_timeUTC", 0)) <= 0:
        raise Skip("非支持的合作地图")
    initial = _payload(archive, "replay.initData", 1 << 20)
    for parser in dict.fromkeys((protocol, newest)):
        try:
            lobby = parser.decode_replay_initdata(initial)["m_syncLobbyState"]["m_lobbyState"]
            slots = lobby["m_slots"]
            human = slots[:2]
            if len(slots) <= 3 or any(x.get("m_observe", 0) != 0 or x.get("m_control") != 2 for x in human):
                continue
            if any(x.get("m_control") == 2 and not x.get("m_observe") for x in slots[2:]):
                continue
            raw = tuple(x["m_toonHandle"].decode("ascii") for x in human)
            if len(set(raw)) != 2 or not all(re.fullmatch(r"\d+-S2-\d+-\d+", n) for n in raw):
                continue
            players = tuple((x["m_commander"].decode("ascii"), x.get("m_selectedCommanderPrestige"))
                            for x in human)
            if not all(c in tables.commander_by_id and (p is None or p in range(4))
                       for c, p in players):
                continue
            break
        except Exception:
            continue
    else:
        raise Skip("玩家槽位未知")
    hashed = tuple(map(tag, raw))
    if expected:
        if set(hashed) != set(expected):
            raise Skip("非本局玩家")
        own = [hashed.index(expected[0])]
    else:
        own = [i for i, who in enumerate(raw) if who in handles]
        # 同机双账号开黑只能用该录像所在的、已确认的本人资料目录消歧。
        if len(own) > 1:
            own = [i for i in own if raw[i] in Path(path).parts]
    if len(own) != 1:
        raise Skip("无法确认本机玩家")
    i = own[0]
    return Header(title, players, hashed, (i, 1-i), details["m_timeUTC"], duration, archive, protocol,
                  build,tuple(x.get("m_userId") for x in human))


def _score(i, stats, losses, tick=None):
    def pair(field):
        return tuple(stats["m_scoreValue"+res+field] for res in ("Minerals", "Vespene"))

    raw = pair("LostArmy")
    active = pair("UsedActiveForces")
    if not all(-1_000_000 < n < 10_000_000 for n in raw + active):
        raise Skip("计分范围异常")
    free, unclear, replacement = losses.settle(i, raw, tick)
    score = Score(sum(pair("KilledArmy")), counted(*raw), counted(*active),
                  *pair("Current"), *pair("CollectionRate"), stats["m_scoreValueFoodUsed"]/4096,
                  *pair("UsedInProgressArmy"), free, unclear, buildings=losses.buildings[i],
                  replacement=replacement)
    if any(not 0 <= n < 10000000 for n in (score.killed, score.money, score.gas, score.rate,
                                           score.gas_rate, score.supply)):
        raise Skip("计分数据异常")
    return score


def _points(h, raw, stop, waves):
    scores = Tracker(h.players)
    points = []
    n = 0
    last = -1
    events = h.protocol.decode_replay_tracker_events(raw)
    for tick, rows in groupby(events, lambda e: e["_gameloop"]):
        if not last < tick <= MAX_LOOPS:
            raise Skip("录像时间顺序异常")
        last = tick
        group = list(rows)
        n += len(group)
        if n > 750000 or len(group) > 40000:
            raise Skip("事件过多")
        check(stop)
        pair = {}
        for e in group:
            if e["_eventid"] == 0 and e["m_playerId"] in (1, 2):
                i = e["m_playerId"]-1
                pair[i] = _score(i, e["m_stats"], scores, tick)
        if len(pair) == 2:
            points.append(Point(tick/16, tuple(pair[i] for i in h.order)))
        scores.group(tick, group)
        waves.observe(tick, group)
    if len(points) < 2 or points[-1].t > h.duration + 2:
        raise Skip("缺少完整双人数据")
    for i, ledger in enumerate(scores.outlaws):
        if ledger and ledger.falls:
            from act_revive import verify, LINKS
            if h.build not in LINKS or h.uids[i] is None or len(set(h.uids)) < 2:
                continue
            check(stop)
            try:
                stream = _payload(h.archive, "replay.game.events", 16 << 20)
                events = h.protocol.decode_replay_game_events(stream)
                points = verify(ledger, h.order.index(i), points, events, h.uids[i], LINKS[h.build],
                                lambda: check(stop))
            except Cancelled:
                raise
            except Exception:
                # 老客户端的指令协议可能变更。不能让辅助复核抹掉有效的阵亡记录。
                continue
    return waves.result(series(points))


def parse(path, tables, handles, salt, *, session=None, stop=None, known=()):
    check(stop)
    h = header(path, tables, handles, session.tags if session else None)
    players = tuple(h.players[i] for i in h.order)
    if session and not compatible(session, h, players):
        raise Skip("对局信息不匹配")
    check(stop)
    raw = _payload(h.archive, "replay.tracker.events", MAX_TRACKER)
    key = sha256(raw + h.tags[h.order[0]]).hexdigest()
    if key in known:
        return None
    who = tuple(blake2b(h.tags[i], key=salt, digest_size=16).hexdigest() for i in h.order)
    waves = Waves(h.title, schedule(tables,h.title,session), h.order)
    points, awards = _points(h, raw, stop, waves)
    result = Match(h.title, players, points, REPLAY, key, h.when, *who, awards)
    if session and not aligned(session, result):
        raise Skip("经济序列不匹配")
    return result


def compatible(session, h, players):
    return (session.title == h.title and session.points
            and -2 <= h.duration - session.points[-1].t <= 300
            and all(a == c and (b is None or b == d)
                    for (a, b), (c, d) in zip(session.players, players)))


def aligned(session, result):
    """需双人同秒多点一致。单靠地图、时间或文件名无法区分连续重开的两局。"""
    by_tick = {round(p.t * 16): p for p in result.points}
    hits = total = 0
    patterns = set()
    for point in session.points:
        if point.t < 20:
            continue
        target = by_tick.get(round(point.t * 16))
        if not target:
            continue
        total += 1
        sig = tuple(s.signature for s in point.pair)
        if sig == tuple(s.signature for s in target.pair) and any(any(r) for r in sig):
            hits += 1
            patterns.add(sig)
    return hits >= 2 and len(patterns) >= 2 and hits * 4 >= total * 3
