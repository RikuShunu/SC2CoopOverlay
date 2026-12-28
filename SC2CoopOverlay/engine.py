"""Local game data, timing and ownership. No dependency on the old executable."""

import os, sys, json, re, time, tempfile, subprocess, ctypes, http.client
from pathlib import Path
import balance, live
from dataclasses import dataclass
from release_version import VERSION

BASE_DIR = Path(__file__).resolve().parent
DATA = BASE_DIR / "data"
PROFILE = "public"
APP_TITLE = f"SC2 合作助手 · {VERSION}"
STATE = Path(os.environ["LOCALAPPDATA"]) / "SC2CoopAssistant" / PROFILE
SCRIPT = str(DATA / "ocr_windows.ps1")
ocr = sys.modules[__name__]


def _powershell():
    return str(
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )


def config_path():
    return STATE / "settings.json"


DEFAULTS = dict(
    commander="Artanis",
    prestige=0,
    pet_zoom=100,
    pet_actor=100,
    pet_gauge=100,
    pet_bubble=100,
    persistent_bubble=True,
    wave_radar=True,
    act_replays=False,
    act_live=False,
    act_background=45,
    act_summary=False,
    act_folder="",
    train_alerts=True,
    auto_mutators=True,
    artanis_medals=True,
    lead_seconds=balance.WAVE_LEAD,
    upgrade_interval=240,
    suggest_first=False,
    sound=True,
    voice=True,
    auto_commander=True,
    auto_enemy=True,
    auto_army=True,
    auto_upgrades=True,
    local_handle="",
    ocr_auto=True,
    ocr_interval=3.0,
    alpha=0.96,
    window_x=None,
    window_y=None,
    collapsed=False,
    locked=False,
)


def fmt_time(t):
    s = max(0, int(t))
    return f"{s // 60:02}:{s % 60:02}"


def extract_tier(meta):
    return (re.search(r"\bT[1-7]\b", meta) or [""])[0]


def pretty_comp_name(c):
    return c["race_zh"] + " · " + c["zh"]


def summarize_wave(e):
    meta = e.get("meta", "")
    return " · ".join(filter(None, (e["label"], extract_tier(meta))))


def read(name):
    return json.loads((DATA / (name + ".json")).read_text("utf-8-sig"))


class Tables:
    def __init__(self):
        self.commanders = read("commanders")["commanders"]
        self.comps = read("comps")["comps"]
        self.commander_by_id = {c["id"]: c for c in self.commanders}
        self.comp_by_id = {c["id"]: c for c in self.comps}
        # 两名玩家不参与匹配，只看关卡 NPC 的槽位和游戏内名称。
        source = read("map_rules")
        self.rules = {
            title: {
                "total": row["slots"],
                "checks": [(int(slot), source["actors"][npc]) for slot, npc in row["npcs"].items()],
            }
            for title, row in source["missions"].items()
        }
        self.upgrade_rules = read("upgrade_rules")["rules"]
        self.weights = read("enemy_comp_weights")["compositions"]
        self.schedules = read("schedules")["maps"]
        self.shifts = {}
        for name, sch in self.schedules.items():
            for e in sch["events"]:
                e["kind"] = "wave" if e["wave"] else "event"
                e["base"] = e["t"]

    def resolve_map(self, name):
        name = {
            "升格之恋": "升格之链",
            "往日神庙": "往日神庙-A",
        }.get(name, name)
        # 地图标题和对战槽位只标识关卡，不能证明本局选了哪一路。
        return name if name == "虚空撕裂" or name in self.schedules else ""

    def map_names_for_ui(self):
        return list(self.schedules)

    def detect(self, players):
        names = [p.get("name", "") if isinstance(p, dict) else str(p) for p in players]
        for k, v in self.rules.items():
            if len(names) == v["total"] and all(
                i < len(names) and names[i] in opts for i, opts in v["checks"]
            ):
                return self.resolve_map(k)
        return ""

    def enemy_tier(self, cid, tier):
        return self.weights.get(cid, {}).get("tiers", {}).get(tier)

    def shift(self, k, delta):
        if k not in self.schedules or k == "亡者之夜":
            return
        delta = min(90, max(-90, int(delta)))
        self.shifts[k] = delta
        for e in self.schedules[k]["events"]:
            e["t"] = max(0, e["base"] + delta)

    def reset(self):
        for k in list(self.shifts):
            self.shift(k, 0)
        self.shifts.clear()


@dataclass
class GameSnapshot:
    display_time: float
    map_hint: str = ""
    players: tuple = ()
    in_game: bool = True


def fetch(route):
    conn = http.client.HTTPConnection("127.0.0.1", 6119, timeout=0.65)
    try:
        conn.request("GET", route)
        r = conn.getresponse()
        if r.status != 200:
            raise ValueError("status")
        return json.loads(r.read(262144))
    finally:
        conn.close()


def read_game():
    try:
        ui = fetch("/ui")
    except (ValueError, http.client.HTTPException):
        ui = {}
    if ui.get("activeScreens"):
        return GameSnapshot(0, in_game=False)
    try:
        g = fetch("/game")
    except ValueError:
        g = fetch("/game/")
    if not isinstance(g, dict) or not isinstance(g.get("players"), list):
        raise ValueError("游戏接口缺少玩家列表")
    players = tuple(g["players"])
    if any(not isinstance(p, dict) for p in players):
        raise ValueError("游戏接口玩家记录不完整")
    active = (
        bool(players)
        and not g.get("isReplay", False)
        and any(
            str(p.get("result", "Undecided")).lower() in ("undecided", "unknown", "")
            for p in players[:2]
        )
    )
    if active and type(g.get("displayTime")) not in (int, float):
        raise ValueError("游戏接口缺少时钟")
    return GameSnapshot(
        float(g.get("displayTime", 0)),
        g.get("mapName") or g.get("map") or "",
        players,
        active,
    )


def own_handles(explicit=""):
    if explicit:
        return {explicit} if re.fullmatch(r"\d+-S2-\d+-\d+", explicit) else set()
    s = ctypes.create_unicode_buffer(1024)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, s)
    base = Path(s.value) / "StarCraft II/Accounts"
    return {
        d.name
        for d in base.glob("*/*-S2-*-*")
        if d.is_dir() and re.fullmatch(r"\d+-S2-\d+-\d+", d.name)
    }


def frame_evidence(raw, handles, known, rules):
    """兼容旧的三元组接口，只返回结构化记录中已完成的等级。"""
    from types import SimpleNamespace

    tables = SimpleNamespace(commander_by_id=known, upgrade_rules=rules, comps=[])
    frame = live.read_frame(raw, handles, tables, 0)
    return frame.cid, {k: v.done for k, v in (frame.lines or {}).items()}, frame.status


def scan_frames(stop, send, token, tables, explicit, watch, act_enabled=None):
    from stat import S_ISREG

    handles = own_handles(explicit)
    folder = Path(os.environ["LOCALAPPDATA"]) / "Temp/StarCraft II"
    started = time.time() - 27
    published = set()
    failed = None
    backoff = retry_at = 0

    def candidates():
        for p in folder.glob("TempKeyFrameP*/*Sync"):
            if stop.is_set():
                return
            if not re.fullmatch(r"[0-9]+Sync", p.name):
                continue
            try:
                info = p.stat(follow_symlinks=False)
            except OSError:
                continue
            if (
                S_ISREG(info.st_mode)
                and 0 < info.st_size <= 128 * 1024**2
                and info.st_mtime_ns / 1e9 >= started
            ):
                yield info.st_mtime_ns, p, info.st_size

    def decode(stamp, p, size):
        # 限制实际读取长度。即使文件在首次 stat 后继续长大，也不解析半帧。
        with p.open("rb") as stream:
            blob = stream.read(size + 1)
        after = p.stat(follow_symlinks=False)
        if (len(blob) != size or not S_ISREG(after.st_mode)
                or after.st_size != size or after.st_mtime_ns != stamp):
            raise ValueError("关键帧仍在写入")
        if not stop.is_set():
            if act_enabled is not None and act_enabled.is_set():
                return live.read_frame(blob, handles, tables, int(p.name[:-4]) / 16, act=True)
            return live.read_frame(blob, handles, tables, int(p.name[:-4]) / 16)

    waiter = watch(stop, str(folder / "TempKeyFrameP*/*Sync"))
    try:
        while not stop.is_set():
            scan_at = time.monotonic()
            delay = 1.05
            current = None
            try:
                current = max(candidates(), default=None)
                if current and current not in published and not stop.is_set():
                    age = time.time() - current[0] / 1e9
                    if age <= 0.28:
                        # 写入通知常早于稳定门槛，主动预约复查，无需再等整轮。
                        delay = min(delay, max(0.04, 0.29 - age))
                    elif current != failed or scan_at >= retry_at:
                        frame = decode(*current)
                        if getattr(frame, "clock_conflict", False):
                            raise ValueError("关键帧时钟和文件帧号不一致")
                        if not stop.is_set():
                            published.add(current)
                            send(("live", token, frame))
            except (OSError, ValueError):
                if current:
                    # 只对未变化的失败文件退避。新文件、新大小或新时间戳不受影响。
                    backoff = min(4, backoff * 2) if current == failed else 0.5
                    failed, retry_at = current, time.monotonic() + backoff
                    delay = min(delay, 0.29)
            if stop.is_set():
                break
            waiter.wait(delay)
            # ChangeWait 监听整个临时目录树。合并无关写入引起的连续唤醒。
            pause = scan_at + 0.20 - time.monotonic()
            if delay >= 1 and pause > 0:
                stop.wait(pause)
    finally:
        waiter.close()


def read_enemy(comps):
    from PIL import ImageGrab, ImageOps
    import re

    w, h = (
        ctypes.windll.user32.GetSystemMetrics(0),
        ctypes.windll.user32.GetSystemMetrics(1),
    )
    with tempfile.TemporaryDirectory(prefix="coop_tip_") as tmp:
        src = Path(tmp) / "tip.png"
        out = Path(tmp) / "out.txt"
        img = ImageGrab.grab(bbox=(int(w * 0.58), int(h * 0.36), w, h))
        img = ImageOps.autocontrast(img.convert("L"))
        img.resize((int(img.width * 1.5), int(img.height * 1.5))).save(src)
        subprocess.run(
            [
                _powershell(),
                "-NoProfile",
                "-NonInteractive",
                "-File",
                SCRIPT,
                str(src),
                str(out),
            ],
            creationflags=0x08000000,
            timeout=6,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        line = re.sub(r"\s+", "", out.read_text("utf-8-sig")).lower()
        hits = [
            c
            for c in comps
            if c["zh"] in line or c["id"].lower().replace(" ", "") in line
        ]
        return hits[0]["id"] if len(hits) == 1 else ""
