"""完整面板的 ACT 页与对局生命周期。后台不碰 Tk，主线程不解码录像。"""

from pathlib import Path
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from act_demo import sample
from act_jobs import Jobs
from act_live import Session
from act_model import LIVE, LIVE_ROWS, NOTICE, REPLAY
from act_store import Review
from act_strip import Strip
import engine

PANEL, SOFT, WHITE = "#142338", "#1c3047", "#eef6ff"
DIM, MINT, GOLD = "#a6bcd1", "#65e5d8", "#ffce80"
FONT = "Microsoft YaHei UI"


class Panel:
    def __init__(self, app):
        self.app = app
        self.jobs = Jobs(app.data, engine.STATE)
        self.capture = threading.Event()
        self.session = Session()
        self.strip = Strip()
        self.window = self.latest = self.preview = None
        self.toggles = {}
        self._save_background = None

    @property
    def sandbox(self):
        a = self.app
        return a.demo or a.args.test or a.args.no_save

    def build(self, parent):
        a, p = self.app, self.app.px
        def heading(name):
            a._txt(parent, name, WHITE, 10, True).pack(anchor="w", pady=(p(5),p(4)))
        def row():
            f = a._frame(parent,PANEL)
            f.pack(fill="x", pady=(0,p(3)))
            return f
        def button(f, caption, call, ink=MINT):
            b = a._btn(f, caption, call, SOFT, ink, pady=p(5), padx=p(4))
            b.pack(side="left", padx=1, fill="x", expand=True)
            return b

        heading("双人统计   /   ACT")
        for key,desc,hint in (
            ("act_live","局内小面板","、".join(row.label for row in LIVE_ROWS)),
            ("act_summary","战后自动复盘","返回菜单时打开，未读录像时只看快照"),
            ("act_replays","读取本地录像","自动核对本局，开启历史数据和队友备注"),
        ):
            f = row()
            self.toggles[key] = a._btn(f, "关闭", lambda k=key:self.toggle(k),
                                       SOFT,DIM,width=5,padx=p(3),pady=p(4))
            self.toggles[key].pack(side="right",padx=p(8),pady=p(5))
            a._txt(f,desc,WHITE,9,True).pack(anchor="w",padx=p(9),pady=(p(5),0))
            a._txt(f,hint,DIM,8).pack(anchor="w",padx=p(9),pady=(0,p(5)))
            if key == "act_live":
                self._background_row(row())
        heading("本地录像")
        self.directory = a._txt(parent,"",DIM,8)
        self.directory.pack(fill="x",pady=(0,p(5)))
        f = row()
        self.pick_button = button(f,"选目录",self.pick)
        self.reset_button = button(f,"恢复自动",lambda:self.set_folder(""))
        self.one_button = button(f,"打开一局",self.open_file)
        self.import_button = button(f,"导入历史",self.do_import)
        self.status = a._txt(parent,"",GOLD,8,wraplength=p(348))
        self.status.pack(fill="x",pady=(p(4),p(6)))
        f = row()
        self.review_button = button(f,"本局复盘",self.open_latest)
        self.history_button = button(f,"最新录像",lambda:self.browse(""))
        button(f,"查看示例",lambda:self.show(sample()),WHITE)
        self.clear_button = button(f,"清空本机统计",self.clear,DIM)
        a._txt(parent,NOTICE,GOLD,8,wraplength=p(350)).pack(anchor="w",pady=(p(7),p(2)))
        a._txt(parent,"同名免费兵可能混入原始战损，来源待核时不比交换比。\n只在本机处理，不上传录像。关掉读取会停止解析。",
               DIM,8,wraplength=p(352)).pack(anchor="w")
        self.configure()

    def _background_row(self, f):
        a, p = self.app, self.app.px
        value = a.cfg["act_background"]
        a._txt(f,"底色不透明度",DIM,8).pack(side="left",padx=p(9))
        self.bg_reset = a._btn(f,"默认",lambda:self.bg_scale.set(engine.DEFAULTS["act_background"]),
                               SOFT,MINT,pady=p(2),padx=p(5))
        self.bg_reset.pack(side="right",padx=p(8),pady=p(3))
        self.bg_value = a._txt(f,f"{value}%",WHITE,9,True,width=5)
        self.bg_value.pack(side="right")
        self.bg_scale = tk.Scale(f,from_=0,to=100,resolution=5,orient="horizontal",
                                 showvalue=False,sliderlength=p(14),width=p(10),length=p(95),
                                 bg=MINT,troughcolor="#35516b",activebackground=WHITE,
                                 bd=0,highlightthickness=1,highlightbackground=PANEL,
                                 highlightcolor=MINT,sliderrelief="flat")
        self.bg_scale.set(value)
        self.bg_scale.configure(command=self._set_background)
        self.bg_scale.pack(side="left",fill="x",expand=True,padx=(0,p(5)))

    def _set_background(self, value):
        n = int(value)
        a = self.app
        if n == a.cfg["act_background"]:
            return
        a.cfg["act_background"] = n
        self.bg_value.configure(text=f"{n}%")
        # Strip.update 会在下一次界面刷新时重画。滑动时不重置采集会话、不连续写盘。
        if a.demo:
            return
        if self._save_background is not None:
            a.root.after_cancel(self._save_background)
        self._save_background = a.root.after(350, self._flush_background)

    def _flush_background(self):
        self._save_background = None
        self.app._save_settings()

    def configure(self):
        a = self.app
        # 退出演示会复原配置，滑块和百分比也要回到对局设置。
        value = a.cfg["act_background"]
        if self.bg_scale.get() != value:
            self.bg_scale.set(value)
            self.bg_value.configure(text=f"{value}%")
        if any(a.cfg.get(k) for k in self.toggles) and not a.demo:
            self.capture.set()
        else:
            self.capture.clear()
            self.session = Session()
        allowed = a.cfg.get("act_replays") is True and not self.sandbox
        self.jobs.configure(allowed, a.cfg.get("act_folder",""), a.cfg.get("local_handle",""))
        if not allowed and self.latest and self.latest.current.source == REPLAY:
            self.latest = None
        if not allowed and self.window and self.window.match.source == REPLAY:
            self.window.close()
        if not a.cfg.get("act_live"):
            self.strip.hide()
        self.refresh()
        if self.sandbox:
            self.notice("预览模式 · 不读取真实录像，不写入历史")
        elif not allowed:
            self.notice("未读取录像 · 可单独开启局内或战后面板")
        elif not self.jobs.tasks:
            self.notice("等待本局结束 · 以往的录像可手动导入")

    def refresh(self):
        a = self.app
        for key, button in self.toggles.items():
            val = a.cfg[key]
            button.configure(text="开启" if val else "关闭", bg="#19554f" if val else SOFT,
                             fg=MINT if val else DIM,
                             state="disabled" if key=="act_replays" and self.sandbox else "normal")
        folder = a.cfg["act_folder"]
        label = "自动 · Windows 文档下的星际录像目录" if not folder else "自选 · " + (
            folder if len(folder)<36 else "…" + folder[-34:])
        self.directory.configure(text=label)
        busy = "import" in self.jobs.tasks
        use = self.jobs.enabled and not a.in_game and not busy and "clear" not in self.jobs.tasks
        for b in (self.pick_button,self.reset_button,self.one_button,self.clear_button,self.history_button):
            b.configure(state="normal" if use else "disabled")
        self.import_button.configure(text="停止导入" if busy else "导入历史",
                                     state="normal" if use or busy else "disabled")
        self.review_button.configure(state="normal" if self.latest and not a.in_game else "disabled")

    def notice(self, message):
        self.status.configure(text=message)

    def toggle(self, key):
        if key == "act_replays" and self.sandbox:
            return
        self.app.cfg[key] = not self.app.cfg[key]
        self.configure()
        self.app._save_settings()
        if key == "act_live":
            self.tick()

    def set_folder(self, folder):
        if not self.jobs.enabled:
            return
        self.app.cfg["act_folder"] = folder
        self.configure()
        self.app._save_settings()

    def pick(self):
        folder = filedialog.askdirectory(parent=self.app.root, mustexist=True, title="选择本机录像文件夹")
        if folder:
            self.set_folder(folder)

    def open_file(self):
        if not self.jobs.enabled:
            return
        path = filedialog.askopenfilename(parent=self.app.root,title="打开一局本机合作录像",
                                         filetypes=[("星际争霸 II 录像","*.SC2Replay")])
        if path:
            self.do_import(Path(path))

    def do_import(self, path=None):
        if "import" in self.jobs.tasks:
            self.jobs.cancel("import")
            self.notice("已停止导入，保留已完成的统计")
        elif self.jobs.enabled and not self.app.in_game:
            self.jobs.cancel("browse")
            self.jobs.import_files(path)
            self.notice("正在检查本地录像…")
        self.refresh()

    def clear(self):
        if self.jobs.enabled and messagebox.askyesno("清空本机统计",
                "将清空本机 ACT 历史和所有队友备注。游戏录像不会被删除。", parent=self.app.root):
            if self.window:
                self.window.close()
            self.latest = None
            self.jobs.clear()
            self.refresh()

    def begin(self):
        self.jobs.cancel("match","import","browse")
        self.session = Session()
        if self.window:
            self.window.close()
        self.strip.hide()
        self.preview = sample().current.points[-1] if self.app.demo else None
        self.configure()

    def observe(self, frame):
        if not self.capture.is_set() or not getattr(frame, "act", None):
            return
        a = self.app
        if self.session.observe(frame,a.current_map,a.active_schedule().get("events",())):
            self.notice("双人计分已同步 · 游戏时间 " + engine.fmt_time(frame.t))

    def finish(self):
        self.strip.hide()
        self.preview = None
        if self.app.demo:
            return
        session, self.session = self.session, Session()
        report = session.snapshot()
        self.latest = Review(report) if report else None
        if self.jobs.enabled and report:
            self.jobs.automatic(session, time.time())
            self.notice("正在后台核对本局录像…")
        elif self.capture.is_set():
            self.notice("已保留本局快照" if report else "本局缺少可核对的双人快照")
        if self.latest and self.app.cfg["act_summary"]:
            self.show(self.latest)
        self.refresh()

    def open_latest(self):
        if not self.latest:
            return
        if self.jobs.enabled and self.latest.current.key:
            self.browse(self.latest.current.key)
        else:
            self.show(self.latest)

    def browse(self, key):
        if self.jobs.browse(key):
            self.notice("正在加载历史…")

    def save_note(self, match, value):
        if self.jobs.enabled and match.source == REPLAY and match.key:
            try:
                from dataclasses import replace
                value = self.jobs.store.note(match,value)
                if self.latest and self.latest.current.key == match.key:
                    self.latest = replace(self.latest,note=value)
                return value
            except Exception:
                self.app.logger.exception("保存队友备注失败")

    def _closed(self):
        self.window = None
        self.jobs.cancel("browse")

    def show(self, view, preserve=False):
        from act_review import ReviewWindow
        if self.window:
            self.window.load(view,preserve)
            self.window.top.deiconify()
            self.window.top.lift()
        else:
            self.window = ReviewWindow(self.app,view,self.browse,self.save_note,self._closed)

    def _event(self, key, kind, value):
        if kind in ("progress","error"):
            self.notice(value)
        elif kind == "cleared":
            self.notice("本机统计和队友备注已清空")
        elif kind == "imported":
            count, skipped, total, selected = value
            self.notice(f"新增 {count} 局 · 已有 {total-skipped-count} 局 · 跳过 {skipped} 局")
            if selected:
                self.browse(selected)
            elif self.window and self.window.match.key:
                self.jobs.browse(self.window.match.key, refresh=True)
        elif kind == "refreshed" and value:
            if self.window and self.window.match.key == value.current.key:
                self.window.load(value, preserve=True)
        elif kind == "matched" and value:
            old = self.latest
            self.latest = value
            self.notice("已匹配本局录像，战损已按可核对的来源更新")
            if self.window and old and self.window.match is old.current:
                self.show(value,True)
        elif kind == "view":
            if value:
                self.notice("已加载本地复盘")
                self.show(value)
            else:
                self.notice("还没有本地统计，可先导入历史")

    def tick(self):
        if self.jobs.tasks or not self.jobs.messages.empty():
            for key, kind, value in self.jobs.drain():
                self._event(key,kind,value)
                if kind == "done":
                    self.refresh()
        point = self.session.points[-1] if self.session.points else self.preview
        self.strip.update(self.app,point)

    def close(self):
        if self._save_background is not None:
            self.app.root.after_cancel(self._save_background)
            self._save_background = None
        self.jobs.cancel()
        self.capture.clear()
        self.strip.close()
        if self.window:
            self.window.close()
