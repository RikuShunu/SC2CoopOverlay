"""只操作当前 Windows 用户所选正式服的额外启动参数，不控制战网或游戏。"""

import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import dataclass
import json
import msvcrt
import os
from pathlib import Path
import re
import tempfile
import uuid

ARGUMENT = "-clientapi 6119"
FIELD = "AdditionalLaunchArguments"
REGIONS = {"s2_cn": "国服", "s2": "国际服"}
kernel = ct.WinDLL("kernel32", use_last_error=True)


@dataclass(frozen=True)
class Status:
    state: str
    region: str = ""
    choices: tuple = ()


def config_path():
    base = Path(os.environ.get("APPDATA", ""))
    if not base.is_absolute():
        raise FileNotFoundError
    return base / "Battle.net" / "Battle.net.config"


def _tokens(text):
    # 只解析 Windows 引号与转义规则。没有调用 shell 或运行任何启动参数。
    if "\0" in text or "\r" in text or "\n" in text:
        raise ValueError
    shell = ct.WinDLL("shell32", use_last_error=True)
    split = shell.CommandLineToArgvW
    split.argtypes = [wt.LPCWSTR, ct.POINTER(ct.c_int)]
    split.restype = ct.POINTER(wt.LPWSTR)
    count = ct.c_int()
    argv = split("SC2.exe " + text, ct.byref(count))
    if not argv:
        raise ct.WinError(ct.get_last_error())
    try:
        return list(argv[1 : count.value])
    finally:
        kernel.LocalFree.argtypes = [wt.HANDLE]
        kernel.LocalFree.restype = wt.HANDLE
        kernel.LocalFree(argv)


def _arguments(old):
    if not isinstance(old, str):
        raise ValueError
    args = _tokens(old)
    found = [
        i
        for i, a in enumerate(args)
        if re.match(r"^[-/]{1,2}clientapi(?:$|[=:\s])", a, re.I)
    ]
    if found:
        i = found[0]
        valid = (
            len(found) == 1
            and args[i].lower() == "-clientapi"
            and args[i + 1 : i + 2] == ["6119"]
        )
        return ("ready" if valid else "conflict"), ""
    extra = (" " if old and old[-1] not in " \t" else "") + ARGUMENT
    if _tokens(old + extra) != args + ARGUMENT.split():
        return "conflict", ""  # 比如原有引号未闭合，追加后会吞掉新参数
    return "add", extra


def _unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError
        result[k] = v
    return result


_SPACE = re.compile(r"\s*")
_COLON = re.compile(r"\s*:\s*")


def _value_pos(text, start, key):
    """沿对象的直接子项找值所在的下标。跳过完整 JSON 值，避免匹配别的区服或嵌套同名字段。"""
    decode = json.JSONDecoder().raw_decode
    i = start + 1
    while True:
        i = _SPACE.match(text, i).end()
        if text[i] == "}":
            return None
        name, i = decode(text, i)
        i = _COLON.match(text, i).end()
        if name == key:
            return i
        _, i = decode(text, i)
        i = _SPACE.match(text, i).end()
        if text[i] == "}":
            return None
        i += 1


def plan(raw, region=""):
    """返回不含个人参数的状态与候选字节。只有指定的一个字符串可追加。"""
    text = raw.decode("utf-8")  # 保留 BOM、换行、缩进及原本的 JSON 转义
    start = re.match(r"^\ufeff?\s*", text).end()
    obj = json.loads(text[start:], object_pairs_hook=_unique)
    if not isinstance(obj, dict) or not isinstance(obj.get("Games"), dict):
        raise ValueError
    games = obj["Games"]
    choices = tuple(k for k in REGIONS if isinstance(games.get(k), dict))
    if not region and choices:

        def last_played(key):
            value = str(games[key].get("LastPlayed", ""))
            return int(value) if value.isdecimal() and len(value) <= 20 else 0

        region = max(choices, key=last_played)
    if region not in choices:
        return Status("missing", region, choices), None
    game = games[region]
    if any(k.lower() == FIELD.lower() and k != FIELD for k in game):
        return Status("conflict", region, choices), None
    old = game.get(FIELD, "")
    state, extra = _arguments(old)
    status = Status(state, region, choices)
    if not extra:
        return status, None
    games_at = _value_pos(text, start, "Games")
    game_at = _value_pos(text, games_at, region)
    if FIELD in game:
        field_at = _value_pos(text, game_at, FIELD)
        _, end = json.JSONDecoder().raw_decode(text, field_at)
        at = end - 1
        insert = extra
    else:
        at = game_at + 1
        space = _SPACE.match(text, at).group()
        insert = space + f'"{FIELD}": "{ARGUMENT}"' + ("," if game else "")
    candidate = text[:at] + insert + text[at:]
    game[FIELD] = old + extra
    if json.loads(candidate[start:], object_pairs_hook=_unique) != obj:
        raise ValueError
    return status, candidate.encode("utf-8")


def launcher_running():
    """只在点击或等待退出时枚举进程名，不打开进程。独立更新服务 Agent 不阻塞。"""

    class Entry(ct.Structure):
        _fields_ = [
            ("size", wt.DWORD),
            ("usage", wt.DWORD),
            ("pid", wt.DWORD),
            ("heap", ct.c_size_t),
            ("module", wt.DWORD),
            ("threads", wt.DWORD),
            ("parent", wt.DWORD),
            ("priority", wt.LONG),
            ("flags", wt.DWORD),
            ("name", wt.WCHAR * 260),
        ]

    snap = kernel.CreateToolhelp32Snapshot
    snap.argtypes = [wt.DWORD, wt.DWORD]
    snap.restype = wt.HANDLE
    handle = snap(2, 0)
    if handle == wt.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    entry = Entry()
    entry.size = ct.sizeof(entry)
    try:
        step = kernel.Process32FirstW
        while True:
            step.argtypes = [wt.HANDLE, ct.POINTER(Entry)]
            step.restype = wt.BOOL
            if not step(handle, ct.byref(entry)):
                if ct.get_last_error() == 18:  # ERROR_NO_MORE_FILES
                    return False
                raise ct.WinError(ct.get_last_error())
            if entry.name.casefold() in {
                "battle.net.exe",
                "battle.net launcher.exe",
                "battle.net beta.exe",
                "battle.net helper.exe",
            }:
                return True
            step = kernel.Process32NextW
    finally:
        kernel.CloseHandle(wt.HANDLE(handle))


def _guard(path):
    # 允许只读和重命名，不与其他写入者共享原文件。
    op = kernel.CreateFileW
    op.restype = wt.HANDLE
    op.argtypes = [
        wt.LPCWSTR,
        wt.DWORD,
        wt.DWORD,
        ct.c_void_p,
        wt.DWORD,
        wt.DWORD,
        wt.HANDLE,
    ]
    handle = op(str(path), 0x80000000, 1 | 4, None, 3, 0, None)
    if handle == wt.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(wt.HANDLE(handle))
        raise
    return os.fdopen(fd, "rb")


def _commit(path, raw, updated):
    replace = kernel.ReplaceFileW
    replace.argtypes = [
        wt.LPCWSTR,
        wt.LPCWSTR,
        wt.LPCWSTR,
        wt.DWORD,
        ct.c_void_p,
        ct.c_void_p,
    ]
    replace.restype = wt.BOOL
    backup = path.with_name(f"{path.name}.sc2coop-{uuid.uuid4().hex}.bak")
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".sc2coop-", delete=False)
    try:
        with tmp:
            tmp.write(updated)
            tmp.flush()
            os.fsync(tmp.fileno())
        with _guard(path) as current:
            if current.read() != raw or not os.path.samestat(
                os.fstat(current.fileno()), path.stat()
            ):
                return "changed"
            if launcher_running():
                return "waiting"
            if not replace(str(path), tmp.name, str(backup), 0, None, None):
                err = ct.get_last_error()
                # ReplaceFileW 在特定失败情形下可能已把原文件移至备份位置。
                if not path.exists() and backup.exists():
                    backup.rename(path)
                raise ct.WinError(err)
        if path.read_bytes() != updated or backup.read_bytes() != raw:
            return "verify"
        return "saved"
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def check(region="", *, apply=False):
    """每次点击、等待结束时都重读文件。状态查询、已配置及端口冲突均无写操作。"""
    try:
        path = config_path()
        if path.is_symlink() or path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError
        raw = path.read_bytes()
        status, candidate = plan(raw, region)
        if not apply or not region or candidate is None:
            return status
        state = "waiting" if launcher_running() else _commit(path, raw, candidate)
        return Status(state, region, status.choices)
    except FileNotFoundError:
        return Status("missing", region)
    except (ValueError, RecursionError):
        return Status("invalid", region)
    except OSError:
        return Status("busy", region)
