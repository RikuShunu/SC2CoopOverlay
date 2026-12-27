"""ACT 本机数据库。只保存按秒汇总、匿名索引和主动填写的备注，不入库录像和路径。"""

from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import secrets
import sqlite3
import zlib

from act_burst import MinutePeak
from act_model import Match, Point, Score, REPLAY

REVISION = 5
# 维持第 5 版的字段顺序。派生峰值只在读取时计算，旧版也能打开新增的历史。
_SAVED = tuple(k for k in Score.__slots__ if k != "burst")


@dataclass(frozen=True)
class Review:
    current: Match
    mine: tuple = ()
    allies: tuple = ()
    meetings: int = 0
    note: str = ""
    older: str = ""
    newer: str = ""

    @property
    def peers(self):
        return len({m.partner for m in self.allies})


def _pack(match):
    rows = [[point.t, *[[getattr(s, k) for k in _SAVED] for s in point.pair]]
            for point in match.points]
    return zlib.compress(json.dumps([rows,match.awards], separators=(",", ":"), allow_nan=False).encode(), 3)


def _read(row):
    key, when, title, owner, partner, me, p, other, op, _, data = row
    buf = zlib.decompressobj()
    plain = buf.decompress(data, 4 << 20)
    if not buf.eof:
        raise ValueError("本地统计缓存异常")
    rows, awards = json.loads(plain)
    peak = MinutePeak()
    def point(t, a, b):
        left, right = peak.push(t, (a[0], b[0]))
        return Point(t, (Score(*a, burst=left), Score(*b, burst=right)))
    points = tuple(point(t, a, b) for t, a, b in rows)
    if not points or not all(0 <= pt.t <= 21600 for pt in points):
        raise ValueError("本地时间轴异常")
    return Match(title, ((me, p), (other, op)), points, REPLAY, key, when, owner, partner,
                 tuple(tuple(row) for row in awards))


class Store:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=4)
        try:
            with conn:
                conn.execute("PRAGMA trusted_schema=OFF")
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS options (key TEXT PRIMARY KEY, val BLOB NOT NULL);
                    CREATE TABLE IF NOT EXISTS matches (
                        id TEXT PRIMARY KEY, ended INTEGER, title TEXT, owner TEXT, partner TEXT,
                        me TEXT, p INTEGER, other TEXT, op INTEGER, rev INTEGER, series BLOB);
                    CREATE INDEX IF NOT EXISTS chrono ON matches(owner, ended);
                    CREATE INDEX IF NOT EXISTS my_stats ON matches(owner, me, p, ended);
                    CREATE INDEX IF NOT EXISTS their_stats ON matches(owner, other, op, ended);
                    CREATE TABLE IF NOT EXISTS notes (
                        owner TEXT, partner TEXT, note TEXT, PRIMARY KEY(owner,partner));
                """)
                yield conn
        finally:
            conn.close()

    def salt(self):
        with self.open() as db:
            db.execute("INSERT OR IGNORE INTO options VALUES('salt',?)", (secrets.token_bytes(24),))
            return db.execute("SELECT val FROM options WHERE key='salt'").fetchone()[0]

    def known(self):
        with self.open() as db:
            return {key for key, in db.execute("SELECT id FROM matches WHERE rev=?", (REVISION,))}

    def save(self, match, stop=None):
        if not match.key or not match.owner or not match.partner or match.source != REPLAY:
            raise ValueError("只保存身份核实过的录像")
        (me, p), (other, op) = match.players
        data = _pack(match)
        with self.open() as db:
            if stop and stop.is_set():
                return False
            db.execute("""INSERT OR REPLACE INTO matches VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                       (match.key, match.when, match.title, match.owner, match.partner, me, p,
                        other, op, REVISION, data))
            if stop and stop.is_set():
                db.rollback()
                return False
        return True

    def note(self, match, note):
        if not match.owner or not match.partner or match.source != REPLAY:
            raise ValueError("请先核对录像")
        value = " ".join(note.split())[:80]
        with self.open() as db:
            if value:
                db.execute("INSERT OR REPLACE INTO notes VALUES(?,?,?)",
                           (match.owner, match.partner, value))
            else:
                db.execute("DELETE FROM notes WHERE owner=? AND partner=?", (match.owner, match.partner))
        return value

    def review(self, key="", stop=None):
        with self.open() as db:
            row = (db.execute("SELECT * FROM matches WHERE id=? AND rev=?", (key, REVISION))
                   if key else db.execute("SELECT * FROM matches WHERE rev=? ORDER BY ended DESC, id DESC LIMIT 1",
                                          (REVISION,))).fetchone()
            if not row:
                return None
            current = _read(row)
            me, p = current.players[0]
            owner, partner, when = current.owner, current.partner, current.when
            self_cohort, ally_cohort = [], []
            # 两个基线都以本局本人为查询条件。同账号、严格早于本局、不限制队友或地图。
            if p is not None:
                rows = db.execute("""SELECT * FROM matches WHERE owner=? AND ended<? AND rev=?
                                  AND ((me=? AND p=?) OR (other=? AND op=?))""",
                                  (owner, when, REVISION, me, p, me, p))
                for historic in rows:
                    if stop and stop.is_set():
                        return None
                    match = _read(historic)
                    if match.players[0] == (me, p):
                        self_cohort.append(match)
                    if match.players[1] == (me, p):
                        ally_cohort.append(match)
            encounter = db.execute("""SELECT count(*) FROM matches
                                   WHERE owner=? AND partner=? AND ended<=? AND rev=?""",
                                   (owner, partner, when, REVISION)).fetchone()[0]
            text = db.execute("SELECT note FROM notes WHERE owner=? AND partner=?",
                              (owner, partner)).fetchone()

            def adjacent(older):
                op, order = ("<", "DESC") if older else (">", "ASC")
                candidate = db.execute(
                    f"SELECT id FROM matches WHERE owner=? AND rev=? AND (ended,id) {op} (?,?) "
                    f"ORDER BY ended {order},id {order} LIMIT 1",
                    (owner, REVISION, when, current.key)).fetchone()
                return candidate[0] if candidate else ""

            return Review(current, tuple(self_cohort), tuple(ally_cohort), encounter,
                          text[0] if text else "", adjacent(True), adjacent(False))

    def clear(self):
        with self.open() as db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("DELETE FROM notes")
            db.execute("DELETE FROM matches")
            db.execute("DELETE FROM options")
