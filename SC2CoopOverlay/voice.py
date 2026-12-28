"""本地短句。Tk 只排一串续句，下一波或新对局会取消它。"""

from functools import lru_cache
import hashlib
import math
import re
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


def direction_text(label):
    """Normalize a wave.lane() label into a short spoken direction."""
    text = str(label or "").strip()
    if not text or text == "红点":
        return ""
    text = re.sub(r"[（(][^）)]*[）)]", "", text)
    text = text.replace("＋", "和").replace("+", "和").replace("&", "和")
    text = text.replace("·", "").replace(" ", "")
    # 录音只念已知信息。净网的两处候选由气泡和雷达分别显示。
    if text in ("攻基地左上或右", "攻基地右或左上"):
        return "攻基地两处随机"
    if text.startswith("卫队和") and "或" in text:
        return "卫队和红点"
    return text.strip()


def direction_clip(label):
    """Return the clip name for a spoken direction, or empty for no direction."""
    text = direction_text(label)
    if not text:
        return ""
    return "dir_" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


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
        self._followups = []
        self._direction = ""
        self.busy_until = 0
        self._repeat_until = {}

    def reset(self):
        self._repeat_until.clear()
        self._cancel_keyword()
        self._direction = ""

    def _cancel_keyword(self):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None
        self._followups = []
        self.busy_until = 0

    def set_direction(self, label):
        clip = direction_clip(label)
        # 没有对应录音时让关键词直接跟在主句后面。
        self._direction = clip if clip and duration(self.folder / f"act_{clip}.wav") else ""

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
        followups = []
        if name.startswith("red_") and self._direction:
            followups.append(self._direction)
        self._direction = ""
        if keyword:
            followups.append(keyword)
        self._followups = followups
        if self._followups:
            self.pending = self.root.after(
                math.ceil(seconds * 1000) + 60, self._follow, self._followups.pop(0)
            )

    def _follow(self, keyword):
        self.pending = None
        if self.enabled():
            seconds = self._start(keyword)
            self.busy_until = max(self.busy_until, time.monotonic() + seconds)
            if self._followups:
                self.pending = self.root.after(
                    max(60, math.ceil(seconds * 1000) + 60),
                    self._follow,
                    self._followups.pop(0),
                )
