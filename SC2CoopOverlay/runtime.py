import waveclock
import train_clock
import launch_clock
import molten_clock
import void_clock
import temple_clock
import radar_window
import act_panel
import ascension
import desktop, tray
import ctypes as ct
from ctypes import wintypes as wt
import os, json, time, queue, threading, logging
import tkinter as tk
from tkinter import ttk
import voice
import engine as m
from ui import BG, FONT, pool

u = ct.windll.user32
u.GetForegroundWindow.restype = wt.HWND
u.GetParent.argtypes = [wt.HWND]
u.GetParent.restype = wt.HWND
u.GetWindowLongW.argtypes = [wt.HWND, ct.c_int]
u.SetWindowLongW.argtypes = [wt.HWND, ct.c_int, ct.c_long]


class Runtime:
    """窗口、热键、输入事件和对局生命周期。后台线程通过 inbox 传值，只有 Tk 主线程写界面。"""

    def __init__(self, args, tables, cfg):
        self.args = args
        self.data = tables
        self.cfg = cfg
        self.logger = logging.getLogger("coop")
        self.root = tk.Tk()
        r = self.root
        r.withdraw()
        r.title(m.APP_TITLE)
        r.overrideredirect(True)
        r.configure(bg=BG)
        r.attributes("-topmost", True, "-alpha", cfg["alpha"])
        self.scale = max(1, r.winfo_fpixels("1i") / 96)
        self.demo = self.demo_silent = args.demo
        self.hotkey_map = {}
        self.hotids = {}
        self._closing = self.in_game = self.manual_map = self.ocr_busy = False
        self._ocr_token = self._sync_token = 0
        self.current_map = ""
        self.api_status = "等待连接"
        self.game_time = 0
        self._sync_commander_id = ""
        self._sync_commander_applied = False
        self.sync_status = "等待新关键帧"
        self.sync_lines = set()
        self._last_pref = ""
        self._last_prestige_index = 0
        self.track_levels = {}
        self.track_marks = {}
        self.ad_alerted = {}
        self.alerted = set()
        self.wave_state = "none"
        self.current_wave_event = None
        self.inbox = queue.Queue()
        self.stop = threading.Event()
        self.sync_stop = threading.Event()
        self._last_exit = -1
        self._speaker = voice.Player(self.root, m.DATA / "voice", self._voice_enabled)
        self._radar = radar_window.Satellite()
        self._act = act_panel.Panel(self)
        self._cursor = None
        self._stable = self._scanned = time.monotonic()
        self.reset_readings()
        self._build_ui()
        self._select_from_config()
        self._refresh_map_controls()
        self._refresh_upgrade_controls()
        self._refresh_recommendation()

        self._tray_retry = 0
        self.tray = None
        if not args.test:
            try:
                self.tray = tray.Tray()
            except Exception:
                self.logger.exception("无法创建托盘图标")
        self._register_keys()
        r.update_idletasks()
        x = cfg.get("window_x")
        y = cfg.get("window_y")
        self.launch = desktop.fit(
            int(x) if x is not None else r.winfo_screenwidth() - self.px(410),
            int(y) if y is not None else self.px(35),
            self.px(390),
            r.winfo_reqheight(),
        )
        self._positions = {False: self.launch}
        if type(cfg.get("pet_x")) is int and type(cfg.get("pet_y")) is int:
            self._positions[True] = cfg["pet_x"], cfg["pet_y"]
        r.geometry("+%d+%d" % self.launch)
        r.update_idletasks()
        self._fit_height()
        r.protocol("WM_DELETE_WINDOW", self.shutdown)
        r.deiconify()
        r.update_idletasks()
        r.geometry("+%d+%d" % self.launch)
        r.update_idletasks()
        self._window_style(initial=True)
        if self.demo:
            self.enter_demo()
        elif not args.test:
            threading.Thread(target=self._poll, daemon=True).start()
        if not args.test:
            r.after(70, self.tick)

    def px(self, n):
        return int(round(n * self.scale))

    def _label(self, parent, text, **kw):
        return tk.Label(
            parent,
            text=text,
            **dict(dict(bd=0, anchor="w", justify="left", padx=0, pady=0), **kw),
        )

    def _button(self, parent, text, command, **kw):
        return tk.Button(
            parent,
            text=text,
            command=command,
            **dict(
                dict(
                    cursor="hand2",
                    relief="flat",
                    bd=0,
                    highlightthickness=0,
                    font=(FONT, 9),
                    padx=self.px(6),
                    pady=self.px(2),
                ),
                **kw,
            ),
        )

    def _combo(self, parent, var, values, width, on_change=None):
        box = ttk.Combobox(
            parent,
            values=values,
            width=width,
            textvariable=var,
            state="readonly",
            font=(FONT, 9),
        )
        box.bind(
            "<<ComboboxSelected>>",
            lambda e: (box.selection_clear(), (on_change or self._on_combo_changed)()),
        )
        return box

    def _drag_start(self, e):
        self._dx = e.x_root - self.root.winfo_x()
        self._dy = e.y_root - self.root.winfo_y()

    def _drag_move(self, e):
        if self.locked or not hasattr(self, "_dx"):
            return
        r = self.root
        x, y = desktop.fit(
            e.x_root - self._dx,
            e.y_root - self._dy,
            r.winfo_width(),
            r.winfo_height(),
            (e.x_root, e.y_root),
        )
        self._positions[self.collapsed] = (x, y)
        r.geometry(f"+{x}+{y}")

    def can_unlock(self):
        return bool(
            (self.tray and self.tray.available)
            or (
                self._shortcuts
                and "lock" in self.hotkey_map
                and self._shortcuts.worker.is_alive()
            )
        )

    def _hide_task_button(self):
        # Explorer 未启动或托盘重建中时，在任务栏留一条退路。
        return bool(self.collapsed and self.tray and self.tray.available)

    def _window_style(self, initial=False):
        compact = self._hide_task_button()
        self._compact_style = compact
        if not desktop.style(
            self.root, self.locked, show=initial and not self.args.test, compact=compact
        ):
            self.locked = False
            desktop.style(self.root, False)
            if self.tray:
                self.tray.update(False)
        self._refresh_lock_labels()

    def _set_locked(self, locked):
        self.locked = bool(locked and self.can_unlock())
        if self.tray:
            self.tray.update(self.locked)
        self._window_style()
        if self.locked and not self.can_unlock():
            self._set_locked(False)

    def _register_keys(self):
        self._shortcuts = None
        if self.args.no_hotkeys:
            return
        self._shortcuts = desktop.Hotkeys()
        self.hotkey_map = self._shortcuts.keys
        self.hotids = self._shortcuts.ids
        labels = ["攻", "防", "穿透", "退出", "情报", "识别", "技能"]
        self.footer.configure(
            text="Ctrl + Shift  ·  "
            + "  ".join(
                labels[i - 900] + self.hotkey_map[k] for i, k in self.hotids.items()
            )
            + "  （仅列已注册）"
        )

    def _keys(self):
        if self.tray:
            if not self.tray.available and time.monotonic() >= self._tray_retry:
                self._tray_retry = time.monotonic() + 5
                self.tray.update(self.locked)
            while self.tray.actions:
                action = self.tray.actions.popleft()
                if action == "exit":
                    self.shutdown()
                    return
                self._set_locked(action == "lock")
                if action == "expand" and self.collapsed:
                    self._toggle_collapsed()
                if not self.locked:
                    self.root.deiconify()
                    self.root.lift()
                    self._window_style()
        if self._compact_style != self._hide_task_button():
            self._window_style()
        if self.locked and not self.can_unlock():
            self._set_locked(False)
        elif self.locked:
            self._refresh_lock_labels()
        if not self._shortcuts:
            return
        while not self._shortcuts.queue.empty():
            k = self._shortcuts.queue.get()
            if k == "exit":
                self.shutdown()
                return
            if k == "lock":
                self._set_locked(not self.locked)
            if k == "advice":
                self._open_intel()
            if k == "ocr":
                self._ocr_manual()
            if k == "skill":
                self.quick_skill()
            if k in ("attack", "armor"):
                t = self._current_upgrade_tracks()
                if t:
                    self._mark_upgrade(t[int(k == "armor")]["id"])

    def _select_from_config(self):
        cid = self.cfg["commander"]
        c = self.data.commander_by_id.get(cid, self.data.commanders[0])
        self.commander_var.set(c["zh"])
        self._last_commander_zh = c["zh"]
        self._sync_prestige_values(c, self.cfg["prestige"])
        self._last_prestige_index = self._current_prestige_index()

    def _current_commander(self):
        return next(
            (c for c in self.data.commanders if c["zh"] == self.commander_var.get()),
            self.data.commanders[0],
        )

    def _current_comp(self):
        return next(
            (
                c
                for c in self.data.comps
                if m.pretty_comp_name(c) == self.comp_var.get()
            ),
            None,
        )

    def _current_prestige_index(self):
        return max(0, self.prestige_combo.current())

    def _sync_prestige_values(self, c, p):
        values = [
            ("P" + str(i) + " " + v["name"])
            if not v["name"].startswith("威望")
            else "P" + str(i)
            for i, v in enumerate(c["prestiges"])
        ]
        self.prestige_combo.configure(values=values)
        self.prestige_combo.current(min(int(p), len(values) - 1))

    def _on_combo_changed(self):
        c = self._current_commander()
        if c["zh"] != self._last_commander_zh:
            self._sync_prestige_values(c, self._last_prestige_index)
            self._last_commander_zh = c["zh"]
        self._last_prestige_index = self._current_prestige_index()
        self.cfg.update(commander=c["id"], prestige=self._last_prestige_index)
        self.sync_army(c["id"])
        self.changed()
        self._refresh_recommendation()

    def _current_upgrade_tracks(self):
        return self.data.upgrade_rules[self._current_commander()["id"]]["tracks"]

    def _upgrade_track_key(self, cid, tid):
        return cid + ":" + tid

    def _mark_upgrade(self, tid):
        key = self._upgrade_track_key(self._current_commander()["id"], tid)
        self.track_levels[key] = self.track_levels.get(key, 0) + 1
        self.track_marks[key] = self.game_time
        self._refresh_upgrade_controls()

    def _on_map_selected(self):
        name = self.map_var.get()
        self.manual_map = name not in ("自动识别", "往日神庙", void_clock.MAP)
        if self.manual_map:
            self.current_map = self.data.resolve_map(name)
        else:
            self.current_map = self._resolve_auto_map()
        self._map_key = None
        self._refresh_map_controls()
        self.changed()

    def _resolve_auto_map(self):
        """手选只暂时接管显示，切回自动立即恢复本局已确认的时间轴。"""
        if self._auto_map in temple_clock.GATHER:
            self._temple.auto = True
            return self._temple.branch or "往日神庙-A"
        if self._auto_map == void_clock.MAP:
            return self._thrash.branch or void_clock.MAP
        return self._auto_map

    def _toggle_branch(self):
        if self.current_map == void_clock.MAP:
            self.map_var.set(void_clock.RIGHT)
            self._on_map_selected()
            return
        for pair in (("往日神庙-A", "往日神庙-B"), ("虚空撕裂-左", "虚空撕裂-右")):
            if self.current_map in pair:
                self.map_var.set(pair[1 - pair.index(self.current_map)])
                self._on_map_selected()
                break

    def _display_route(self):
        """顶栏与选图框共用已确认的路线，复核期间不显示内部暂用的旧线。"""
        name = self.current_map
        if self.manual_map:
            return name, "手选"
        if name.startswith("往日神庙"):
            if self._temple.checking:
                return "往日神庙", "复核中"
            if self._temple.auto and not self._temple.branch:
                return "往日神庙", "待分支"
        if name in void_clock.BRANCHES and self._thrash.checking:
            return void_clock.MAP, "复核中"
        if name == void_clock.MAP:
            return name, "待分支"
        return name, "自动"

    def _refresh_map_controls(self):
        name, note = self._display_route()
        self.map_var.set(name or "自动识别")
        if self.current_map.startswith(("往日神庙", "虚空撕裂")):
            if not self.branch_btn.winfo_manager():
                self.branch_btn.pack(side="right")
        else:
            self.branch_btn.pack_forget()
        self.branch_btn.configure(
            state="normal"
            if self.current_map.startswith(("往日神庙", "虚空撕裂"))
            else "disabled"
        )
        self.map_note.configure(text=note)

    def _voice_enabled(self):
        return (self.cfg["sound"] and self.cfg["voice"] and not self.demo
                and not self.args.test and not self._closing)

    def _play_alert(self, kind, event=None, remaining=0):
        if not self._voice_enabled():
            return
        if event is None:
            self._speaker.set_direction("")
            return self._speaker.play(kind)
        report = self.risk(event, self._current_comp())
        lane = waveclock.lane(event)
        if event.get("route_estimate") or ("（估）" in lane and "或" not in lane):
            lane = ""
        self._speaker.set_direction(lane)
        if kind == "red_soon" and (event.get("estimate_only") or event.get("window")):
            kind = "red_near"
        self._speaker.play(*voice.wave_clips(kind, remaining, report))

    def _open_intel(self):
        if self.collapsed:
            self._toggle_collapsed()
        self.page(1)

    def _consider_wave_alert(self, state, event, remaining, lead):
        if state == "active" and (event.get("estimate_only") or event.get("window")):
            # 区间、发令时刻和已经亮起的红点不是同一个事件。
            return
        key = (self.current_map, event.get("base", event["t"]), state)
        if key in self.alerted:
            return
        if self.current_map in temple_clock.GATHER and temple_clock.alerted(self.alerted, key):
            return
        if (state == "active" and -4 < remaining <= 0) or (
            state == "next" and 0 < remaining <= lead
        ):
            self.alerted.add(key)
            self._play_alert(
                "red_spawn" if state == "active" else "red_soon", event, remaining
            )

    def _rearm_wave_alerts(self, previous):
        """自动校时把尚未刷出的波次推回预警区间外时，允许它重新预告。"""
        now = self.game_time
        limit = now + self.cfg["lead_seconds"]
        prior = {
            e["base"]: e["t"]
            for e in previous.get("events", ())
            if e.get("wave") and e["t"] <= limit
        }
        estimates = {e["base"] for e in previous.get("events", ())
                     if e.get("wave") and e.get("estimate_only")}
        sample = self._chain.last if self.current_map == ascension.MAP else None
        for event in self.active_schedule().get("events", ()):
            if not event.get("wave") or event["t"] <= now:
                continue
            base = event["base"]
            # 秒数向上取整会使预计时刻来回跳一秒，不能因此重放。
            if base not in prior or event["t"] - prior[base] <= 1:
                continue
            if base in estimates and event["t"] - prior[base] <= 10:
                continue
            spawned = (self.current_map, base, "active")
            if prior[base] <= now or spawned in self.alerted:
                # 漏掉停表首帧时，旧预计时刻可能已播报。只信任务钟确认尚未出的波。
                waiting = self.current_map == self._thrash.branch and self._thrash.pending(base)
                if self.current_map == launch_clock.MAP:
                    waiting = self._launch.pending(base)
                elif self.current_map == molten_clock.MINERS:
                    waiting = self._miners.pending(base)
                if not waiting and (not sample or sample.elapsed >= ascension.THRESHOLDS.get(base, 0)):
                    continue
                self.alerted.discard(spawned)
                self._clearance.rearm(self.current_map, base, prior[base])
            if event["t"] > limit:
                self.alerted.discard((self.current_map, base, "next"))
                if self.current_map in temple_clock.GATHER:
                    self.alerted.difference_update(temple_clock.aliases(self.current_map, base, "next"))

    def train_view(self):
        if (self.in_game and self.current_map == train_clock.MAP
                and self.cfg["train_alerts"]):
            return train_clock.upcoming(self.active_schedule().get("events", ()), self.game_time)

    def wave_view(self):
        events = self.active_schedule().get("events", []) if self.in_game else []
        return waveclock.select(
            events,
            self.game_time,
            self.cfg["lead_seconds"],
            self._clearance,
            self.current_map,
        )

    def _refresh_wave(self):
        prev = self.current_wave_event
        focus = self.wave_view()
        new = self.current_wave_event = focus.wave
        self.wave_state = ("active" if focus.active else "next") if new else "none"
        if new:
            self._consider_wave_alert(
                self.wave_state,
                new,
                new["t"] - self.game_time,
                self.cfg["lead_seconds"],
            )
        if prev != new:
            self._refresh_recommendation()

    def _refresh_recommendation(self):
        c = self._current_commander()
        p = c["prestiges"][self._current_prestige_index()]
        comp = self._current_comp()
        units, tier = pool(self, self.current_wave_event, comp)
        team = list(p.get("core", c["core"]))
        if any(self.stats[x][3] for x in units):
            team += c["aa"]
        if any(not self.stats[x][3] for x in units):
            team += c["ground"]
        if comp and "swarm" in comp["tags"]:
            team += c["swarm"]
        if c["id"] == "Alarak" and self._current_prestige_index() == 3:
            team = ["母舰", "毁灭者", "死徒"] + team
        text = (
            "建议 · "
            + "、".join(dict.fromkeys(team))
            + "\n"
            + (comp["advice"] if comp else "选择敌方编队查看针对性建议。")
        )
        if p.get("note"):
            text += "\n" + p["note"]
        self.reco_label.configure(text=text)

    def _begin_sync_watch(self, now):
        self.sync_stop.set()
        self._sync_token += 1
        self.sync_stop = threading.Event()
        self.sync_lines.clear()
        self.sync_status = "等待新关键帧"
        if not self.demo and not self.args.test:
            threading.Thread(
                target=m.scan_frames,
                args=(
                    self.sync_stop,
                    self.inbox.put,
                    self._sync_token,
                    self.data,
                    self.cfg.get("local_handle", ""),
                    self.Watch,
                    self._act.capture,
                ),
                daemon=True,
            ).start()

    def _handle_sync_state(self, token, cid, levels):
        if not cid or cid not in self.data.commander_by_id:
            return
        self._sync_commander_id = cid
        self.sync_lines = set(levels)
        if self.cfg["auto_commander"] and not self._sync_commander_applied:
            self._sync_commander_applied = True
            self.commander_var.set(self.data.commander_by_id[cid]["zh"])
            self._on_combo_changed()
        if not self.cfg["auto_upgrades"]:
            return
        for t in self.data.upgrade_rules[cid]["tracks"]:
            key = cid + ":" + t["id"]
            lv = levels.get(t["id"], 0)
            if (t["prefixes"] or t.get("conditional")) and self.track_levels.get(
                key, 0
            ) < lv <= t["max_level"]:
                self.track_levels[key] = lv
                self.track_marks[key] = self.game_time

    def _reset(self):
        self._radar.hide()
        self._ocr_token += 1
        self._sync_token += 1
        self.sync_stop.set()
        self.data.reset()
        self._sync_commander_applied = False
        self._sync_commander_id = ""
        self.sync_lines.clear()
        self.clear_session()
        self.reset_readings()
        self._speaker.reset()
        self.ad_alerted.clear()
        self.alerted.clear()
        self.track_marks.clear()
        self.track_levels.clear()
        self._wave_key = self._upgrade_key = self._shown = self._map_key = None
        self._night_index = None
        self.current_wave_event = None
        self.wave_state = "none"
        self.comp_var.set("未选择")
        self.ocr_busy = False
        self.ocr_btn.configure(text="读编队")

    def _start_game(self, s):
        self._reset()
        self.in_game = True
        self._act.begin()
        self._apply_snapshot(s, True)
        self._begin_sync_watch(self.game_time)

    def _end_game(self):
        self._reset()
        self.game_time = 0
        self.in_game = False
        self._act.finish()
        self.manual_map = False
        self.current_map = ""
        self._refresh_map_controls()
        self.changed()

    def _apply_snapshot(self, s, new_game=False):
        self.game_time = s.display_time
        found = self.data.resolve_map(s.map_hint) or self.data.detect(s.players)
        if found:
            self._auto_map = found
            if not self.manual_map:
                self.current_map = self._resolve_auto_map()
        ready = self._calibration.pop(self.game_time)
        if ready is not None:
            self.apply_live(self._sync_token, ready)
        self._refresh_map_controls()
        self.refresh_clock()

    def refresh_clock(self):
        self.expire_army()
        # 先取本秒的攻防进度，避免演示先画上一秒的进度又立刻重画。
        self._refresh_upgrade_controls()
        self._refresh_wave()
        if not self._reading and self.current_map == train_clock.MAP:
            self._trains.report(self.train_view(), self._play_alert)
        # 让当前波的预警和关键词先播。只有播放设备正忙时才短暂保留满级提示。
        if not self._reading and self._finish.voice:
            if self._play_alert(self._finish.voice) is not False:
                self._finish.voice = None
        if self.in_game and not self.demo and not self._reading:
            self._factors.speak(
                self.game_time, self.preferences["deploy"].get(), self._deploy_anchor,
                self.preferences["revive"].get(), self._play_alert,
            )
        self._refresh_status()

    def _handle_snapshot(self, s, status):
        self.api_status = status
        if s is None:
            self._finish.active.clear()
            self._finish.dismiss()
            if self.in_game and status == "游戏在菜单中":
                self._last_exit = self.game_time
                self.exit_clock = time.monotonic()
                self._end_game()
            self._refresh_status()
            return
        if not self.in_game:
            if (
                self._last_exit > 20
                and s.display_time >= self._last_exit - 2
                and time.monotonic() - self.exit_clock < 8
            ):
                return
            self._last_exit = -1
            self._start_game(s)
        elif s.display_time < self.game_time - 4:
            # 未收到菜单事件就换局，上一局的手选、分支与定时器一同失效。
            self.manual_map = False
            self.current_map = ""
            self._start_game(s)
        elif s.display_time >= self.game_time:
            self._apply_snapshot(s)

    def _poll(self):
        offline = 0
        while not self.stop.is_set():
            if not self.demo:
                epoch = self.session_id
                try:
                    s = m.read_game()
                    result = (s, "已连接")
                    offline = 0
                except Exception:
                    result = (None, "未连接")
                    offline = min(offline + 1, 5)
                self.inbox.put(("game", epoch, *result))
            # 只给长时间没开游戏的桌面降频。已连接的菜单和局内保持原频率。
            self.stop.wait(0.32 if self.in_game else 2.0 if offline >= 5 else 0.85)

    def _sc2_is_foreground(self):
        buf = ct.create_unicode_buffer(256)
        h = u.GetForegroundWindow()
        u.GetWindowTextW(wt.HWND(h), buf, 256)
        return any(
            x in buf.value.lower()
            for x in (
                "starcraft ii",
                "星际争霸 ii",
                "星际争霸ii",
                "星海爭霸",
                "starcraft 2",
                "星际争霸2",
            )
        )

    def _ocr_manual(self):
        if self.demo or not self.in_game or self.ocr_busy:
            return
        self.ocr_busy = True
        self.ocr_btn.configure(text="读取中")
        token = self._ocr_token

        def worker():
            try:
                v = m.read_enemy(self.data.comps) if self._sc2_is_foreground() else ""
            except Exception:
                v = ""
            self.inbox.put(("ocr", token, v))

        self.root.after(
            450, lambda: threading.Thread(target=worker, daemon=True).start()
        )

    def _ocr_ready_time(self):
        return 15

    def _hover_scan(self):
        if (
            not self.cfg["ocr_auto"]
            or self.ocr_busy
            or self._current_comp()
            or self.game_time < self._ocr_ready_time()
        ):
            return
        now = time.monotonic()
        x, y = self.root.winfo_pointerxy()
        if self._cursor != (x, y):
            self._cursor = (x, y)
            self._stable = now
        if (
            now - self._stable > 0.46
            and now - self._scanned > max(2, self.cfg["ocr_interval"])
            and x > 0.74 * self.root.winfo_screenwidth()
            and y > 0.6 * self.root.winfo_screenheight()
            and self._sc2_is_foreground()
        ):
            self._scanned = now
            self._ocr_manual()

    DEMO_START = 1378

    def enter_demo(self):
        from copy import deepcopy

        self.saved_demo = deepcopy(self.cfg)
        # 演示缩放会移动窗口的左上角，不能把预览位置写回真实挂件。
        self._saved_positions = self._positions.copy()
        self._saved_positions[self.collapsed] = self.root.winfo_x(), self.root.winfo_y()
        self.demo = self.demo_silent = True
        self.session_id += 1
        self.api_status = "演示"
        self._last_exit = -1
        self.manual_map = False
        self.current_map = ""
        self._start_game(m.GameSnapshot(self.DEMO_START, "往日神庙-A"))
        self.comp_var.set(m.pretty_comp_name(self.data.comps[5]))
        self._on_combo_changed()
        self.demo_origin = time.monotonic()
        self.demo_btn.configure(text="退出演示")
        self._demo_pet()

    def toggle_demo(self):
        if self.demo:
            if self.collapsed:
                self._toggle_collapsed()
            self.session_id += 1
            self._end_game()
            self.demo = self.demo_silent = False
            self.api_status = "等待连接"
            if not self.args.demo:
                self.cfg.clear()
                self.cfg.update(self.saved_demo)
                self.pref_by_id = self.cfg.setdefault("commander_prestige", {})
                self._coach_off = set(self.cfg.get("coach_off", []))
                self._muted = set(self.cfg.get("muted_tracks", []))
                self.use_limit.set(bool(self.cfg.get("filter_supply", False)))
                self._select_from_config()
                for key, var in self.zoom_vars.items():
                    var.set(self.cfg.get(key, 100))
                for key, var in self.preferences.items():
                    if key not in self.mutations:
                        val = self.cfg[key]
                        var.set(val if isinstance(var, tk.BooleanVar) else f"{val:g}")
                self.root.attributes("-alpha", self.cfg["alpha"])
                self.changed()
                self._refresh_recommendation()
                self._positions = self._saved_positions
                self._restore_xy = self._positions[False]
                try:
                    self._fit_height()
                    self.root.update_idletasks()
                finally:
                    self._restore_xy = None
            self._act.configure()
            self.demo_btn.configure(text="演示")
            self._status_key = None
            self._refresh_status()
            if self.args.demo and not self.args.test:
                self.shutdown()
        elif not self.in_game:
            self.enter_demo()

    def tick(self):
        if self._closing:
            return
        try:
            self._keys()
            if self._closing:
                return
            while not self.inbox.empty():
                kind, token, *values = self.inbox.get_nowait()
                if kind == "game" and not self.demo and token == self.session_id:
                    was_playing = self.in_game
                    self._handle_snapshot(*values)
                    if was_playing != self.in_game and self.demo_btn.winfo_exists():
                        self.demo_btn.configure(
                            state="disabled" if self.in_game else "normal"
                        )
                elif kind == "live":
                    self.apply_live(token, values[0])
                elif kind == "ocr" and token == self._ocr_token:
                    self.ocr_busy = False
                    self.ocr_btn.configure(text="读编队" if values[0] else "重试")
                    if values[0] and not self._current_comp():
                        self.comp_var.set(
                            m.pretty_comp_name(self.data.comp_by_id[values[0]])
                        )
                        self._on_combo_changed()
            if self.demo:
                self.game_time = self.DEMO_START + time.monotonic() - self.demo_origin
                self.refresh_clock()
            elif self.in_game:
                self._hover_scan()
            self._radar.update(self)
            self._act.tick()
        except Exception:
            self.logger.exception("tick")
        finally:
            if not self._closing:
                self.root.after(100 if self.in_game or self.demo else 160, self.tick)

    def shutdown(self):
        if self._closing:
            return
        self._closing = True
        self._radar.close()
        self._act.close()
        self.stop.set()
        self.sync_stop.set()
        if self.tray:
            self.tray.close()
        if self._shortcuts:
            self._shortcuts.close()
        if not self.args.no_save and not self.demo:
            self._positions[self.collapsed] = self.root.winfo_x(), self.root.winfo_y()
            x, y = self._positions[False]
            self.cfg.update(window_x=x, window_y=y)
            if True in self._positions:
                self.cfg["pet_x"], self.cfg["pet_y"] = self._positions[True]
            self._save_settings()
        # 关闭时先撤掉 Tk 定时任务，避免重建窗口时执行上一窗口的 OCR 回调。
        for job in self.root.tk.call("after", "info"):
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        self.root.destroy()

    def _save_settings(self):
        """录像授权的开关立即落盘。关闭时沿用同一套原子写入。"""
        if self.args.no_save or self.demo:
            return
        tmp = m.config_path().with_suffix(".tmp")
        try:
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), "utf8")
            os.replace(tmp, m.config_path())
        except OSError:
            self.logger.warning("config write failed")
            if not self._closing:
                self._act.notice("仅本次生效，设置写入失败")
