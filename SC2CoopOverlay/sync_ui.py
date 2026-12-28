import nuclear, primal, couple, watergun
import zeratul
import stetmann
import imperial
import battle, raynor, kerrigan, hierarch, swann
import zagara, vorazun

"""在 UI 线程处理已经解出的快照。只影响当前局，手选优先。"""

import live, temple, temple_clock, clearance, ascension
import balance, griffin, resync
import nova_reserve
import lock_stop
import train_clock
import void_clock
import paired_routes
import molten_clock
import night_clock
import cradle_clock
import net_clock
import launch_clock
import waveclock
import difficulty_clock
import difficulty_routes
import mutation_watch
import upgrade_alerts


class SyncUI:
    def active_schedule(self):
        levels = self._difficulty.pair if not self.manual_map and not self.demo else None
        schedule = self._mission_schedule(levels)
        return difficulty_routes.apply(self.current_map, schedule, levels)

    def _mission_schedule(self, levels):
        schedule = self.data.schedules.get(self.current_map, {})
        if (self._lock_stop is not None and self.current_map == lock_stop.MAP
                and not self.manual_map and not self.demo):
            return self._lock_stop.align(schedule)
        if self.current_map == ascension.MAP and not self.demo:
            return self._chain.align(schedule)
        if self.current_map in (train_clock.MAP, "克哈裂痕") and not self.demo:
            if self.current_map == train_clock.MAP and not self.manual_map:
                schedule = self._trains.align(schedule)
            return waveclock.mission_spawns(schedule)
        if self.current_map == launch_clock.MAP and not self.demo:
            tracker = launch_clock.Tracker() if self.manual_map else self._launch
            return tracker.align(schedule, self.game_time)
        if self.current_map in paired_routes.MAPS and not self.demo:
            return self._paired.align(
                self.current_map, schedule, self.game_time, manual=self.manual_map,
                low=difficulty_routes.alternate(self.current_map, levels),
            )
        if self.current_map in molten_clock.MAPS:
            tracker = self._miners if (self.current_map == molten_clock.MINERS
                                       and not self.manual_map and not self.demo) else None
            return molten_clock.align(self.current_map, schedule, self.game_time, tracker)
        if self.current_map == cradle_clock.MAP and not self.demo:
            tracker = cradle_clock.Tracker() if self.manual_map else self._cradle
            return tracker.align(schedule, self.game_time)
        if self.current_map == net_clock.MAP and not self.manual_map and not self.demo:
            return self._net.align(schedule, self.game_time)
        if self.current_map == void_clock.MAP or (
            self.current_map in void_clock.BRANCHES and not self.manual_map and self._thrash.checking
        ):
            # 两条路线共用的任务目标仍可显示。未分线前不让倒计时、雷达或语音猜路。
            events = self.data.schedules[void_clock.LEFT]["events"]
            low = bool(levels and min(levels) <= 2)
            return {"events": [e for e in events if not e["wave"]], "pending": True,
                    "possible_first": "6 或 8 分从右来" if low else "3 分右或 4 分左",
                    "pending_until": 482 if low else 242}
        if self.current_map in void_clock.BRANCHES and not self.demo:
            return self._thrash.align(self.current_map, schedule, manual=self.manual_map)
        checking = (self.current_map in temple_clock.GATHER and self._temple.checking
                    and not self.manual_map and not self.demo)
        if checking:
            # 共用候选表以 A 分支为索引。只套用当前分支的全局、分段手调，不能叠加另一表的旧偏移。
            template = self.data.schedules["往日神庙-A"]
            delta = self.data.shifts.get(self.current_map, 0)
            schedule = dict(template, events=[
                dict(e, t=max(0, e["base"] + delta)) for e in template["events"]
            ])
        if self.current_map.startswith("往日神庙") and self._sections:
            selection = {
                t for k, g in self._sections if k == self.current_map for t in g
            }
            events = [
                dict(e, t=e["t"] + 20) if e["wave"] and e["base"] in selection else e
                for e in schedule.get("events", [])
            ]
            schedule = dict(schedule, events=sorted(events, key=lambda e: e["t"]))
        if checking:
            return temple_clock.undecided(
                schedule, self.data.schedules["往日神庙-B"],
                race=self._temple.race, past=self._temple.past_at_identification)
        signal = self._temple.signal
        if signal and signal.branch == self.current_map and not self.demo:
            return temple_clock.align(
                schedule, signal, self._temple.confirmed,
                race=self._temple.race, past=self._temple.past_at_identification,
            )
        if not self.demo and self.current_map in temple_clock.GATHER and (
            self._temple.branch or self.manual_map
        ):
            # 识别不到脚本字段或用户手动切线时，仍按所选线的集结时长估算。
            fallback = temple_clock.Pattern(self.current_map, 0, 0, 0, 0)
            return temple_clock.align(
                schedule, fallback, race=self._temple.race, past=self._temple.past_at_identification,
            )
        if (
            self.current_map != "往日神庙-A"
            or self.manual_map
            or self._temple.branch
            or not self._temple.auto
            or self.demo
        ):
            return schedule
        return temple_clock.undecided(
            schedule, self.data.schedules["往日神庙-B"],
            race=self._temple.race, past=self._temple.past_at_identification)

    def reset_readings(self):
        self._auto_map = ""
        self._difficulty = difficulty_clock.Tracker()
        self._lock_stop = None
        self._trains = train_clock.Timetable()
        self._factors = mutation_watch.Watch()
        self._temple = temple.Temple()
        self._thrash = void_clock.Tracker()
        self._paired = paired_routes.Tracker()
        self._night_clock = night_clock.Tracker()
        self._cradle = cradle_clock.Tracker()
        self._net = net_clock.Tracker()
        self._launch = launch_clock.Tracker()
        self._miners = molten_clock.Tracker()
        self._chain = ascension.Tracker()
        self._sections = set()
        self._clearance = clearance.Tracker()
        self._nuclear = nuclear.Tracker()
        self._loss = battle.Loss()
        self._hierarch = hierarch.Ceremony()
        self._workshop = swann.Workshop()
        self._brood = zagara.Tracker()
        self._spear = None
        self._forge = None
        self._evolutions = None
        self._highlord = None
        self._nova = None
        self._nova_reserve = nova_reserve.Reserve()
        self._admiral = None
        self._shades_start = float("-inf")
        self._eclipse = vorazun.Tracker()
        self.backups = {}
        self._fenix = None
        self._raynor = raynor.State()
        self._kerrigan = kerrigan.Tracker()
        self._guidance_key = None
        self._live_time = -1
        self._primal = primal.Tracker()
        self._couple = couple.Tracker()
        self._pump = watergun.Tracker()
        self._prophet = zeratul.Tracker()
        self._scientist = stetmann.Tracker()
        self._emperor = imperial.Tracker()
        self._live_owner = None
        self._calibration = resync.Calibration()
        self._live_lines = {}
        self._finish = upgrade_alerts.Finish()
        self._uncertain = set()
        self._manual_supply = False
        self._manual_identity = False
        self._manual_prestige = False
        self._manual_enemy = False
        self._army_sample = None
        self._army = None
        self._army_active = False
        self._auto_prestige = False
        self._reading = False
        if hasattr(self, "ally_label"):
            self.ally_label.configure(text="")
        if hasattr(self, "use_limit"):
            self.use_limit.set(bool(self.cfg.get("filter_supply", False)))

    def manual_player(self, which):
        if not self.in_game or self.demo:
            return
        if which == "commander":
            self._manual_identity = True
        if which in ("commander", "prestige"):
            self._manual_prestige = True
        if which == "enemy":
            self._manual_enemy = bool(self._current_comp())

    def show_army_label(self, army=None):
        label = self.ally_label.cget("text").partition("    ·    我方")[0]
        if army and army.style:
            label += "    ·    我方  " + army.label
        self.ally_label.configure(text=label)

    def manual_army(self):
        if self._army_active:
            self.show_army_label()
            self.army_note.configure(text="已切换为手动人口。输入后点应用。")
        self._manual_supply = True
        self._army = None
        self._army_active = False

    def clear_auto_army(self):
        """只撤销自动填入的数字、威胁标签和首升门槛，保留手填及框选。"""
        if not self._army_active:
            return
        self._army = None
        self._army_active = False
        self.supply = [0] * len(self.categories)
        for _, _, v in self.supply_rows:
            v.set("0")
        self.use_limit.set(bool(self.cfg.get("filter_supply", False)))
        self.show_army_label()
        self.army_note.configure(
            text="等待本人部队快照，可手填人口。" if self.cfg["auto_army"]
            else "自动估算已关闭，可手填人口。"
        )
        self._upgrade_key = self._wave_key = self._shown = None

    def expire_army(self):
        if self._army_sample and not (
            0 <= self.game_time - self._army_sample[1] <= resync.STALE
        ):
            self._army_sample = None
            self.clear_auto_army()

    def restore_army(self, cid):
        # 切换浏览只重建当前页面。缓存绑定本人指挥官和采样秒，不因切回而续期。
        self.expire_army()
        if self._army_sample and self._army_sample[0] == cid:
            self.apply_army(self._army_sample[2])

    def apply_army(self, army):
        if self._manual_supply or self.zones or not self.cfg["auto_army"]:
            return
        if not army or len(army.supply) != len(self.categories):
            self.clear_auto_army()
            return
        self._army = army
        self._army_active = True
        self.supply = list(army.supply)
        for (_, _, v), n in zip(self.supply_rows, self.supply):
            v.set(f"{n:g}")
        self.use_limit.set(True)
        self.show_army_label(army)
        desc = army.label if sum(self.supply) else "暂无已识别战斗单位"
        self.army_note.configure(text=f"自动估算 · {desc}。点应用后本局以手填为准。")

    def apply_live(self, token, frame):
        if (not self.in_game or self.demo or token != self._sync_token
                or getattr(frame, "clock_conflict", False)):
            return
        if type(frame.t) not in (int, float) or not self._live_time < frame.t <= 86400:
            return
        # 游戏标题能定关卡，不能定分支。旧局的任务表不能占掉本局同秒的同步机会。
        hint = live.route_hint(frame)
        if hint is None or (hint and not self.data.resolve_map(hint)):
            return
        if hint and self._auto_map:
            old, new = self._auto_map, hint
            if old != new and not (
                old in temple_clock.GATHER and new in temple_clock.GATHER
                or old in void_clock.BRANCHES and new == void_clock.MAP
            ):
                return
        # 已确认的本人不会在同一局换槽。先拦截冲突，避免挤掉待校时的正常帧。
        if resync.conflicts(self._live_owner, frame):
            self.sync_status = "本人槽位冲突 · 等待本局同步"
            return
        if self._calibration.defer(
            frame, self.game_time, self.api_status in ("未连接", "无响应")
        ):
            return
        # 手选只控制正在浏览的页面。首个已核实的本人仍要锁定本局槽位。
        if (
            self._live_owner is None and frame.lines is not None
            and frame.cid and frame.slot in (0, 1)
        ):
            self._live_owner = frame.cid, frame.slot
            self._calibration.pin(self._live_owner)
            # 先前只有玩家名而没有槽位时，允许首个已核实的本人纠正自动选择。
            if not self._manual_identity and frame.cid != self._current_commander()["id"]:
                self._sync_commander_applied = self._auto_prestige = False
        frame = self._calibration.review(frame)
        self._live_time = frame.t
        levels = getattr(frame, "difficulty", None)
        if levels is not None and levels.t == frame.t:
            self._difficulty.observe(levels)
        if self.cfg.get("auto_mutators", True):
            new = self._factors.observe(getattr(frame, "factors", None), frame.t, self.game_time)
            for key in new:
                if key in self.mutations:
                    self.preferences[key].set(True)
        self._primal.observe(frame)
        self._couple.observe(frame)
        self._pump.observe(frame)
        self._prophet.observe(frame)
        self._scientist.observe(frame)
        self._emperor.observe(frame)
        thrash = getattr(frame, "thrash", None)
        paired = getattr(frame, "paired", None)
        # 没有游戏标题时只接受唯一关卡证据，通用 AI 钟不算证据。
        if hint and not self._auto_map:
            self._auto_map = hint
        if not self.current_map and not self.manual_map and self._auto_map:
            self.current_map = self._resolve_auto_map()
            self._map_key = None
            self._refresh_map_controls()
        valid_fenix = frame.cid == "Fenix" and frame.lines is not None
        self._fenix = frame.suits if valid_fenix else None
        self.backups = (frame.backups or {}) if valid_fenix else {}
        brood = frame.brood if frame.cid == "Zagara" and frame.lines is not None else None
        if brood or self._brood.sample is not None:
            self._brood.observe(frame.t, brood, frame.ally)
        if brood and not self.args.test:
            self.logger.info(
                "扎加拉 游戏秒=%.1f P%s 在场=%s 巢穴=%s 本体=%s 冷却=%s",
                frame.t, brood.p, brood.pair, brood.nests, brood.hero, brood.cds,
            )
        self._workshop.sample = (
            frame.workshop if frame.cid == "Swann" and frame.lines is not None else None
        )
        self._spear = frame.spear if frame.cid == "Artanis" and frame.lines is not None else None
        self._evolutions = (
            frame.evolutions if frame.cid == "Abathur" and frame.lines is not None else None
        )
        self._admiral = frame.admiral if frame.cid == "Stukov" and frame.lines is not None else None
        if self._admiral and not self.args.test:
            s = self._admiral
            self.logger.info("斯托科夫 游戏秒=%.1f P%s 地堡(扎根/移动)=%s/%s 机械=%s 架起=%s 潜地=%s 周期=%s 精通=%s 科技=%s",
                             frame.t, s.p, s.root, s.walk, s.mech, s.sieged, s.buried, s.period, s.mastery, s.tech)
        self._nova = griffin.synced(self._nova, frame)
        self._nova_reserve.observe(self._nova)
        griffin.reconcile(self.skills, frame.t, self._nova)
        if self._nova and not self.args.test:
            g = self._nova
            self.logger.info("诺娃 游戏秒=%.1f P%s 矿速=%s 首建=%s 空袭=%s 空运=%s 库存=%s",
                             frame.t, g.p, g.rate, g.first, g.strike, g.lift,
                             {k: s.count for k, s in g.stocks if s.count is not None})
        self._highlord = (
            frame.highlord if frame.cid == "Alarak" and frame.lines is not None else None
        )
        if self._highlord and self._highlord.p == 2 and self._highlord.wait is not None:
            if self.skills.get(("Alarak", "main"), frame.t) < frame.t:
                self.skills.pop(("Alarak", "main"))
        if self._highlord and not self.args.test:
            h = self._highlord
            self.logger.info("阿拉纳克 游戏秒=%.1f P%d 死徒=%s 晋升者=%s 毁灭者=%s 母舰=%s 冷却=%s",
                             frame.t, h.p, h.s, h.a, h.ships, h.mother, h.wait)
        if self._evolutions and not self.args.test:
            self.logger.info("阿巴瑟 游戏秒=%.1f P%d 莽兽=%s 利维坦=%s",
                             frame.t, self._evolutions.p, self._evolutions.ground,
                             self._evolutions.air)
        self._forge = frame.forge if frame.cid == "Karax" and frame.lines is not None else None
        if self._forge and not self.args.test:
            s = self._forge
            power = s.power
            self.logger.info(
                "凯拉克斯 游戏秒=%.1f P%d 科技=%s 太阳能=%s 锻炉受损=%s 能量=%s 上限=%s 时空余秒=%s",
                frame.t, s.p, s.states, s.level, s.damaged, power.energy if power else None,
                power.maximum if power else None, power.remaining if power and not power.uncertain else None,
            )
        eclipse = frame.eclipse if frame.cid == "Vorazun" and frame.lines is not None else None
        if eclipse or self._eclipse.sample is not None:
            self._eclipse.observe(frame.t, eclipse)
        if eclipse and not self.args.test:
            rec = eclipse.recall
            self.logger.info(
                "沃拉尊 游戏秒=%.1f P%s 能量=%s 塔/卫队/时停=%s 海盗船=%d 在场卫队=%d "
                "常隐=%s 状态类型=%s 冷却秒=%s 校验=%s",
                frame.t, eclipse.p, eclipse.energy, (eclipse.pylon,eclipse.guard,eclipse.stop),
                eclipse.ships,eclipse.on_map,rec.counts if rec else None,
                rec.marker if rec else None, [round(s,1) for _,_,s in rec.units if s] if rec and rec.units is not None else None,
                (rec.reason or self._eclipse.recall.checked) if rec else None,
            )
        # 读数属于关键帧的本人。临时浏览另一位指挥官时，仍要校准本人的技能。
        known = frame.lines is not None
        self._raynor = (
            frame.ray if known and frame.cid == "Raynor" and frame.ray is not None
            else raynor.State()
        )
        queen = known and frame.cid == "Kerrigan"
        if queen:
            self._kerrigan.karax = frame.ally == "Karax" and frame.ally_p != 3
        self._kerrigan.observe(frame.t, frame.queen if queen else None)
        if known and frame.cid == "Artanis" and frame.ally:
            self._hierarch.ally = frame.ally
        clock_map = self.current_map
        if clock_map == net_clock.MAP and not self.manual_map:
            reading = getattr(frame, "purifier", None)
            self._net.observe(reading if reading is not None and reading.t == frame.t else None)
        if clock_map == cradle_clock.MAP:
            reading = getattr(frame, "cradle", None)
            if reading is not None and reading.t == frame.t:
                self._cradle.observe(reading)
        if clock_map == night_clock.MAP and self._night_clock.observe(frame.t, getattr(frame, "night", None)):
            self._night_index = None
        if clock_map in paired_routes.MAPS:
            reading = getattr(frame, "paired", None)
            if reading is not None and reading.t == frame.t:
                self._paired.observe(clock_map, reading)
        if clock_map == train_clock.MAP and not self.manual_map and not self.demo:
            self._trains.observe(frame, self._live_owner, self.data, self.game_time)
        else:
            self._trains.previous = None
        if clock_map == lock_stop.MAP and not self.manual_map:
            if self._lock_stop is None:
                self._lock_stop = lock_stop.Tracker()
            self._lock_stop.observe(
                frame, self._live_owner, self.data, self.game_time,
                self.cfg["lead_seconds"], self.alerted, self._clearance,
            )
        mission_time = getattr(frame, "ai_clock", None) if (
            clock_map in (launch_clock.MAP, molten_clock.MINERS)
            and not self.manual_map and not self.demo
        ) else None
        previous = None
        if (self.alerted or self._clearance.closed is not None) and (
            (clock_map == ascension.MAP and frame.chain) or clock_map in temple_clock.GATHER
            or (thrash and clock_map in void_clock.BRANCHES)
            or mission_time is not None
        ):
            previous = self.active_schedule()
        if mission_time is not None and mission_time.t == frame.t:
            timeline = self._launch if clock_map == launch_clock.MAP else self._miners
            timeline.observe(mission_time)
        if thrash and (clock_map == void_clock.MAP or clock_map in void_clock.BRANCHES):
            self._thrash.observe(thrash)
            branch = self._thrash.branch
            if branch and not self.manual_map:
                if self.current_map != branch:
                    self.current_map = branch
                    self._map_key = None
                self._refresh_map_controls()
        if clock_map == ascension.MAP and frame.chain:
            self._chain.observe(frame.chain)
        if self.current_map.startswith("往日神庙"):
            branch = self._temple.observe(frame.t, frame.hybrids, frame.temple_signal)
            if branch and not self.manual_map:
                if self.current_map != branch:
                    self.data.shift(branch, self.data.shifts.get(self.current_map, 0))
                self.current_map = branch
                self._map_key = None
                self._refresh_map_controls()
            # 只认本局关键帧的编队。锁定当时已过零的原始波次，避免后续“刚刚刷出”
            # 把预计时刻推到识别时刻之前，又被错误扣除一次进场时间。
            if frame.comp and not self._temple.race:
                race = next((c["race_zh"] for c in self.data.comps if c["zh"] == frame.comp), "")
                if race in temple_clock.ENTRY:
                    self._temple.past_at_identification = {
                        e["base"] for e in self.active_schedule().get("events", ())
                        if e.get("wave") and e["t"] <= self.game_time
                    }
                    self._temple.race = race
            if (frame.temple_signal and self._temple.signal == frame.temple_signal
                    and self.current_map == frame.temple_signal.branch
                    and not self.data.shifts.get(self.current_map)):
                match = temple_clock.last_gather(
                    self.data.schedules[self.current_map]["events"], frame.temple_signal, frame.t
                )
                if match:
                    base, wait = match
                    # 只保护本分支中手动推迟的波次，其他段仍可自动校时。
                    shifted = any(
                        name == self.current_map and base in group
                        for name, group in self._sections
                    )
                    # 倒计时已结束的波次不能因迟到的帧倒退、重播。
                    expected = self._temple.confirmed.get(
                        base, temple_clock.GATHER[self.current_map][base]
                    )
                    if not shifted and self.game_time < base + min(expected, wait) + 2:
                        self._temple.confirmed[base] = wait
        if previous and self.current_map == clock_map:
            self._rearm_wave_alerts(previous)
        if self.current_map == "熔火危机":
            # 旧帧没有第五、六槽时不拿其他槽位推测清场，保留已有防核读数。
            hostile = getattr(frame, "molten_hostile", None)
            contacts = getattr(frame, "molten_contacts", None)
            if contacts is None and (hostile is None or frame.contacts):
                contacts = frame.contacts
        else:
            hostile, contacts = frame.hostile, frame.contacts
        self._clearance.observe(self.current_map, frame.t, hostile)
        self._nuclear.observe(frame.t, contacts)
        if getattr(frame, "act", None) is not None:
            self._act.observe(frame)
        self._reading = True
        # update_line 确认等级时会清掉撤销记录。保留接收前的手填状态，避免补播。
        manual = set(self._undo)
        try:
            self._apply_live_data(frame)
            self._check_finished(frame, manual)
        finally:
            self._reading = False
        self.changed()
        self._refresh_recommendation()

    def _check_finished(self, frame, manual):
        """完成提示必须来自本人的自动研究。手填、缺帧、切换浏览或跳级只校准状态。"""
        cid = frame.cid
        if (
            not self.cfg["auto_upgrades"] or frame.lines is None or not cid
            or self._live_owner != (cid, frame.slot)
            or cid != self._current_commander()["id"]
        ):
            self._finish = upgrade_alerts.Finish()
            return
        tracks = self._current_upgrade_tracks()
        excluded = set()
        for track in tracks:
            tid = track["id"]
            key = cid + ":" + tid
            if (key in self._muted or key in self._uncertain or key in manual
                    or self._live_lines.get(key, (None,))[0] != frame.t):
                excluded.add(tid)
        self._finish.observe(frame, tracks, self.game_time, excluded)

    def _apply_live_data(self, frame):
        cid = frame.cid
        self.sync_status = frame.status
        self._sync_commander_id = cid
        self.sync_lines = set()
        if frame.comp and self.cfg["auto_enemy"] and not self._manual_enemy:
            c = next((x for x in self.data.comps if x["zh"] == frame.comp), None)
            if c:
                self.comp_var.set(self._m.pretty_comp_name(c))
                self.ocr_btn.configure(text="已识别")
        ally = self.data.commander_by_id.get(frame.ally)
        label = (
            "队友  "
            + ally["zh"]
            + (
                "  P" + str(frame.ally_p)
                if frame.ally_p is not None
                else "  · 威望待定"
            )
            if ally
            else "队友待确认"
        )
        self.ally_label.configure(text=label)
        if cid and frame.lines is not None and frame.troops is not None:
            self._army_sample = (cid, frame.t, frame.troops)
        else:
            # 本人槽位或兵种表不可用时，立即停止使用旧人口。
            self._army_sample = None
            self.clear_auto_army()
        if not cid:
            return
        if (
            self.cfg["auto_commander"]
            and not self._manual_identity
            and not self._sync_commander_applied
        ):
            self._sync_commander_applied = True
            self.commander_var.set(self.data.commander_by_id[cid]["zh"])
            self._on_combo_changed()
        if frame.lines is not None:
            self._loss.observe(
                self.current_map, frame, self.active_schedule().get("events", [])
            )
            # 浏览别的指挥官时仍接收本人的完成、取消和剩余时间，只更新本人升级线。
            if self.cfg["auto_upgrades"] and cid in self.data.upgrade_rules:
                self.sync_lines = set(frame.lines)
                for track in self.data.upgrade_rules[cid]["tracks"]:
                    tid = track["id"]
                    if tid in frame.lines:
                        self.update_line(
                            cid + ":" + tid, track, frame.t, frame.lines[tid]
                        )
        if self._current_commander()["id"] != cid:
            return
        if (
            self.cfg["auto_commander"]
            and not self._manual_prestige
            and frame.prestige is not None
            and (not self._auto_prestige or (
                frame.prestige > 0 and self._current_prestige_index() == 0
            ))
        ):
            self.prestige_combo.current(frame.prestige)
            self._auto_prestige = True
            self._on_combo_changed()
        if frame.lines is None:
            return
        if cid == "Swann" and frame.workshop and not self.args.test:
            f, b = frame.workshop.factory, frame.workshop.bay
            self.logger.info(
                "斯旺 游戏秒=%.1f 威望=%s 重工厂地面=%s 升空=%s 工程站=%s",
                frame.t, frame.prestige, f.ground if f else None,
                f.flying if f else None, b.states if b else None,
            )
        if cid == "Kerrigan" and frame.queen and not self.args.test:
            q = frame.queen
            self.logger.info(
                "凯瑞甘 游戏秒=%.1f 威望=%s 网络=%s 累计出虫=%s 专精=%s 资源掉落数=%s",
                frame.t, frame.prestige, q.total, q.exits, q.efficiency, q.drops,
            )
        if cid == "Raynor" and frame.ray is not None and not self.args.test:
            self.logger.info(
                "雷诺 游戏秒=%.1f 威望=%s 星轨=%s 满能=%s 星港人口=%s",
                frame.t, frame.prestige, frame.ray.total, frame.ray.full, frame.ray.bonus,
            )
        self.restore_army(cid)
        if frame.prestige is None and not self._manual_prestige:
            self.sync_status += " · 本人威望待确认"
            if not self._army or not self._army.style:
                self.ally_label.configure(text=label + "    ·    本人威望待确认")

    def update_line(self, key, track, t, state):
        previous = self._live_lines.get(key)
        old = self.track_levels.get(key, 0)
        # 手动刚点了 +1 而关键帧还没看到时不覆盖。只有确认过的自动研究才跟随取消。
        if old > max(state.target, state.done) and (
            key in self._undo or not previous or old > previous[1].done
        ):
            return
        if state.done > track["max_level"] or state.target > track["max_level"]:
            return
        before = previous[1] if previous else live.Line(0)
        # 已确认的完成等级不会回退。缺失和明确取消分开处理。
        prior_target = before.target or before.awaiting
        missing = (
            prior_target
            and state.done < prior_target
            and not state.target
            and state.seen is not None
            and prior_target not in state.seen
        )
        floor = max(before.done, state.done)
        if state.target and state.target <= floor:
            self._uncertain.add(key)
            return
        gap = bool(
            state.bad
            or missing
            or (state.target and state.target > floor + 1)
            or state.done < before.done
        )
        if state.done < floor:
            state = live.Line(floor, state.target, state.left, state.seen, state.bad)
        if gap:
            self._uncertain.add(key)
        else:
            self._uncertain.discard(key)
        if key.startswith("Mengsk:") and (
            gap or (state.done, state.target) != (before.done, before.target)
        ):
            self.logger.info(
                "升级 t=%d %s confirmed=%d target=%d seen=%s pending_check=%s",
                t,
                key,
                state.done,
                state.target,
                sorted(state.seen or ()),
                gap,
            )
        if missing:
            # 例：三级行丢失时，二级若已明确完成仍须落账。只保留三级的
            # 待核标志，不能拿丢失前的余时续算或推定取消。
            state = live.Line(floor, 0, 0, state.seen, state.bad, prior_target)
        if state.done or state.target:
            self._undo.pop(key, None)
        if state.done > before.done:
            estimated = self._research.get(key, t) if before.target == state.done else t
            earliest = previous[0] if previous else 0
            self.track_marks[key] = min(t, max(earliest, estimated))
        if state.target:
            defaults = (
                balance.TYCHUS_TIME if track["max_level"] == 5 else balance.NORMAL_TIME
            )
            self._durations[key] = max(defaults[state.target - 1], state.left)
            self._research[key] = live.finish(t, state, previous)
            self._auto_marks[key] = (self._sync_token, state.target, t)
        elif prior_target or state.done != before.done:
            self._durations.pop(key, None)
            self._research.pop(key, None)
            self._auto_marks.pop(key, None)
            if not missing and prior_target and state.done < prior_target:
                if state.done:
                    self.track_marks[key] = t
                self._nag = {k: v for k, v in self._nag.items() if k[0] != key}
        self.track_levels[key] = state.done
        self._live_lines[key] = (t, state)

    def waiting_upgrade(self, key):
        """本局自动开过的线若新帧丢了本人或记录，保留读数，待复核后再提醒。"""
        if not self.cfg["auto_upgrades"] or key not in self._live_lines or key in self._undo:
            return False
        cid, tid = key.split(":", 1)
        if self._sync_commander_id == cid and tid in self.sync_lines:
            return False
        # 连续手填两项时，前一项虽已不可撤销，仍有独立的手动计时。
        if key in self._research and key not in self._auto_marks:
            return False
        return bool(self.in_progress(key) or self.track_levels.get(key))

    def in_progress(self, key):
        v = self._live_lines.get(key)
        if not v or not self.cfg["auto_upgrades"] or key in self._undo:
            return 0
        return v[1].target if key in self._research else 0
