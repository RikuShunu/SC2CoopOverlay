import logging, math, json
import balance
import waveclock
import upgrade_alerts
import engine as m
import engine as config
from runtime import Runtime
from sync_ui import SyncUI
from tactics import Tactics
from ui import (
    Interface,
    relevant,
    TRACK_NAMES,
    night_phase,
    night_events,
    DIM,
    GOLD,
    FG,
    ICE,
)


def checked_config():
    result = dict(config.DEFAULTS)
    allow_replays = False
    try:
        current = src = config.Path(config.config_path())
        # 共用旧公开版的配置。新装时只继承旧目录的显示和提醒偏好。
        if not src.exists() and src.parent.name == config.PROFILE:
            for version in ("act-preview", "radar-preview", "test18fix", "test18", "commander-lab", "v075", "v074", "v073", "v072", "v071"):
                legacy = src.parents[1] / version / src.name
                if legacy.is_file():
                    src = legacy
                    break
        with open(src, encoding="utf-8-sig") as f:
            value = json.load(f)
        if isinstance(value, dict):
            allow_replays = src == current and value.get("act_replays") is True
            # 只继承界面使用的偏好，避免复制旧设置里的无关字段。
            allowed = config.DEFAULTS.keys() | {
                "pet_x", "pet_y", "commander_prestige", "coach_off", "muted_tracks",
                "filter_supply", "threshold", "research_factor",
            }
            if src != current:
                allowed.discard("local_handle")
                allowed.difference_update(k for k in config.DEFAULTS if k.startswith("act_"))
            result.update((k, v) for k, v in value.items() if k in allowed)
    except (OSError, ValueError, RecursionError):
        pass
    for key, default in config.DEFAULTS.items():
        value = result[key]
        try:
            if key in ("window_x", "window_y"):
                if value is not None:
                    result[key] = int(value)
            elif isinstance(default, bool):
                if type(value) is not bool:
                    result[key] = {"true": True, "false": False, "1": True, "0": False}[
                        str(value).lower()
                    ]
            elif isinstance(default, str):
                if not isinstance(value, str):
                    raise ValueError
            else:
                if isinstance(value, bool):
                    raise ValueError
                n = float(value)
                if (
                    not math.isfinite(n)
                    or n < 0
                    or (key == "upgrade_interval" and n == 0)
                ):
                    raise ValueError
                if key == "alpha":
                    n = min(1.0, max(0.5, n))
                if key == "prestige":
                    n = min(3, int(n))
                if key == "act_background":
                    n = min(100, round(n / 5) * 5)
                result[key] = n
        except (KeyError, TypeError, ValueError, OverflowError):
            result[key] = default
            logging.getLogger(__name__).warning(
                "Invalid config field %s, using default", key
            )
    # 只有明确的布尔真值能开启录像读取，不接受其他版本写入的数字、字符串。
    result["act_replays"] = allow_replays
    # 启动和退出演示要还原同一份静音设置。只保留程序实际使用的指挥官和升级键。
    if "coach_off" in result or "muted_tracks" in result:
        rules = config.read("upgrade_rules")["rules"]
        tracks = {
            cid + ":" + track["id"]
            for cid, rule in rules.items()
            for track in rule["tracks"]
        }
        for key, valid in (("coach_off", rules), ("muted_tracks", tracks)):
            items = result.get(key)
            result[key] = (
                sorted({v for v in items if isinstance(v, str) and v in valid})
                if isinstance(items, list)
                else []
            )
    # 旧配置有两个独立开关，界面只有一个。保留静音状态，也允许从界面重新开启。
    result["sound"] = result["sound"] and result["voice"]
    result.update(locked=False, collapsed=False, voice=True)
    return result


class ChangeWait:
    """Wake on keyframe file writes. Preserve the original 350 ms settling delay."""

    def __init__(self, stop, pattern):
        import ctypes as ct, os
        from ctypes import wintypes as wt

        self.stop = stop
        self.base = os.path.dirname(os.path.dirname(pattern))
        self.handle = None
        self.api = ct.WinDLL("kernel32", use_last_error=True)
        self.api.FindFirstChangeNotificationW.restype = wt.HANDLE
        self.api.FindFirstChangeNotificationW.argtypes = [wt.LPCWSTR, wt.BOOL, wt.DWORD]
        self.api.FindNextChangeNotification.argtypes = [wt.HANDLE]
        self.api.FindCloseChangeNotification.argtypes = [wt.HANDLE]
        self.api.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
        self.invalid = ct.c_void_p(-1).value
        self.arm()

    def arm(self):
        if self.handle is None:
            value = self.api.FindFirstChangeNotificationW(
                self.base, True, 1 | 2 | 8 | 16
            )
            if value and value != self.invalid:
                self.handle = value

    def is_set(self):
        return self.stop.is_set()

    def wait(self, timeout):
        if timeout < 1 or self.stop.is_set():
            return self.stop.wait(timeout)
        self.arm()
        if self.handle is None:
            return self.stop.wait(timeout)
        result = self.api.WaitForSingleObject(self.handle, int(timeout * 1000))
        if result == 0:
            if not self.api.FindNextChangeNotification(self.handle):
                self.close()
            return self.stop.wait(0.04)
        if result != 258:
            self.close()
            return self.stop.wait(timeout)
        return self.stop.is_set()

    def close(self):
        if self.handle is not None:
            self.api.FindCloseChangeNotification(self.handle)
            self.handle = None


def extend(data):
    extra = {
        "Raynor": {
            "infantry_armor": [
                "RaynorTalentedTerranInfantryArmorLevel",
                "CommanderPrestigeRaynorBioUpgradeTerranInfantryArmorLevel",
            ],
            "vehicle_armor": ["RaynorTalentedTerranVehicleAndShipPlatingLevel"],
        },
        "Horner": {
            "attack": ["HHVehicleAndShipWeaponsLevel"],
            "defense": ["HHVehicleAndShipArmorsLevel"],
        },
        "Stukov": {
            "vehicle_attack": ["SITerranVehicleWeaponsLevel"],
            "vehicle_armor": ["SITerranVehicleArmorsLevel"],
        },
        "Stetmann": {
            "air_attack": ["StetmannAirWeaponsLevel"],
            "air_armor": ["StetmannAirArmorsLevel"],
        },
    }
    for cid, rules in extra.items():
        for t in data.upgrade_rules[cid]["tracks"]:
            if t["id"] in rules:
                t["prefixes"] = rules[t["id"]]

    for cid in ("Raynor", "Nova", "Swann"):
        for t in data.upgrade_rules[cid]["tracks"]:
            if t["id"] in ("vehicle_attack", "vehicle_armor"):
                t["conditional"] = [
                    "TerranVehicleAndShip"
                    + ("Weapons" if t["id"] == "vehicle_attack" else "Armors")
                    + "Level"
                ]


class Overlay(SyncUI, Interface, Tactics, Runtime):
    _m = m
    Watch = ChangeWait
    _status_key = _map_key = _wave_key = _upgrade_key = None

    def _build_ui(self):
        extend(self.data)
        super()._build_ui()

    def _refresh_map_controls(self):
        # 路线复核及手动接管都可能只换状态，不换地图名。
        key = (self.current_map, self.manual_map, self._temple.auto, self._temple.branch,
               self._temple.checking, self._thrash.checking)
        if self._map_key != key:
            super()._refresh_map_controls()
            self._map_key = key

    def _consider_wave_alert(self, state, event, remaining, lead):
        last = getattr(self, "_wave_sound", None)
        if (
            state == "next"
            and last
            and last[0] == self._ocr_token
            and 0 <= self.game_time - last[1] < 2
            and remaining > 2
        ):
            return
        count = len(self.alerted)
        super()._consider_wave_alert(state, event, remaining, lead)
        if len(self.alerted) > count:
            self._wave_sound = (self._ocr_token, self.game_time)

    def _refresh_wave(self):
        if self.current_map == "亡者之夜":
            n = night_phase(self.game_time, self._night_clock)[0]
            if self._night_index != n:
                self._night_index = n
                self.data.schedules["亡者之夜"] = {
                    "events": night_events(self.game_time, self._night_clock),
                    "notes": [],
                }
        lead = float(self.cfg["lead_seconds"])
        now = self.game_time
        key = (
            self.in_game,
            self.current_map,
            int(now),
            bool(now % 1),
            self._mutation_ticks(now),
            self._commander_clock(),
            self.train_view(),
            lead,
            self._ocr_token,
        )
        if key == self._wave_key:
            return
        # Keep the original active card and spawn notifications. Each wave
        # also has its own warning deadline, even while the card is busy.
        alerts_before = len(self.alerted)
        super()._refresh_wave()
        self._wave_key = key
        self.render()
        if not self.in_game or lead <= 0:
            return
        schedule = self.active_schedule()
        extra = []
        focus_time = self.current_wave_event["t"] if self.current_wave_event else None
        for event in schedule.get("events", ()):
            remaining = event["t"] - now
            if not event.get("wave") or not 0 < remaining <= lead:
                continue
            if self._clearance.is_closed(self.current_map, event):
                continue
            if event["t"] != focus_time:
                extra.append(event)
        # On late join don't play several clips on top of each other.
        if len(self.alerted) == alerts_before:
            for event in waveclock.grouped(extra):
                self._consider_wave_alert("next", event, event["t"] - now, lead)
                if len(self.alerted) > alerts_before:
                    break

    def _refresh_upgrade_controls(self):
        """本局攻防的唯一计时入口。每项按 指挥官:升级线 独立计算，最后一次性合并提醒。"""
        commander = self._current_commander()
        cid = commander["id"]
        tracks = self._current_upgrade_tracks()
        interval = self.cfg["upgrade_interval"]
        now = self.game_time
        states = []
        for track in tracks:
            key = self._upgrade_track_key(cid, track["id"])
            level = self.in_progress(key) or self.track_levels.get(key, 0)
            mark = self.track_marks.get(key, 0)
            end = self._research.get(key) if level else None
            state = (
                math.ceil(end - now) if end is not None else math.ceil(interval - now)
            )
            states.append((level, int(now - mark), state))
        self.sync_army(cid)
        if self._reading:
            return
        if self._finish.message and (
            now >= self._finish.until or not self.cfg["auto_upgrades"]
            or cid != self._sync_commander_id
            or any(cid + ":" + tid in self._muted for tid in self._finish.ids)
        ):
            self._finish.dismiss()
        sig = (
            self.in_game,
            self._ocr_token,
            cid,
            interval,
            tuple(states),
            tuple(self.supply),
            self._sync_commander_id,
            self._finish.message,
        )
        if sig == self._upgrade_key:
            return
        self._upgrade_key = sig
        lim = self.use_limit.get()
        threshold = self.cfg["threshold"]
        self._idle = False
        new = []
        pending = []
        bars = []
        self._reminders = []
        self._daily = None

        for i, row in enumerate(self.track_widgets):
            if i >= len(tracks):
                if row["row"].winfo_manager():
                    row["row"].pack_forget()
                row["id"] = None
                continue
            t = tracks[i]
            row["id"] = tid = t["id"]
            if not row["row"].winfo_manager():
                row["row"].pack(fill="x")
            key = self._upgrade_track_key(cid, tid)
            level, elapsed, state = states[i]
            researching = self.in_progress(key)
            completed = self.track_levels.get(key, 0)
            waiting = self.waiting_upgrade(key)
            uncertain = waiting or (
                key in self._uncertain
                and self.cfg["auto_upgrades"]
                and key not in self._undo
            )
            # 已开线只跟随本人的研究记录。人口门槛仅用于可选的首次建议。
            started = bool(researching or completed)
            enabled = started or (
                self.cfg["suggest_first"]
                and (not lim or relevant(cid, tid, self.supply, threshold))
            )
            muted = key in self._muted
            on = enabled and not muted and self.in_game
            end = self._research.get(key) if level else None
            if level and end is None:
                end = self.track_marks.get(key, now)
            left = end - now if level else interval - now
            full = level >= t["max_level"] and left <= 0 and not researching
            label = TRACK_NAMES.get(tid, t["label"])
            # left 是剩余游戏秒。负数表示已经超过预计完成时刻。
            phase = (
                "first"
                if not level and left <= 0
                else "soon"
                if level and 0 < left <= balance.FINISH_LEAD
                else "idle"
                if level
                and left <= -balance.IDLE_SECONDS
                and not full
                and not researching
                else ""
            )
            if waiting or (uncertain and not researching):
                phase = ""
            due = bool(on and phase)
            if on:
                span = max(1, self._durations.get(key) or 1)
                bars.append(
                    (
                        tid,
                        level,
                        t["max_level"],
                        round(
                            min(0.99 if researching else 1, max(0, 1 - left / span)), 2
                        )
                        if level
                        else 0,
                        phase == "idle",
                    )
                )
            if on and level and left > 0 and not waiting:
                pending.append((left, label))
            if due:
                unique = (key, level, None if researching else end, phase)
                if unique not in self._nag:
                    self._nag[unique] = now
                    if phase != "soon" or level < t["max_level"]:
                        new.append((phase, tid))
                until = end if phase == "soon" else self._nag[unique] + 8
                if now < until:
                    self._reminders.append((until, phase, label))
                if phase == "idle":
                    self._idle = True
            self.ad_alerted[key] = due
            auto = (
                tid in self.sync_lines
                and self.cfg["auto_upgrades"]
                and self._sync_commander_id == cid
                and key not in self._undo
                and (self._research.get(key) is None or key in self._auto_marks)
            )
            name = TRACK_NAMES.get(tid, t["label"])
            if cid == "Tychus" and tid == "defense":
                name = "生命护甲"
            if cid == "Mengsk":
                name = "帝国" + name
            stamp = (
                "待核对"
                if waiting or (uncertain and not researching)
                else "待确认"
                if researching and left <= 0
                else m.fmt_time(math.ceil(left))
                if researching
                else "已满"
                if full
                else "已静音"
                if muted
                else "未开线"
                if not started and not self.cfg["suggest_first"] and self.in_game
                else "未达标"
                if not enabled and self.in_game
                else (
                    "待升"
                    if not level and left <= 0
                    else "空转"
                    if level and left <= -balance.IDLE_SECONDS
                    else "可续"
                    if level and left <= 0
                    else m.fmt_time(math.ceil(max(0, left)))
                )
                if self.in_game
                else "--:--"
            )
            opts = (
                name,
                researching,
                completed,
                level,
                t["max_level"],
                full,
                enabled,
                muted,
                bool(auto),
                uncertain,
                self.in_game,
            )
            if row.get("options") != opts:
                row["options"] = opts
                row["label"].configure(
                    text=name, fg=FG if enabled and not muted else DIM
                )
                row["level"].configure(
                    text=f"?→{level}"
                    if researching and completed + 1 < level
                    else f"{completed}→{level}"
                    if researching
                    else f"{level}/{t['max_level']}",
                    fg=ICE if full or researching else FG,
                )
                row["mode"].configure(
                    text="待核" if uncertain else "自动" if auto else "手动",
                    fg=GOLD if uncertain else ICE if auto else DIM,
                )
                row["button"].configure(
                    state="disabled"
                    if researching or level >= t["max_level"] or not self.in_game
                    else "normal",
                    text="满"
                    if full
                    else "研"
                    if researching or level >= t["max_level"]
                    else "+1",
                )
                row["mute"].configure(
                    text="○" if muted else "●", fg=DIM if muted else ICE
                )
            row["elapsed"].configure(
                text=stamp,
                fg=GOLD if due else ICE if full else DIM if not on else FG,
            )
        self.undo_btn.configure(state="normal" if self._undo_key() else "disabled")
        self.ad_hint.configure(
            text=(
                f"跟随已点项目，提前 {balance.FINISH_LEAD} 秒提示，空转 {balance.IDLE_SECONDS} 秒再催。"
                if tracks
                else "泽拉图通过神器碎片强化部队，无常规攻防升级。"
            )
        )
        self._update_ad_head_hint()
        if new and not self._finish.voice:
            self._play_alert(upgrade_alerts.reminder_clip(tracks, new))
        self._bars = tuple(bars)
        if pending:
            left, name = min(pending)
            self._daily = name + "  " + m.fmt_time(math.ceil(left))
        elif self._idle:
            self._daily = "攻防空转 · 记得续升"
        self._reminders.sort()
        if not self.render():
            self.update_pet()

    def _handle_sync_state(self, token, commander_id, levels):
        """只处理当前局的标记。旧局线程的迟到数据、低等级和重复等级都不能重置倒计时。"""
        if token != self._sync_token or not self.in_game:
            return
        before = dict(self.track_levels)
        levels = {k: v for k, v in levels.items() if type(v) is int and 0 <= v <= 5}
        if self.cfg["auto_upgrades"] and commander_id in self.data.upgrade_rules:
            for t in self.data.upgrade_rules[commander_id]["tracks"]:
                key = self._upgrade_track_key(commander_id, t["id"])
                lv = levels.get(t["id"], 0)
                if (
                    (t.get("prefixes") or t.get("conditional"))
                    and lv
                    and lv >= before.get(key, 0)
                ):
                    # v0.5 treats a new sync name as a research start.
                    # Do not move an earlier player's manual timestamp.
                    if lv > before.get(key, 0) and lv <= t["max_level"]:
                        self.begin_estimate(key, t, lv)
                        self._upgrade_key = None
        super()._handle_sync_state(token, commander_id, levels)
        for key, level in self.track_levels.items():
            if level > before.get(key, 0):
                self._auto_marks[key] = token, level, self.game_time
            if levels.get(key.split(":")[-1], 0) >= level and key.startswith(
                commander_id + ":"
            ):
                self._undo.pop(key, None)
        self._upgrade_key = None
        self._refresh_upgrade_controls()
        self._update_ad_head_hint()

    def begin_estimate(self, key, t, level):
        defaults = balance.TYCHUS_TIME if t["max_level"] == 5 else balance.NORMAL_TIME
        self._durations[key] = defaults[level - 1] * self.cfg["research_factor"]
        self._research[key] = self.game_time + self._durations[key]

    def _mark_upgrade(self, track_id):
        key = self._upgrade_track_key(self._current_commander()["id"], track_id)
        if self.in_progress(key):
            return
        mark = self._auto_marks.get(key)
        if (
            self.cfg["auto_upgrades"]
            and mark
            and mark[:2] == (self._sync_token, self.track_levels.get(key))
            and 0 <= self.game_time - mark[2] < 20
        ):
            self.logger.info("ignored duplicate manual mark after sync: %s", key)
            return
        old = (
            self.track_levels.get(key, 0),
            self.track_marks.get(key, 0),
            self.ad_alerted.get(key, False),
            self._research.get(key),
            self._durations.get(key),
            key in self._uncertain,
        )
        t = next(
            (t for t in self._current_upgrade_tracks() if t["id"] == track_id), None
        )
        if not self.in_game or not t or old[0] >= t["max_level"]:
            return
        previous = self._undo_key()
        if previous is not None:
            self._undo.pop(previous)
            # 关闭自动后手填可覆盖一项在研读数。直到按下下一项之前，撤销还需
            # 保留旧快照。此后它不能再把手填的 2 级计时解释成自动 2→2。
            if previous in self._auto_marks:
                self._auto_marks.pop(previous)
                self._live_lines.pop(previous, None)
        self._undo[key] = old
        self._uncertain.discard(key)
        self.begin_estimate(key, t, old[0] + 1)
        self._upgrade_key = None
        super()._mark_upgrade(track_id)

    def _update_ad_head_hint(self):
        if not self.cfg["suggest_first"]:
            text = "只跟已点项目"
        elif self.use_limit.get() and hasattr(self, "categories"):
            summary = "  ".join(
                f"{k}{v:g}" for k, v in zip(self.categories, self.supply)
            )
            text = f"首升>{self.cfg['threshold']:g}  " + summary
        else:
            text = "含所有首升"
        self.ad_head_hint.configure(text=text)
