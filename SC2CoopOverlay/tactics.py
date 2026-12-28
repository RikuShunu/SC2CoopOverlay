import raynor, kerrigan, spear, fenix
import primal, primal_pack, couple, watergun
import zagara, vorazun, karax, abathur, alarak, nova, griffin, stukov
import temple
import lock_stop
from ui import tk, FONT, LINE, GOLD, RED, DIM, FG, ICE, BG, SOFT, PANEL, pool, risk
import balance
import danger
import engine


class Tactics:
    session_id = 0

    def clear_session(self):
        self.skills = {}
        self.task_inputs = {}
        self._detail_key = None
        if hasattr(self, "army_choice"):
            self.army_choice.set(danger.PROFILES[0])

    def risk(self, event, comp):
        units, tier = pool(self, event, comp)
        if not tier:
            units = []
        hidden = [u for u in units if risk(u, event["t"])]
        return danger.evaluate(
            self.stats,
            self._current_commander()["id"],
            getattr(self, "supply", []),
            self.army_choice.get(),
            self._current_prestige_index(),
            units,
            event,
            hidden,
            self.preferences["unseen"].get(),
            self._army,
        )

    def add_tactics(self, f):
        p = self.px
        self.clear_session()
        self.army_choice = tk.StringVar(value=danger.PROFILES[0])
        row = self._frame(f)
        row.pack(fill="x")
        self._txt(row, "本局主力", FG, 10, True).pack(side="left")
        self._combo(
            row, self.army_choice, danger.PROFILES, 12, on_change=self.changed
        ).pack(side="right")
        self.threat_box = self._txt(
            f, "", GOLD, 9, True, wraplength=p(337), justify="left"
        )
        self.threat_box.pack(fill="x", pady=p(7))
        self.risk_strip = tk.Canvas(
            f, width=p(350), height=p(37), bg=BG, highlightthickness=0
        )
        self.risk_strip.pack(fill="x")
        self._strip_key = None
        self._txt(
            f,
            "按候选敌军评估，非实际伤害。可按打法覆盖人口推断。",
            DIM,
            8,
            wraplength=p(354),
        ).pack(fill="x")
        self.detail = self._frame(f, PANEL)
        self.detail.pack(fill="x", pady=p(9))
        self._txt(f, "波次校时", FG, 10, True).pack(anchor="w")
        row = self._frame(f)
        row.pack(fill="x", pady=p(4))
        for title, n in [
            ("提前 5 秒", -5),
            ("推迟 5 秒", 5),
            ("刚刚刷出", "now"),
            ("重置", 0),
        ]:
            self._btn(row, title, lambda x=n: self.adjust(x)).pack(
                side="left", padx=p(2), expand=True, fill="x"
            )
        self.segment_btn = self._btn(f, "神庙本段推迟 20 秒", self.toggle_section)
        self.shift_info = self._txt(f, "", ICE, 9, wraplength=p(350))
        self.shift_info.pack(fill="x")
        self._txt(
            f,
            "刚刚刷出按最近的固定红点对齐，限 45 秒内。只改本局本分支。",
            DIM,
            8,
            wraplength=p(348),
        ).pack(fill="x", pady=p(4))
        self.sync_info = self._txt(f, "", DIM, 8, wraplength=p(345))
        self.sync_info.pack(fill="x", pady=p(5))

    def current_section(self):
        if self.in_game and self.current_map.startswith("往日神庙"):
            group = temple.segment(
                self.game_time,
                self.active_schedule().get("events", ()),
                self.data.shifts.get(self.current_map, 0),
            )
            if group:
                return self.current_map, group

    def toggle_section(self):
        section = self.current_section()
        if section:
            self._keep_expired_wave_closed()
            self._sections.symmetric_difference_update([section])
            self.changed()

    def _keep_expired_wave_closed(self):
        # 人工校时不要让已超过战术显示时限的一波重新挤回卡片。
        # 仅因下一波预警临时切走时，不应把它当成已清场。
        events = self.active_schedule().get("events", ())
        previous = next(
            (e for e in reversed(events) if e["wave"] and e["t"] <= self.game_time),
            None,
        )
        if previous and self.game_time - previous["t"] >= balance.GUIDANCE_LIMIT:
            self._clearance.dismiss((self.current_map, previous["t"]), events)

    def adjust(self, n):
        k = self.current_map
        if k == "虚空撕裂":
            self.shift_info.configure(text="路线待确认，可在总览手动选择左、右分支。")
            return
        if not self.in_game or not k or k == "亡者之夜":
            return
        old = self.data.shifts.get(k, 0)
        reset_sections = n == 0
        if n == "now":
            # 运输机进度触发的窗口只有估计中位数，不能用来校准全图。
            fixed = (
                e for e in self.active_schedule()["events"]
                if e["wave"] and not e.get("window")
            )
            nearest = min(fixed, key=lambda e: abs(e["t"] - self.game_time), default=None)
            if nearest is None or abs(nearest["t"] - self.game_time) > 45:
                self.shift_info.configure(text="45 秒内没有固定红点，请用 ±5 秒微调。")
                return
            n = round(old + self.game_time - nearest["t"])
        elif n:
            n += old
        self._keep_expired_wave_closed()
        if reset_sections:
            self._sections = {key for key in self._sections if key[0] != k}
            if k == lock_stop.MAP:
                # “刚刚刷出”恰好对齐也会算出 0，只有明确恢复才撤销时停估算。
                self._lock_stop = None
        self.data.shift(k, n)
        if reset_sections:
            # 显式恢复交回自动校时。“刚刚刷出”恰巧算出 0 时仍是人工接管。
            self.data.shifts.pop(k, None)
        self.changed()

    def quick_skill(self):
        if not self.in_game:
            return
        cid = self._current_commander()["id"]
        if cid in ("Vorazun", "Nova") or (cid == "Alarak" and self._current_prestige_index() == 2):
            self.cast("main")
        elif self.collapsed:
            self._toggle_collapsed()
            self.page(5)
        else:
            self.page(5)

    def cast(self, what):
        if not self.in_game:
            return
        cid = self._current_commander()["id"]
        if cid == "Vorazun":
            self._eclipse.mark(self._current_prestige_index(), what, self.game_time)
            self.changed()
            return
        if cid == "Dehaka" and self._current_prestige_index() == 2:
            if what == "undo":
                for i in range(3):
                    self._primal.pack.mark(i, self.game_time, undo=True)
            elif what in ("pack0", "pack1", "pack2"):
                self._primal.pack.mark(int(what[-1]), self.game_time)
            self.changed()
            return
        if cid == "Zagara":
            self._brood.mark(self._current_prestige_index(), what, self.game_time)
            self.changed()
            return
        if cid == "Kerrigan":
            self._kerrigan.cast(what, self.game_time)
            self.changed()
            return
        if cid == "Nova":
            griffin.mark(self, what)
            self.changed()
            return
        key = cid, what
        if what == "undo":
            self.skills.pop((cid, "main"), None)
            self.skills.pop((cid, "guard"), None)
        else:
            self.skills[key] = self.game_time
        self.changed()

    def make_detail(self, cid, prestige):
        f = self.detail
        p = self.px
        for w in f.winfo_children():
            w.destroy()
        self._txt(
            f, self._current_commander()["zh"] + f"   P{prestige}", ICE, 10, True
        ).pack(anchor="w", padx=p(8), pady=p(5))
        self.note = self._txt(f, "", FG, 9, wraplength=p(333))
        self.note.pack(fill="x", padx=p(8))
        self.cells = {}
        row = self._frame(f, PANEL)
        row.pack(fill="x", padx=p(7), pady=p(6))

        def button(text, fn):
            self._btn(row, text, fn).pack(side="left", padx=p(2))

        def field(name, label, maxval, default, index, cols=2, start=0):
            box = self._frame(row, SOFT)
            box.grid(
                row=index // cols,
                column=index % cols,
                padx=p(2),
                pady=p(2),
                sticky="ew",
            )
            row.columnconfigure(index % cols, weight=1)
            self._txt(box, label, FG, 8).pack(side="left", padx=p(3))
            current = self.task_inputs.get((cid, name), default)
            if cid == "Fenix" and current == "—":
                current = str(fenix.numbers(self).get(name, "—"))
            v = tk.StringVar(value=current)
            self.cells[name] = v

            def setv():
                self.task_inputs[cid, name] = v.get()
                if cid == "Fenix" and v.get() == "—":
                    v.set(str(fenix.numbers(self).get(name, "—")))
                self.changed()

            values = ["—"] + list(map(str, range(start, maxval + 1)))
            self._combo(box, v, values, 3, on_change=setv).pack(
                side="right", padx=p(2), pady=p(3)
            )

        if cid == "Dehaka":
            if prestige == 3:
                for i, key in enumerate(primal.LEVELS):
                    field(key, primal.NAMES[i] + "等级", 15, "—", i, start=1)
            elif prestige == 2:
                for i, name in enumerate(primal_pack.NAMES):
                    button(name, lambda i=i: self.cast(f"pack{i}"))
                button("清手计", lambda: self.cast("undo"))
        elif cid == "Zagara":
            actions = zagara.ACTIONS[prestige]
            for key, name in actions.items():
                button(name, lambda k=key: self.cast(k))
            if actions:
                button("清除手计", lambda: self.cast("undo"))
        elif cid == "Kerrigan":
            if prestige != 1:
                button("已下虫", lambda: self.cast("worm"))
            button("已开光环", lambda: self.cast("aura"))
            button("已放定身波", lambda: self.cast("wave"))
            button("重置", lambda: self.cast("undo"))
            row = self._frame(f, PANEL)
            row.pack(fill="x", padx=p(7), pady=p(2))
            if prestige != 1:
                field("network", "手计总数", 100, "—", 0)
            box = self._frame(row, SOFT)
            box.grid(row=0, column=1, sticky="ew", padx=p(2))
            row.columnconfigure(1, weight=1)
            self._txt(box, "技能专精", FG, 8).pack(side="left", padx=p(3))
            var = tk.StringVar(value=self.task_inputs.get((cid, "efficiency"), "自动"))
            self.cells["efficiency"] = var

            def change_tech():
                self.task_inputs[cid, "efficiency"] = var.get()
                self.changed()

            self._combo(
                box, var, ["自动", "已学", "未学"], 5, on_change=change_tech
            ).pack(side="right", pady=p(3))
        elif cid == "Vorazun":
            button("已时停", lambda: self.cast("main"))
            button("已召唤暗影卫队", lambda: self.cast("guard"))
            button("清除记录", lambda: self.cast("undo"))
        elif cid == "Nova":
            field("discount", "空袭精通", 30, "—", 0)
            field("mastery", "核弹精通", 30, "—", 1)
            if prestige == 1:
                box = self._frame(row, SOFT)
                box.grid(row=1, column=0, padx=p(2), pady=p(2), sticky="ew")
                self._txt(box, "首建", FG, 8).pack(side="left", padx=p(3))
                var = tk.StringVar(value=self.task_inputs.get((cid, "first"), "自动"))
                self.cells["first"] = var

                def save_first():
                    self.task_inputs[cid, "first"] = var.get()
                    self.changed()

                self._combo(box, var, ["自动", *nova.FIRST], 6, on_change=save_first).pack(
                    side="right", padx=p(2), pady=p(3)
                )
                for i, (unit, _) in enumerate(griffin.visible(self, prestige).units):
                    field(unit.icon, unit.name, 5, "—", i+3)
            actions = [("刚用空袭","strike"), ("空袭就绪","ready")]
            if prestige == 2:
                actions.append(("刚空运","lift"))
            actions += [("刚用核弹","main"), ("撤销","undo")]
            controls = self._frame(f, PANEL)
            controls.pack(fill="x", padx=p(6))
            for name, key in actions:
                self._btn(controls, name, lambda k=key: self.cast(k)).pack(side="left", padx=p(1))
        elif cid == "Raynor" and prestige != 1:
            cols = 3 if prestige == 3 else 2
            field("orbitals", "轨道基地", 100, "—", 0, cols)
            field("charged", "满能", 100, "—", 1, cols)
            if prestige == 3:
                field("starport", "空军人口", 200, "—", 2, 3)
        elif cid == "Alarak":
            field("s", "现有死徒", 60, "—", 0)
            field("a", "晋升者", 30, "—", 1)
            field("reserve", "最低保留", 20, str(balance.SUPPLICANT_RESERVE), 2)
            field("use", "本轮献祭数", 30, "—", 3)
            if prestige == 1:
                field("maxed", "满级机械", 100, "—", 4)
            if prestige == 2:
                controls = self._frame(f, PANEL)
                controls.pack(fill="x", padx=p(7))
                for name, key in (("刚用供奉我", "main"), ("撤销手计", "undo")):
                    self._btn(controls, name, lambda k=key: self.cast(k)).pack(side="left", padx=p(2))
        elif cid == "Fenix":
            for i, name in enumerate(
                ["军团士兵", "使徒", "不朽者", "巨像", "侦察机", "航母"]
            ):
                field(name, name, 40, "—", i, 3)
        self._txt(
            f,
            (
                "用完技能点对应图标校时。？表示请核对技能栏。"
                + ("手计由你逐次点虫，选 — 恢复估算。" if prestige != 1 else "")
            )
            if cid == "Kerrigan"
            else "能表示等回能，冷表示等冷却。显示较慢的一项。\n技能共用能量，时间分别估算。"
            if cid == "Artanis"
            else ("点击时停或卫队图标校时。能量按最近快照外推，三项共用。"
                  + ("\n紧急召回只计常隐主力，— 表示待核对。" if prestige == 1 else
                     "\n卫队按普通部署记批次，≥ 表示仅统计到部分记录。" if prestige == 3 else ""))
            if cid == "Vorazun"
            else ("P1 无终极进化，挂件收起六颗球。" if prestige == 1 else
                  "左红莽兽，右蓝利维坦。问号表示待同步。只计本人在场成体。"
                  + ("P3 每组最多亮三颗，悬停看实数。" if prestige == 3 else ""))
            if cid == "Abathur"
            else "○ 未研究　◐ 在研　◆ 完成　? 待同步。满能按不再施放技能估算，挂件悬停可查详情。"
            if cid == "Karax"
            else "上面是当前读数。下拉框用于本局手动覆盖，选回 — 恢复自动。满能按每座 200 算，缺数据时留空。"
            if cid == "Raynor" and prestige != 1
            else "亮点是已激活的勇士，数字只计普通备用机体。选 — 恢复自动。"
            if cid == "Fenix"
            else watergun.hint(prestige)
            if cid == "Tychus"
            else couple.hint(prestige)
            if cid == "Horner"
            else primal.hint(prestige)
            if cid == "Dehaka"
            else stukov.hint(prestige)
            if cid == "Stukov"
            else ("— 跟随同步。按矿速不变、不再花矿估算。核弹用后请标记。"
                  + ("五格为库存，绿灯完成、半黄在研、空心未研、? 待核对。" if prestige == 1 else ""))
            if cid == "Nova"
            else "— 跟随同步，未填时按每位晋升者献祭一次。没有晋升者时仅按手动预算提醒。"
            if cid == "Alarak"
            else "只在有对应风险时提醒，日常面板项目不重复播报。",
            DIM,
            8,
            wraplength=p(330),
        ).pack(fill="x", padx=p(8), pady=(0, p(7)))
        self.root.after_idle(self._fit_height)

    def plan(self, cid, p, sec, wave, comp):
        """只算建议。msg 给战术页，alarm 是本秒要弹的短句。主提醒在 ui.update_pet 统一排序。"""
        now = self.game_time

        def val(name, default=None):
            v = self.task_inputs.get((cid, name))
            if cid == "Fenix" and (not v or v == "—"):
                return fenix.numbers(self).get(name, default)
            return int(v) if v and v != "—" else default

        risk = self.risk(wave, comp)
        soon = sec is not None and 27 < sec <= 35
        msg = ""
        alarm = ""
        if cid == "Zagara":
            state = zagara.visible(self)
            if state:
                msg = ("演示样例　" if self.demo else "") + state.explain()
                alarm = state.alarm()
            else:
                msg = "进入对局后，按威望显示孵化、构造体或虫道与感染空投。"
        elif cid == "Abathur":
            roster = abathur.visible(self)
            if p == 1:
                msg = "精华贮藏者 · 无法进化为莽兽或利维坦。"
            elif roster:
                msg = ("演示样例　" if self.demo else "六君子　") + roster.detail()
            else:
                msg = "进游戏后按本人莽兽和利维坦的在场数量亮球。"
        elif cid == "Karax":
            eta = sec if wave and not wave.get("window") and sec and sec > 0 else None
            forge = karax.visible(self, eta)
            msg = (("演示样例　" if self.demo else "") + forge.detail()
                   if forge else "进游戏后显示防御和太阳锻炉科技、回能和预计满能时间。")
        elif cid == "Swann":
            state = self._workshop.visible(self)
            msg = (("演示样例　" if self.demo else "") + state.detail()
                   if state else "等待本人重工厂与工程站的快照。")
        elif cid == "Artanis":
            state = spear.visible(self)
            msg = (("演示样例　" if self.demo else "") + state.detail()
                   if state else "进游戏后显示亚顿之矛回能和面板技能时间。")
        elif cid == "Kerrigan":
            state = kerrigan.visible(self)
            if state:
                msg = ("演示样例　" if self.demo else "") + state.explain()
                msg += "  ·  " + ("专精已计入" if state.efficiency else "基础冷却")
                alarm = state.alarm(sec)
            else:
                msg = "进入对局后显示吸收光环和定身波。"
        elif cid == "Raynor":
            state = raynor.visible(self)
            if p == 1:
                msg = "死水元帅 · 无矿骡。可为隐形或埋地单位预留析象扫描。"
            elif not state:
                msg = "进入对局后显示轨道控制基地读数，演示中可预览。"
            else:
                msg = state.label(p)
                if self.demo:
                    msg = "演示样例  " + msg
                elif any(
                    v != "—"
                    for (owner, key), v in self.task_inputs.items()
                    if owner == "Raynor" and (p == 3 or key != "starport")
                ):
                    msg += "  ·  含手填"
                elif state.total is not None:
                    msg += "  ·  最近快照"
                if state.full:
                    msg += "\n" + (
                        "留一次扫描，其余能量可补矿骡。"
                        if risk.detection
                        else "有轨道控制基地满能，可补矿骡。"
                    )
                if p == 3:
                    msg += "\n维京、女妖、战巡每人口加 1%，只计在场单位。"
        elif cid == "Vorazun":
            units, tier = pool(self, wave, comp)
            eta = sec if wave and not wave.get("window") and sec and sec > 0 else None
            state = vorazun.visible(self, eta, vorazun.air_risk(units, tier))
            if state:
                msg = ("演示样例  " if self.demo else "") + state.detail()
                alarm = state.alarm(eta, risk.level)
                major = next((e for e in self.active_schedule().get("events", [])
                              if e["wave"] and 0 < e["t"] - now < state.period + 20
                              and self.risk(e, comp).level in ("极高", "高")), None)
                if major and state.stop is not None and major["t"] >= now + state.stop:
                    msg += "\n时停可留给 " + engine.fmt_time(major["t"]) + " 的高危波。"
            else:
                msg = "进入对局后显示亚顿之矛、时停和威望读数。"
        elif cid == "Nova":
            label = "战术聚变打击"
            info = griffin.visible(self, p)
            end, cd = info.nuke_end, info.nuke_period
            left = end - now
            msg = ("演示样例　" if self.demo else "") + info.detail()
            if "skill" in self.hotkey_map:
                msg += " · Ctrl+Shift+F9 标记"
            upcoming = [
                e
                for e in self.active_schedule().get("events", [])
                if info.nuke is not None and e["wave"] and not e.get("window") and 0 < e["t"] - now < cd + 20
            ]
            major = next(
                (e for e in upcoming if self.risk(e, comp).level in ("极高", "高")),
                None,
            )
            if major and major["t"] >= end:
                msg += "\n可留给 " + engine.fmt_time(major["t"]) + " 的高危波。"
            if info.nuke_alert and 0 < left <= 8:
                alarm = "聚变打击充能将满"
            if info.nuke_alert and -5 < left <= 0:
                alarm = "聚变打击充能预计已满"
            if info.nuke is not None and soon and left <= sec and risk.level in ("高", "极高"):
                alarm = "这波可留" + label
        elif cid == "Alarak":
            eta = wave["t"] - now if wave and not wave.get("window") and wave.get("t",0) > now else None
            lord = alarak.visible(self, p, eta)
            msg = ("演示样例　" if self.demo else "") + lord.detail()
            budget = lord.use or val("use") is not None or val("reserve") is not None
            if lord.missing and budget and soon and wave and not wave.get("window"):
                alarm = f"死徒缺 {lord.missing} 名"
        elif cid == "Tychus":
            state = watergun.visible(self, self.wave_view())
            msg = ("演示样例　" if self.demo else "") + state.detail()
        elif cid == "Horner":
            state = couple.visible(self, self.wave_view(), *pool(self, wave, comp))
            msg = ("演示样例　" if self.demo else "") + state.detail()
        elif cid == "Dehaka":
            state = primal.visible(self, self.wave_view(), *pool(self, wave, comp))
            msg = ("演示样例　" if self.demo else "") + state.detail()
        elif cid == "Fenix":
            state = fenix.visible(self)
            msg = state.detail()
            empty = [
                k for i, k in enumerate(fenix.RESERVES)
                if val(k) == 0 and state.active[i] is not False
                and (state.active[i] or self.task_inputs.get((cid, k)) == "0")
            ]
            if empty:
                msg += "\n无备用  " + "、".join(empty)
                if soon:
                    alarm = empty[0] + ("等" if len(empty) > 1 else "") + "无备用"
        elif cid == "Stukov":
            msg = ("演示样例　" if self.demo else "") + stukov.visible(self, p).detail()
        else:
            msg = (
                "关注  " + risk.reasons
                if risk.reasons
                else "选择编队后，按实际波次的候选兵种评估。"
            )
        if not self.in_game:
            alarm = ""
        return risk, msg, alarm

    def coach(self, cid, sec, wave, comp):
        p = self._current_prestige_index()
        detail_key = (cid, p)
        if cid == "Nova" and p == 1:
            detail_key += (griffin.visible(self, p).first,)
        if self._detail_key != detail_key:
            self._detail_key = detail_key
            self.make_detail(cid, p)
        if cid == "Fenix":
            reserves = fenix.numbers(self)
            for name, cell in self.cells.items():
                if self.task_inputs.get((cid,name), "—") == "—":
                    value = str(reserves.get(name, "—"))
                    if cell.get() != value:
                        cell.set(value)
        result, msg, alarm = self.plan(cid, p, sec, wave, comp)
        off = cid in self._coach_off
        if off or not self.in_game:
            alarm = ""
        text = (
            (result.level + "  ·  " + result.short())
            if result.targets
            else (
                "全隐 · 带反隐"
                if self.preferences["unseen"].get()
                else "威胁评估 · 等待编队"
                if not comp
                else "暂无重点目标"
            )
        )
        color = RED if result.level == "极高" else GOLD if result.level == "高" else FG

        def draw(w, t, fg):
            if w.cget("text") != t or w.cget("fg") != fg:
                w.configure(text=t, fg=fg)
                if self._page == 5 and not self.collapsed:
                    self.root.after_idle(self._fit_height)

        draw(self.coach_text, text, color)
        draw(self.coach_toggle, "○" if off else "●", DIM if off else ICE)
        units, tier = pool(self, wave, comp)
        roster = set(units) if tier else set()
        if wave:
            roster.update(
                i.partition("*")[0] for i in wave.get("meta", "").split("|")[1:]
            )
        stamp = (frozenset(roster), result.detection, result.profile)
        if stamp != self._strip_key:
            self._strip_key = stamp
            c = self.risk_strip
            c.delete("all")
            px = self.px
            entries = [danger.RULES[name] for name in roster if name in danger.RULES]

            def rank(test):
                return max(
                    [
                        3 if n >= 9 else 2 if n >= 7 else 1
                        for n, side, kind, _ in entries
                        if test(side, kind)
                    ]
                    or [0]
                )

            grades = [
                rank(lambda s, k: "G" in s),
                rank(lambda s, k: "A" in s),
                rank(lambda s, k: k in ("范围", "自爆")),
                rank(lambda s, k: k == "控制"),
                3 if result.detection else 0,
            ]
            for i, (name, g) in enumerate(
                zip(("对地", "对空", "范围", "控制", "隐埋"), grades)
            ):
                x = i * 72
                tint = [DIM, ICE, GOLD, RED][g]
                c.create_text(
                    px(x + 1),
                    px(10),
                    text=name,
                    anchor="w",
                    fill=tint,
                    font=(FONT, 8, "bold"),
                )
                for j in range(3):
                    xx = x + 20 * j
                    c.create_rectangle(
                        px(xx),
                        px(23),
                        px(xx + 17),
                        px(27),
                        fill=tint if j < g else LINE,
                        width=0,
                    )
        draw(
            self.threat_box,
            result.profile + "  /  " + text + "\n" + result.advice,
            color,
        )
        draw(self.note, msg, FG)
        k = self.current_map
        section = self.current_section()
        if section:
            if not self.segment_btn.winfo_manager():
                self.segment_btn.pack(before=self.shift_info, fill="x", pady=2)
            times = " / ".join(engine.fmt_time(x) for x in section[1])
            draw(
                self.segment_btn,
                ("撤销本段 +20 秒" if section in self._sections else "本段推迟 20 秒")
                + "  "
                + times,
                ICE,
            )
        elif self.segment_btn.winfo_manager():
            self.segment_btn.pack_forget()
        draw(
            self.shift_info,
            (k + (" · 集结已同步" if self._temple.signal and self._temple.signal.branch == k else "")
             + ((" · 正在复核路线" if self._thrash.checking else " · 路线和计时已同步")
                if k == self._thrash.branch and not self.manual_map else "")
             + (" · 等待本局路线" if k == "虚空撕裂" else "")
             + (self._chain.status(self.game_time) if k == "升格之链" and not self.demo else "")
             + f"   当前偏移 {self.data.shifts.get(k, 0):+d} 秒")
            if k and k != "亡者之夜"
            else "等待可校准的固定时间表",
            ICE,
        )
        draw(
            self.sync_info,
            "升级识别  ·  "
            + (
                "演示数据"
                if self.demo
                else self.sync_status
                if self.in_game
                else "等待开局"
            ),
            DIM,
        )
        return alarm
