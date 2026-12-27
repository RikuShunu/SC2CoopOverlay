"""本地短句。Tk 只排一个续句，下一波或新对局会取消它。"""

from functools import lru_cache
import math
import time
import wave
import winsound

# 各条线依旧分别更新气泡。相同的通用提示只在听得见的短时间内合并。
GENERIC_REMINDERS = {"upgrade_soon", "upgrade_idle", "upgrade_any"}
REPEAT_SECONDS = 5.0


def wave_clips(kind, remaining, report):
    """时间取当前波。迟进游戏、提前量自定义时，避免把别的数字读成十五秒。"""
    if kind == "red_soon" and math.ceil(remaining) != 15:
        kind = "red_near"
    if report.detection:
        return kind, "kw_both" if report.spread else "kw_stealth"
    return kind, "kw_spread" if report.spread else ""


@lru_cache(maxsize=64)
def duration(path):
    try:
        with wave.open(str(path), "rb") as f:
            return f.getnframes() / f.getframerate()
    except (OSError, EOFError, wave.Error):
        return 0


class Player:
    def __init__(self, root, folder, enabled):
        self.root, self.folder, self.enabled = root, folder, enabled
        self.pending = None
        self.busy_until = 0
        self._repeat_until = {}

    def reset(self):
        self._repeat_until.clear()
        self._cancel_keyword()

    def _cancel_keyword(self):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None
        self.busy_until = 0

    def _start(self, name):
        path = self.folder / f"act_{name}.wav"
        seconds = duration(path)
        if seconds:
            try:
                winsound.PlaySound(
                    str(path),
                    winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
                return seconds
            except (RuntimeError, OSError):
                pass
        return 0

    def play(self, name, keyword=""):
        if not self.enabled():
            return
        now = time.monotonic()
        if now < self._repeat_until.get(name, 0):
            return
        if not name.startswith("red_") and (
            self.pending is not None or now < self.busy_until
        ):
            return False  # 可在短提示有效期内再尝试。关闭或缺文件则不重试。
        self._cancel_keyword()
        seconds = self._start(name)
        if not seconds:
            return
        if name in GENERIC_REMINDERS:
            self._repeat_until[name] = now + REPEAT_SECONDS
        self.busy_until = time.monotonic() + max(1.8, seconds)
        if keyword:
            self.pending = self.root.after(
                math.ceil(seconds * 1000) + 60, self._follow, keyword
            )

    def _follow(self, keyword):
        self.pending = None
        if self.enabled():
            seconds = self._start(keyword)
            self.busy_until = max(self.busy_until, time.monotonic() + seconds)
