"""录像发现、后台解析与结果交付。此模块不访问 Tk，也不在未启用时启动线程。"""

import ctypes
import os
from pathlib import Path
import queue
import stat
import threading
import time

from act_replay import Cancelled, check, parse
from act_store import Store
import engine


def default_root():
    directory = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, directory) or not directory.value:
        return None
    return Path(directory.value) / "StarCraft II" / "Accounts"


def root_for(value):
    if not value:
        return default_root()
    folder = Path(value)
    if not folder.is_absolute() or folder.drive.startswith("\\\\"):
        return None
    return folder


def candidates(folder, manual, stop, since=None):
    """自动路径限定到本机资料的 Replays。自选目录允许直接选 Multiplayer。"""
    if folder is None or not folder.is_dir():
        raise FileNotFoundError("录像目录不可用")
    roots = [folder] if manual else folder.glob("*/*-S2-*-*/Replays")
    seen = set()
    rows = []
    for parent in roots:
        check(stop)
        for path, dirs, files in os.walk(parent, followlinks=False):
            check(stop)
            # 不跟随目录联接，不从用户选择的本地目录跳转到其他磁盘。
            for name in dirs[:]:
                try:
                    info = (Path(path) / name).stat(follow_symlinks=False)
                    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        dirs.remove(name)
                except OSError:
                    dirs.remove(name)
            for name in files:
                check(stop)
                if not name.casefold().endswith(".sc2replay"):
                    continue
                f = Path(path) / name
                if f in seen:
                    continue
                seen.add(f)
                try:
                    st = f.stat(follow_symlinks=False)
                    if (not stat.S_ISREG(st.st_mode) or st.st_size <= 0 or
                            (since is not None and st.st_mtime < since)):
                        continue
                    rows.append((st.st_mtime, st.st_size, f))
                except OSError:
                    continue
    return sorted(rows, key=lambda r: r[0], reverse=True)


class Jobs:
    """授权撤销、切换目录、清空或新开对局都会令既有任务失效。"""
    def __init__(self, tables, state):
        self.tables = tables
        self.store = Store(state / "act.sqlite3")
        self.messages = queue.Queue()
        self.tasks = {}
        self.enabled = False
        self.folder = self.explicit = ""

    def configure(self, enabled, folder="", explicit=""):
        if (enabled, folder, explicit) != (self.enabled, self.folder, self.explicit):
            self.cancel()
        self.enabled, self.folder, self.explicit = enabled, folder, explicit

    def cancel(self, *keys):
        for key in keys or list(self.tasks):
            flag = self.tasks.pop(key, None)
            if flag:
                flag.set()

    def drain(self):
        while True:
            try:
                key, flag, event, value = self.messages.get_nowait()
            except queue.Empty:
                break
            if self.tasks.get(key) is not flag or flag.is_set() or not self.enabled:
                continue
            if event == "done":
                self.tasks.pop(key, None)
            yield key, event, value

    def _start(self, key, run):
        if not self.enabled:
            return False
        self.cancel(key)
        flag = self.tasks[key] = threading.Event()
        folder, explicit = self.folder, self.explicit

        def send(event, data):
            if not flag.is_set():
                self.messages.put((key, flag, event, data))

        def worker():
            try:
                check(flag)
                run(send, flag, folder, explicit)
            except Cancelled:
                return
            except FileNotFoundError:
                send("error", "未找到录像目录，请手动选择")
            except ImportError:
                send("error", "缺少录像解析库，请检查程序版本")
            except Exception:
                send("error", "无法读取本地数据，请检查目录或录像")
            finally:
                send("done", None)
        threading.Thread(target=worker, name="ACT-"+key, daemon=True).start()
        return True

    def browse(self, match_id="", refresh=False):
        def job(send, stop, *_):
            send("refreshed" if refresh else "view", self.store.review(match_id, stop))
        return self._start("browse", job)

    def automatic(self, session, ended, delays=(0.5, 1.5, 3, 6, 12, 20)):
        """允许录像延迟落盘。只看对局结束附近的文件，匹配结果不唯一就拒绝。"""
        def job(send, stop, folder, explicit):
            if not session.points or not session.tags:
                send("error", "缺少双人快照，可手动导入录像")
                return
            salt = self.store.salt()
            root = root_for(folder)
            for delay in delays:
                if stop.wait(delay):
                    raise Cancelled
                rows = candidates(root, bool(folder), stop, ended - 360)
                found = {}
                for stamp, size, path in rows:
                    check(stop)
                    if stamp > ended + 90:
                        continue
                    try:
                        match = parse(path, self.tables, (), salt, session=session, stop=stop)
                    except (ImportError, Cancelled):
                        raise
                    except Exception:
                        continue
                    if match:
                        found[match.key] = match
                if len(found) > 1:
                    send("error", "有多场候选，已保留快照，请手动查看")
                    return
                if found:
                    # 复核后以录像中可归属的单位为准，不沿用缺乏出生证据的推断。
                    result = next(iter(found.values()))
                    check(stop)
                    if self.store.save(result, stop):
                        send("matched", self.store.review(result.key, stop))
                    return
            send("error", "未匹配到本局录像，保留快照")
        return self._start("match", job)

    def import_files(self, single=None):
        def job(send, stop, folder, explicit):
            if single:
                files = [Path(single)]
            else:
                files = [f for _, _, f in candidates(root_for(folder), bool(folder), stop)]
            if not files:
                send("error", "未找到录像，请手动选择目录")
                return
            handles = engine.own_handles(explicit)
            if not handles:
                send("error", "无法核对本机玩家，请检查星际资料目录")
                return
            check(stop)
            known, salt = self.store.known(), self.store.salt()
            skipped = count = 0
            choose = ""
            last = 0
            for i, path in enumerate(files, 1):
                check(stop)
                try:
                    found = parse(path, self.tables, handles, salt, stop=stop,
                                  known=known if not single else ())
                except (ImportError, Cancelled):
                    raise
                except Exception:
                    skipped += 1
                else:
                    if found:
                        if found.key not in known and self.store.save(found, stop):
                            known.add(found.key)
                            count += 1
                        if single:
                            choose = found.key
                now = time.monotonic()
                if now - last > 0.5:
                    send("progress", f"已检查 {i}/{len(files)} · 新增 {count} 局")
                    last = now
            check(stop)
            if single and not choose:
                send("error", "无法核对这份录像的地图、版本或本人身份")
                return
            send("imported", (count, skipped, len(files), choose))
        return self._start("import", job)

    def clear(self):
        self.cancel()
        def job(send, stop, *_):
            check(stop)
            self.store.clear()
            send("cleared", True)
        return self._start("clear", job)
