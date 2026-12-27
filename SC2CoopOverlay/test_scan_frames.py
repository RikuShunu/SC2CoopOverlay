"""关键帧发现与写后复核。所有通知、时间、文件和解码均在内存模拟。"""

from io import BytesIO
from stat import S_IFDIR, S_IFLNK, S_IFREG
from types import SimpleNamespace as NS
from unittest.mock import patch

import engine


class Source:
    def __init__(self, name, stamp=99, body=b"ok", mode=S_IFREG):
        self.name, self.stamp, self.body, self.mode = name, stamp, body, mode
        self.size = len(body)
        self.stats = self.reads = 0
        self.on_read = None

    def stat(self, *, follow_symlinks=True):
        self.stats += 1
        if self.mode is None:
            raise FileNotFoundError
        return NS(st_mode=self.mode, st_size=self.size, st_mtime_ns=round(self.stamp * 1e9))

    def is_file(self):
        return self.stat().st_mode == S_IFREG

    def read_bytes(self):
        self.reads += 1
        body = self.body
        if self.on_read:
            self.on_read(self)
        return body

    def open(self, mode):
        assert mode == "rb"
        return BytesIO(self.read_bytes())


class Simulation:
    def __init__(self, files, duration=4, flood=True):
        self.now, self.until = 100.0, 100.0 + duration
        self.flood, self.files = flood, files
        self.polls = self.waits = self.closed = 0
        self.decode, self.sent = [], []
        self.change = lambda: None
        self.stop_at_decode = False

    def __truediv__(self, part):
        return self

    def glob(self, pattern):
        self.polls += 1
        assert self.polls < 500, "没有等待就反复扫描"
        self.change()
        return iter(self.files)

    def wait(self, seconds):
        self.waits += 1
        assert seconds > 0
        self.now += 0.04 if self.flood and seconds >= 1 else seconds

    def close(self):
        self.closed += 1

    def running(self):
        return self.now < self.until - 1e-8

    def run(self):
        def sleep(seconds):
            assert seconds > 0
            self.now += seconds
            return not self.running()

        stop = NS(is_set=lambda: not self.running(), wait=sleep)

        def parse(blob, handles, data, t):
            self.decode.append((self.now, t))
            if self.stop_at_decode:
                self.until = self.now
            if blob == b"bad":
                raise ValueError("模拟不完整帧")
            return t

        def publish(event):
            assert event[:2] == ("live", 13)
            self.sent.append((self.now, event[2]))

        clock = NS(time=lambda: self.now, monotonic=lambda: self.now)
        with (
            patch.object(engine, "Path", lambda *args: self),
            patch.object(engine, "own_handles", lambda explicit: set()),
            patch.object(engine, "time", clock),
            patch.object(engine.live, "read_frame", parse),
        ):
            engine.scan_frames(stop, publish, 13, None, "", lambda *args: self)
        assert self.closed == 1
        return self


def test_filter():
    good = Source("00000480Sync", 98)
    invalid = [
        Source("TempSync"), Source("１２Sync"), Source("640Sync", body=b""),
        Source("641Sync", mode=S_IFDIR), Source("642Sync", mode=S_IFLNK),
        Source("643Sync", mode=None), Source("644Sync"), Source("645Sync", 72),
    ]
    invalid[-2].size = 128 * 1024**2 + 1
    s = Simulation([good, *invalid]).run()
    assert s.sent == [(100, 30)] and all(not f.reads for f in invalid)
    assert not invalid[0].stats and not invalid[1].stats
    assert good.stats == s.polls + 1 and good.reads == 1


def test_throttle():
    for flood in (False, True):
        f = Source("480Sync", 100)
        s = Simulation([f], flood=flood).run()
        assert len(s.sent) == 1 and 100.28 < s.sent[0][0] <= 100.45
        assert f.reads == 1 and s.polls <= 23
        print("4 seconds", "burst" if flood else "quiet", s.polls, s.sent)
    f = Source("480Sync", body=b"bad")
    s = Simulation([f], duration=8).run()
    assert 1 < len(s.decode) <= 6 and not s.sent
    print("8 seconds broken", s.polls, len(s.decode))
    # 失败后的大小改变，即便时间戳不变也要重新读取。
    s = Simulation([f])
    def grow():
        if s.now > 101.1:
            f.body = b"good"
            f.size = len(f.body)
    s.change = grow
    s.run()
    assert len(s.sent) == 1 and 101.1 < s.sent[0][0] < 101.5
    # 无变化的读盘错误重试，不能卡住随后出现的新帧。
    f = Source("480Sync")
    def locked(_):
        raise PermissionError
    f.on_read = locked
    s = Simulation([f])
    def fresh():
        if s.now > 101.1 and len(s.files) == 1:
            s.files.append(Source("960Sync", 101.1))
    s.change = fresh
    s.run()
    assert len(s.sent) == 1 and s.sent[0][1] == 60 and 101.38 < s.sent[0][0] < 101.7


def test_recheck():
    for mode in ("size", "time", "short", "busy"):
        f = Source("480Sync")
        s = Simulation([f])
        def write(file):
            if mode == "busy":
                file.stamp += 0.001
            elif file.reads == 1:
                if mode == "size":
                    file.body += b"!"
                    file.size += 1
                elif mode == "time":
                    file.stamp = s.now
        if mode == "short":
            f.size += 1
        f.on_read = write
        s.run()
        if mode in ("short", "busy"):
            assert not s.decode and 1 < f.reads <= 23
        else:
            assert len(s.sent) == 1 and s.sent[0][0] > 100.28 and f.reads == 2


def test_stop_and_restart():
    a, b = Source("480Sync"), Source("960Sync", 100.1)
    s = Simulation([a])
    def rotate():
        if s.now >= 101:
            s.files = [a]
        elif s.now >= 100.1:
            s.files = [a,b]
    s.change = rotate
    s.run()
    assert [n for _, n in s.sent] == [30, 60] and a.reads == b.reads == 1
    assert Simulation([a]).run().sent == [(100, 30)]
    s = Simulation([a])
    s.stop_at_decode = True
    s.run()
    assert not s.sent and s.waits == 0


if __name__ == "__main__":
    test_filter()
    test_throttle()
    test_recheck()
    test_stop_and_restart()
    print("scan_frames: metadata, backoff, stability, races, interruption and session reset OK")
