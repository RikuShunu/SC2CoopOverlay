import raynor, bridge, queen, kerrigan
import waveclock, fenixstrip, hierarch, spear, fenix
from dataclasses import replace as replace_view
import blueprint, battle
import brood_ui, zagara, swarm_panel
import eclipse, vorazun
import karax, solar_ui
import abathur, evolution_ui
import primal, primal_ui
import couple, couple_ui
import watergun, water_ui
import zeratul, prophet_ui
import lab_ui
import imperial_ui
import highlord_ui, dialogue, ghost_ui, admiral_ui
import desktop
from launch_row import LaunchRow

"""Commander panel and compact instruments."""

import tkinter as tk
import upgrade_alerts
import mutation_watch
from night_clock import night_events, night_phase
import balance, petview, dial
from tkinter import ttk
import math
import time

BG = "#0c1625"
PANEL = "#142338"
SOFT = "#1c3047"
LINE = "#263e55"
FG = "#eef6ff"
DIM = "#9db2c9"
ICE = "#60e1d5"
GOLD = "#ffca70"
RED = "#ff847e"
FONT = "Microsoft YaHei UI"
PORTRAITS = {
    "Raynor": bridge.artwork, "Kerrigan": queen.artwork, "Artanis": hierarch.artwork,
    "Swann": blueprint.artwork, "Zagara": brood_ui.artwork, "Vorazun": eclipse.artwork,
    "Karax": solar_ui.artwork, "Abathur": evolution_ui.artwork,
    "Alarak": highlord_ui.artwork,
    "Nova": ghost_ui.artwork,
    "Stukov": admiral_ui.artwork,
    "Fenix": fenixstrip.artwork,
    "Dehaka": primal_ui.artwork,
    "Horner": couple_ui.artwork,
    "Tychus": water_ui.artwork,
    "Zeratul": prophet_ui.artwork,
    "Stetmann": lab_ui.artwork,
    "Mengsk": imperial_ui.artwork,
}
METER_CLICKS = {"Kerrigan": queen.click, "Zagara": brood_ui.click, "Vorazun": eclipse.click, "Dehaka": primal_ui.click}
TRACK_NAMES = dict(
    ground_attack="地面武器",
    ground_armor="地面护甲",
    shield="等离子护盾",
    air_attack="空中武器",
    air_armor="空中护甲",
    infantry_attack="步兵武器",
    infantry_armor="步兵护甲",
    vehicle_attack="车船武器",
    vehicle_armor="车船护甲",
    melee_attack="近战攻击",
    missile_attack="远程攻击",
    attack="武器",
    armor="护甲",
    defense="护甲",
)


# Short reminders are checks, not assertions about a player's current resources.
BEZELS = {
    "Raynor": ("#eaba74", "#89ceff", "#142840", "marshal"),
    "Kerrigan": ("#ab4b76", "#f9a9f4", "#2f1431", "queen"),
    "Artanis": ("#e8c477", "#83e8ff", "#142441", "crown"),
    "Swann": ("#e49237", "#ffe79d", "#302319", "gear"),
    "Zagara": ("#d28259", "#f2b1fc", "#381936", "swarm"),
    "Vorazun": ("#a884db", "#91f4b7", "#211935", "eclipse"),
    "Karax": ("#dd9b58", "#83e8f5", "#2c2230", "forge"),
    "Abathur": ("#8bb345", "#d2fe91", "#16281c", "toxin"),
    "Alarak": ("#b93250", "#ffacb8", "#250f1e", "fang"),
    "Nova": ("#729fc9", "#94eaff", "#102442", "scope"),
    "Stukov": ("#b59674", "#deacff", "#261c36", "admiral"),
    "Fenix": ("#dedde2", "#ffab48", "#122236", "purifier"),
    "Dehaka": ("#bba581", "#c6ed79", "#242915", "bone"),
    "Horner": ("#ff8dac", "#ffd2d0", "#331b30", "jet"),
    "Tychus": ("#527fb8", "#f3c478", "#132a42", "gun"),
    "Zeratul": ("#397465", "#adff62", "#0b2528", "void"),
    "Stetmann": ("#8888ef", "#cdff52", "#221d43", "atom"),
    "Mengsk": ("#d6a552", "#ffe6b7", "#471c29", "imperial"),
}


class Interface(petview.PetControls):
    def prepare_pet(self):
        import json, os

        self.asset_dir = getattr(
            self._m, "FIXTURE_DIR", os.path.join(self._m.BASE_DIR, "data")
        )
        try:
            with open(
                os.path.join(self.asset_dir, "forecast.json"), encoding="utf8"
            ) as f:
                self.totals = json.load(f)
        except (OSError, ValueError):
            self.totals = {}
        self.peers = self._m.read("peer")
        self._sprites = {}
        self._hover = False
        self._nag = {}
        self._bars = ()
        self._durations = {}
        self._coach_off = (
            set(self.cfg.get("coach_off", []))
            if isinstance(self.cfg.get("coach_off"), list)
            and all(isinstance(x, str) for x in self.cfg["coach_off"])
            else set()
        )
        self._research = {}
        self._reminders = []
        self._daily = None
        self._message = ""
        self._pet_signature = None
        self._pressed = None
        self._key_color = "#010203"
        self.pet = tk.Canvas(
            self.root,
            width=self.px(264),
            height=self.px(119),
            highlightthickness=0,
            bd=0,
            bg=self._key_color,
            cursor="fleur",
        )
        self.pet.bind("<Motion>", self.on_pointer)
        self.pet.bind("<Control-MouseWheel>", self.wheel_zoom)
        self.root.bind("<Control-Key-0>", self.reset_zoom)
        self.pet.bind("<ButtonPress-1>", self._pet_down)
        self.pet.bind("<B1-Motion>", self._pet_move)
        self.pet.bind("<ButtonRelease-1>", self._pet_up)
        self.pet.bind("<Button-2>", self._pet_aux)
        self.pet.bind("<Button-3>", self._pet_aux)
        for entering, evt in [(True, "<Enter>"), (False, "<Leave>")]:
            self.pet.bind(evt, lambda e, h=entering: self.hover_pet(h))
        self.tip = self._txt(self.header, "", GOLD, 9, True, wraplength=self.px(350))

    def _pet_aux(self, e):
        if not self.locked and self.collapsed:
            if e.num == 2:
                return self.dismiss_guidance(e)
            if not primal_ui.click(self, e, undo=True):
                self._toggle_collapsed()
        return "break"

    def _pet_target(self, e):
        layout = self.pet_layout()
        if not (0 <= e.x < layout.w and 0 <= e.y < layout.h):
            return None
        return (
            self._sync_token, self.in_game, self.demo, self._current_commander()["id"],
            self._current_prestige_index(), layout, self._pet_hit(e, layout),
        )

    def _pet_down(self, e):
        self._pressed = None
        if self.locked or not self.collapsed:
            return
        self._pressed = (e.x_root, e.y_root, self._pet_target(e))
        self._drag_start(e)

    def _pet_move(self, e):
        if self.locked or not self.collapsed or not self._pressed:
            return
        x, y, target = self._pressed
        if target is not None:
            if max(abs(e.x_root - x), abs(e.y_root - y)) < self.px(4):
                return
            # 一旦开始拖动，回到起点再松手也不触发技能校时。
            self._pressed = (x, y, None)
        self._drag_move(e)

    def _pet_up(self, e):
        press, self._pressed = self._pressed, None
        if not press or self.locked or not self.collapsed:
            return
        x, y, target = press
        if target is None or max(abs(e.x_root - x), abs(e.y_root - y)) >= self.px(4):
            return
        if target != self._pet_target(e):
            return
        click = METER_CLICKS.get(self._current_commander()["id"])
        if click and click(self, e):
            return
        self._toggle_collapsed()

    def _pet_hit(self, e, L):
        x = (e.x - L.gx) / L.g + 103
        y = (e.y - L.gy) / L.g + 35
        row = int((y - 77 + len(self._bars) * 8) // 16) if 183 < x < 264 else -1
        over = 103 <= x <= 264 and 35 <= y <= 120
        cid = self._current_commander()["id"]
        if cid == "Swann":
            row, over = blueprint.hit(x - 103, y - 35, self._bars, self.in_game)
        if cid == "Vorazun":
            row, over = eclipse.hit(L,e.x,e.y,len(self._bars))
        elif cid == "Karax":
            row, over = solar_ui.hit(L, e.x, e.y, len(self._bars), self._current_prestige_index())
        elif cid == "Stukov":
            row, over = admiral_ui.hit(L, e.x, e.y, len(self._bars), self._current_prestige_index())
        elif cid == "Nova":
            row, over = ghost_ui.hit(L, e.x, e.y, len(self._bars))
        elif cid == "Alarak":
            row, over = highlord_ui.hit(L, e.x, e.y, len(self._bars))
        elif cid == "Tychus":
            row, over = water_ui.hit(L, e.x, e.y, self._bars, self._current_prestige_index(), self.in_game)
        elif cid == "Zeratul":
            row, over = prophet_ui.hit(L, e.x, e.y)
        elif cid == "Stetmann":
            row, over = lab_ui.hit(L, e.x, e.y, self._bars, getattr(self, "_lab_view", None))
        elif cid == "Mengsk":
            row, over = imperial_ui.hit(L, e.x, e.y, self._bars, getattr(self, "_empire_view", None))
        elif cid == "Horner":
            row, over = couple_ui.hit(L, e.x, e.y, len(self._bars), self._current_prestige_index(), self.in_game)
        elif cid == "Dehaka":
            row, over = primal_ui.hit(L, e.x, e.y, len(self._bars), self._current_prestige_index(), self.in_game)
        elif cid == "Abathur":
            row, over = swarm_panel.hit(
                x - 103, y - 35, len(self._bars),
                self.in_game and self._current_prestige_index() != 1, True,
            )
        elif cid in METER_CLICKS:
            row, over = swarm_panel.hit(
                x - 103,
                y - 35,
                len(self._bars),
                self.in_game,
                cid == "Zagara" or self._current_prestige_index() == 1,
            )
        if self._current_commander()["id"] in ("Raynor", "Artanis"):
            p = self._current_prestige_index()
            ray = self._current_commander()["id"] == "Raynor"
            row, over = bridge.hit(
                x - 103, y - 35, len(self._bars), ray and self.in_game and p != 1, p == 3
            )
            if not ray and self.in_game:
                skill = hierarch.hit(L, e.x, e.y, p)
                if skill is not None:
                    row, over = skill, True
        return row, over, fenixstrip.index(L, e.x, e.y)

    def on_pointer(self, e):
        if not self.collapsed or self.locked:
            return
        # 拖动判定也会调用 _pet_hit。只有移动光标才更新用于重新定位灯位的坐标。
        cid = self._current_commander()["id"]
        if cid == "Stetmann":
            self._lab_point = (e.x, e.y)
        elif cid == "Mengsk":
            self._imperial_point = (e.x, e.y)
        row, over, cell = self._pet_hit(e, self.pet_layout())
        if (
            row != getattr(self, "_hover_row", -1)
            or self._hover != over
            or cell != getattr(self, "_hover_cell", -1)
        ):
            self._hover_cell = cell
            self._hover_row = row
            self._hover = over
            self.update_pet()

    def _clear_hover(self):
        self._lab_point = None
        self._imperial_point = None
        self._hover_cell = self._hover_row = -1
        self._hover = False

    def hover_pet(self, h):
        self._clear_hover()
        if self.collapsed:
            self.update_pet()

    def _toggle_collapsed(self):
        self._radar.hide()
        self._act.strip.hide()
        self._pressed = None
        self._clear_hover()
        self._positions[self.collapsed] = self.root.winfo_x(), self.root.winfo_y()
        self._restore_xy = self._positions.get(not self.collapsed)
        self._anchor = self.root.winfo_x() + self.root.winfo_width()
        self.collapsed = not self.collapsed
        if not self.in_game:
            self.launch_row.show(not self.collapsed and not self.demo)
        self._pet_signature = None
        if self.collapsed:
            self.main.pack_forget()
            self.root.configure(bg=self._key_color)
            self.root.attributes("-transparentcolor", self._key_color)
            self.pet.pack(fill="both", expand=True)
            self.update_pet()
        else:
            self.pet.pack_forget()
            self.root.attributes("-transparentcolor", "")
            self.root.configure(bg=BG)
            self.main.pack(fill="both", expand=True)
            # 展开时一次性补齐折叠期间推迟的完整面板更新。
            self._shown = self._status_key = None
            self.render()
            self._refresh_status()
        self._fit_height()
        self._anchor = self._restore_xy = None
        self.root.update_idletasks()
        self._window_style()

    def avatar(self, cid, state):
        import os, io

        side = self.pet_layout().avatar
        if getattr(self, "_sprite_size", None) != (cid, side):
            self._sprite_size = cid, side
            self._sprites.clear()
        if (cid, state) in self._sprites:
            return self._sprites[cid, state]
        if cid in PORTRAITS:
            self._sprites[cid, state] = PORTRAITS[cid](self.pet, state, side)
            return self._sprites[cid, state]
        idx = "Raynor Kerrigan Artanis Swann Zagara Vorazun Karax Abathur Alarak Nova Stukov Fenix Dehaka Horner Tychus Zeratul Stetmann Mengsk".split().index(
            cid
        )
        try:
            from PIL import Image, ImageChops

            with Image.open(
                os.path.join(self.asset_dir, "crew", str(idx // 3) + ".png")
            ) as sheet:
                row = idx % 3
                for col, pose in enumerate(("normal", "wave", "idle")):
                    x, y = sheet.size
                    # Each cell is painted independently. Only the outside white matte is keyed.
                    region = (
                        round(col * x / 3),
                        round(y * [0, 0.309, 0.64, 1][row])
                        if idx >= 15
                        else round(row * y / 3),
                        round((col + 1) * x / 3),
                        round(y * [0, 0.309, 0.64, 1][row + 1])
                        if idx >= 15
                        else round((row + 1) * y / 3),
                    )
                    tile = sheet.crop(region).convert("RGB")
                    # Key the atlas at its native resolution before sampling to the
                    # Windows color-key surface. Resolve white matte pixels against
                    # ink rather than blending them into hair and fabric.
                    ch = tile.split()
                    mask = ImageChops.darker(ImageChops.darker(ch[0], ch[1]), ch[2])
                    # Preserve enclosed light areas (face, white armor, eyes).
                    # Traverse only border-connected runs, at native sheet size.
                    import re

                    w, h = mask.size
                    binary = mask.point(
                        [0 if v < 221 else 255 for v in range(256)]
                    ).tobytes()
                    visible = bytearray(b"\xff" * len(binary))
                    runs = []
                    todo = []
                    for y0 in range(h):
                        rowruns = set()
                        for match in re.finditer(
                            b"\xff+", binary[y0 * w : (y0 + 1) * w]
                        ):
                            l, r = match.span()
                            if y0 in (0, h - 1) or l == 0 or r == w:
                                todo.append((l, r, y0))
                            else:
                                rowruns.add((l, r))
                        runs.append(rowruns)
                    while todo:
                        l, r, y0 = todo.pop()
                        visible[y0 * w + l : y0 * w + r] = bytes(r - l)
                        for t in (y0 - 1, y0 + 1):
                            if 0 <= t < h:
                                found = [
                                    pair
                                    for pair in runs[t]
                                    if pair[0] < r and pair[1] > l
                                ]
                                for pair in found:
                                    runs[t].remove(pair)
                                    todo.append((*pair, t))
                    mask = Image.frombytes("L", (w, h), bytes(visible))
                    size = (side, side)
                    rgb = Image.composite(
                        tile, Image.new("RGB", tile.size, (40, 35, 65)), mask
                    )
                    rgb = rgb.resize(size, Image.Resampling.LANCZOS)
                    alpha = mask.resize(size, Image.Resampling.LANCZOS)
                    edge = alpha.point([255 if x >= 100 else 0 for x in range(256)])
                    im = rgb.convert("RGBA")
                    im.putalpha(edge)
                    buf = io.BytesIO()
                    im.save(buf, format="PNG")
                    self._sprites[cid, pose] = tk.PhotoImage(data=buf.getvalue())
        except Exception:
            self.logger.exception("Character unavailable")
            self._sprites[cid, state] = None
        return self._sprites[cid, state]

    def estimate(self, ev, comp):
        if not ev or not ev.get("wave"):
            return None
        # 不同出兵点经校时可能同秒抵达。相同 base 的多方向本来就是一个样本。
        routes = {int(e.get("base", e["t"])): e for e in (ev, *ev.get("same_time", ()))}
        values = []
        for base, event in routes.items():
            key = self.current_map + "@" + str(base)
            hit = self.totals.get(key + "@" + comp["id"]) if comp else None
            value = hit or self.totals.get(key)
            tier = ""
            if not value and comp:
                tier = self._m.extract_tier(event.get("meta", ""))
                value = self.peers.get(tier + "@" + comp["id"]) if tier else None
            if not value:
                return None
            values.append((value, tier))
        if len(values) > 1:
            lo = sum(v[3] for v, _ in values)
            hi = sum(v[4] for v, _ in values)
            note = "含跨图参考" if any(t for _, t in values) else "分路估算"
            return (
                f"参考血盾 {lo:,}～{hi:,}",
                f"{len(values)} 路合计 · {note}",
                "各路区间相加，不含地图守军",
            )
        (n, h, s, lo, hi), tier = values[0]
        if tier:
            return (
                f"参考血盾 {lo:,}～{hi:,}",
                f"跨图同编队 · {n} 波",
                f"{tier} 同级参考，非本波样本",
            )
        kind = "同编队" if hit else "混合编队"
        return (
            f"血盾约 {lo:,}～{hi:,}",
            f"{kind} · {n} 场",
            f"典型 {h + s:,}（生命 {h:,} + 护盾 {s:,}）",
        )

    def check_task(self, toggle=False):
        cid = self._current_commander()["id"]
        if toggle:
            self._coach_off.symmetric_difference_update([cid])
            self.cfg["coach_off"] = sorted(self._coach_off)
        self.update_pet()

    def dismiss_guidance(self, event=None):
        if self._guidance_key is not None:
            self._clearance.dismiss(self._guidance_key, self.active_schedule().get("events", ()))
            self.changed()
        return "break"

    def update_pet(self):
        now = self.game_time
        cid = self._current_commander()["id"]
        comp = self._current_comp()
        view = self.wave_view()
        wave, active, urgent, sec = view.wave, view.active, view.urgent, view.seconds
        self._guidance_key = (
            (self.current_map, wave["t"]) if active and not urgent else None
        )
        eta = (
            ("+" + self._m.fmt_time(now - wave["t"]))
            if active
            else self._m.fmt_time(sec)
            if wave
            else "--:--"
        )
        self._dial_text = eta
        self._pet_event = wave
        danger = threats(self, wave, comp) if wave else []
        group = self.estimate(wave, comp)
        hints = [v for v in self._reminders if v[0] >= now] if self.in_game else []
        countdown = [v for v in hints if v[1] == "soon"]
        idle = [v for v in hints if v[1] == "idle"]
        self._face = petview.pose(cid, view, self._idle and self.in_game)

        def brief(seq):
            return seq[0][2] + (f"等{len(seq)}项" if len(seq) > 1 else "")

        alerts = []
        train = self.train_view()
        if urgent:
            alerts.append(view.header)
            if danger:
                alerts[0] += " " + (self.risk(wave, comp).warning or "带反隐")
            if wave.get("window"):
                alerts[0] = "预计攻基地 · 看运输机位置" + (
                    (" · " + self.risk(wave, comp).warning) if danger else ""
                )
        if train:
            alerts.append(train.bubble[1])
        finished = self._finish.message if self.in_game else None
        if finished:
            alerts.append(finished.names + "升级完成")
        if countdown:
            alerts.append(brief(countdown) + "快升好了！")
        if idle:
            alerts.append(brief(idle) + f"已空转 {balance.IDLE_SECONDS} 秒")
        first = [v for v in hints if v[1] == "first"]
        if first and not alerts:
            alerts.append(brief(first) + "还没开始")
        nuclear_level = self._nuclear.level(now) if self.in_game and not self.demo and cid not in self._coach_off else 0
        mutations = []
        if self.in_game and not alerts:
            for key in ("rift", "revive", "deploy"):
                if self.preferences[key].get():
                    if key == "revive" and self._factors.notice(now):
                        mutations.append((0, f"虚空重生者 ×{self._factors.reading(now)}", "seen"))
                        continue
                    desc, wait = self._mutation_eta(key, now)
                    if wait is not None and 0 < wait <= 10:
                        text = self.mutations[key] + desc + f" {math.ceil(wait)} 秒"
                        mutations.append((wait, text, key))
            # 同时进入十秒窗时，两行按实际到期先后排列。红点和攻防仍优先。
            mutations.sort()
            alerts.extend(text for _, text, _ in mutations)
            if mutations and nuclear_level == 2:
                alerts.insert(1, "防核·基地留反隐")
        has_regroup = "regroup" in petview.REACTIONS.get(cid, ())
        same_match = self._loss.identity in (None, (self.current_map, cid))
        loss = (self._loss.until > now and same_match) or (
            self.demo and 1385.2 < now < 1389
        )
        # 只让出当前画面，不重置战损截止时间。
        # 第一班车可能与上一波战损相接。预告前五秒共用两行，最后十秒还给列车。
        share_train = bool(train and train.seconds > 10 and alerts == [train.bubble[1]])
        regroup = self.in_game and loss and (not alerts or share_train) and nuclear_level != 2
        if cid == "Swann":
            if self.demo:
                regroup = 1388 <= now < 1388 + battle.SWANN_LOSS_SECONDS and not alerts
            regroup = regroup and not (active or urgent or self._hover)
        if cid == "Artanis" and self.collapsed and self.cfg.get("artanis_medals", True):
            # 勋章由挂件独立绘制，不能卡住突变、攻防或本波反隐提示。
            regroup = False
        if regroup:
            if has_regroup:
                self._face = "regroup"
            alerts.append(dialogue.LOSS_TITLE)
        if not alerts and wave and not active and wave.get("window"):
            opening = wave["window"][0] + wave["t"] - wave.get("base", wave["t"])
            if 0 <= now - (opening - self.cfg["lead_seconds"]) < 8:
                alerts.append("攻基地窗口将至")
        coach = self.coach(cid, sec, wave, comp)
        if coach and not alerts:
            alerts.append(coach)
        msg = "  ·  ".join(alerts)
        if nuclear_level and "防核" not in msg:
            msg = (msg + "  ·  " if msg else "") + "幽灵防核 · 基地留反隐"
        if self._message != msg:
            self._message = msg
            self.tip.configure(text=msg, fg=RED if urgent else GOLD)
            if msg:
                self.tip.pack(fill="x", pady=(self.px(4), 0))
            else:
                self.tip.pack_forget()
            self.root.after_idle(self._fit_height)
        if not self.collapsed:
            return
        data = self.mutbar.cget("text") if self.mutbar.winfo_manager() else ""
        L = self.pet_layout()
        report = self.risk(wave, comp)
        info = self._m.summarize_wave(wave) if wave else self._daily or data or ""
        speech = petview.message(
            report,
            comp,
            group,
            urgent,
            sec,
            alerts,
            bool(danger),
            self._hover,
            bool(self.cfg["persistent_bubble"] and wave and cid not in self._coach_off),
            info,
        )
        if urgent:
            info2 = report.short().removeprefix("留意 ") or "准备接敌"
            if report.warning:
                warning = report.warning
                if warning.startswith("隐形·防核"):
                    warning = "幽灵" + warning
                elif "防核" not in warning:
                    warning += "·带反隐"
                info2 = warning + " " + report.short().removeprefix("留意 ")
            # 玩家需要在红点前留扫描或带眼虫，不能让同时到达的空转提醒挤掉反隐。
            keep_detection = report.warning or danger or nuclear_level == 2
            if nuclear_level == 2 and not (report.warning or danger):
                info2 = "基地留反隐" + (" · " + info2 if info2 != "准备接敌" else "")
            elif keep_detection and not report.warning:
                info2 = "带反隐 · " + info2
            if cid == "Raynor":
                info2 = info2.replace("带反隐", "留扫描")
            if cid == "Kerrigan" and self._current_prestige_index() == 1:
                info2 = info2.replace("带反隐", "带眼虫")
            speech = ("red", view.header, info2)
        if alerts and alerts[0] == "攻基地窗口将至":
            speech = ("gold", alerts[0], "随运输机移动触发")
        if cid == "Kerrigan" and coach and alerts and alerts[0] == coach and not urgent:
            speech = ("gold", coach, "施放后点图标校时")
        if cid == "Fenix" and coach and alerts and alerts[0] == coach and not urgent:
            speech = ("gold", coach, dialogue.FENIX_RESERVE)
        if regroup:
            speech = dialogue.alert(cid, "loss")
        if urgent and wave.get("window"):
            speech = (
                "red",
                "预计攻基地" + ((" · " + report.warning) if report.warning else ""),
                info2 if keep_detection else report.short() or "随运输机进度触发",
            )
        elif not urgent and finished:
            speech = finished.bubble
        elif not urgent and countdown:
            speech = dialogue.alert(cid, "soon", label=brief(countdown), seconds=countdown[0][0] - now,
                                    prestige=self._current_prestige_index())
        elif not urgent and idle:
            speech = dialogue.alert(cid, "idle", label=brief(idle), prestige=self._current_prestige_index())
        if not urgent and not alerts and not self._hover:
            if self.cfg["persistent_bubble"] and cid not in self._coach_off:
                if active:
                    title = report.short().removeprefix("留意 ")
                    note = (
                        report.warning + "·带反隐"
                        if report.warning
                        else report.advice
                        if title
                        else "留意本波增援"
                    )
                    head = view.header
                    if len(head) + len(title) <= 12 and title:
                        head += " · " + title
                    elif title:
                        note = (
                            report.warning + " · " if report.warning else ""
                        ) + title
                    speech = (
                        "danger" if report.level in ("高", "极高") else "cyan",
                        head,
                        note,
                    )
                elif wave:
                    speech = petview.direction(wave)
                elif self.in_game:
                    pending = self.active_schedule()
                    if pending.get("pending"):
                        speech = ("cyan", "虚空撕裂 · 待定",
                                  pending["possible_first"] if now < pending["pending_until"] else "等待路线复核")
                    elif pending.get("advisory"):
                        speech = ("cyan", *pending["advisory"])
        idx = getattr(self, "_hover_row", -1)
        if not alerts and 0 <= idx < len(self._bars):
            tid, lv, cap, frac, late = self._bars[idx]
            key = cid + ":" + tid
            head = TRACK_NAMES.get(tid, tid) + (
                f"  {self.track_levels.get(key, 0)}→{lv}"
                if self.in_progress(key)
                else f"  {lv}/{cap}"
            )
            detail = (
                f"空转已满 {balance.IDLE_SECONDS} 秒"
                if late
                else f"预计研究 {int(frac * 100)}%"
                if lv and frac < 1
                else "已满级"
                if lv == cap
                else "可继续升级"
                if lv
                else "尚未标记"
            )
            if self.waiting_upgrade(key):
                head = TRACK_NAMES.get(tid, tid) + " · 待核对"
                detail = "等待本人升级记录"
            elif key in self._uncertain and self.cfg["auto_upgrades"]:
                head = TRACK_NAMES.get(tid, tid) + " · 待核对"
                detail = (
                    f"{lv} 级研究约 {int(frac * 100)}%"
                    if self.in_progress(key)
                    else "等待下一次同步"
                )
            speech = ("cyan", head, detail)
        # 挂件和气泡缩放相乘。极窄时保留读数、单位和下波结论。
        compact_tip = L.b < 0.4
        values = fenixstrip.counts(self) if L.strip else ()
        cell = getattr(self, "_hover_cell", -1)
        hangar = fenix.visible(self) if L.strip else None
        if hangar and not alerts and not urgent and 0 <= cell < 9:
            speech = hangar.hover(
                cell, values[cell] if cell < 6 else None, compact=compact_tip
            )
        ray = raynor.visible(self) if cid == "Raynor" else None
        swarm = kerrigan.visible(self) if cid == "Kerrigan" else None
        if swarm and not alerts and idx in (-2, -3, -4):
            speech = swarm.hover(idx) or speech
        p3 = cid == "Raynor" and self._current_prestige_index() == 3
        if ray and not alerts and idx in (-2, -3, -4):
            speech = bridge.hover(idx, ray)
        medals = None
        adun = None
        workshop = None
        brood = None
        shadow = None
        forge = None
        roster = None
        lord = None
        ghost = None
        admiral = None
        if cid == "Stukov" and self.in_game:
            admiral, speech = admiral_ui.present(self, view, speech, alerts, idx)
        if cid == "Nova" and self.in_game:
            ghost, speech = ghost_ui.present(
                self, view, speech, alerts, idx, compact=compact_tip
            )
            if (ghost.reserve and ghost.due and not (alerts or active or urgent or regroup
                    or self._hover or nuclear_level or train or mutations or self._reading)
                    and idx == -1 and cid not in self._coach_off):
                key = (self.current_map, ghost.p, round(now + ghost.due[0]))
                speech = self._nova_reserve.prompt(key, now, ghost.reserve) or speech
        if cid == "Alarak" and self.in_game:
            lord, speech = highlord_ui.present(self, view, speech, alerts, coach, idx)
        # 识别切换的中间绘制和即将覆盖气泡的防核提示，不能提前消耗一次性彩蛋。
        owner_ok = self.demo or not self._live_owner or self._live_owner[0] == cid
        allow_cameo = owner_ok and not self._reading and nuclear_level < 2
        pump = None
        if cid == "Tychus":
            pump, speech = watergun.present(
                self, view, speech, alerts, nuclear_level, idx, allow_cameo=allow_cameo
            )
        if cid == "Zeratul":
            speech = zeratul.present(self, view, speech, alerts, nuclear_level, idx)
        # 防核大气泡占用两行文字，收成角标后恢复图标详情，但彩蛋继续让位。
        can_inspect = not (alerts or urgent or active or nuclear_level == 2)
        quiet = can_inspect and not nuclear_level
        lab = None
        if cid == "Stetmann":
            units, tier = pool(self, wave, comp)
            lab, speech = self._scientist.present(
                self, view, speech, quiet, idx, bool(tier and (vorazun.AIR | vorazun.FLOCK).intersection(units))
            )
            # 兵种和预报变化会重排灯位。光标不移动也要按当前图标重新命中。
            point = getattr(self, "_lab_point", None)
            if point and not self.locked:
                idx, _ = lab_ui.hit(L, *point, self._bars, lab)
                self._hover_row = idx
            if can_inspect:
                speech = lab.hover(idx) or speech
        self._lab_view = lab
        empire = None
        if cid == "Mengsk":
            empire, speech = self._emperor.present(self, view, speech, quiet, idx)
            point = getattr(self, "_imperial_point", None)
            if point and not self.locked:
                idx, _ = imperial_ui.hit(L, *point, self._bars, empire)
                self._hover_row = idx
            if can_inspect:
                speech = empire.hover(idx) or speech
        self._empire_view = empire
        marriage = None
        rings = False
        if cid == "Horner":
            marriage = couple.visible(self, view, *pool(self, wave, comp))
            if can_inspect:
                speech = marriage.hover(idx, compact=compact_tip) or speech
            # 自动切换指挥官会触发一次中间绘制。等同帧攻防提醒就绪再消耗彩蛋。
            rings = not self._reading and self._couple.wedding(
                self, marriage,
                quiet and not self._hover and idx == -1 and self._face == "normal",
            )
        hunter = None
        if cid == "Dehaka":
            hunter = primal.visible(self, view, *pool(self, wave, comp))
            if not alerts and not urgent and not active:
                speech = hunter.hover(idx) or speech
        if cid == "Abathur":
            roster = abathur.visible(self)
            speech = evolution_ui.present(roster, view, speech, alerts, idx)
        if cid == "Karax":
            wave_eta = sec if wave and not active and not wave.get("window") else None
            forge = karax.visible(self, wave_eta)
            speech = solar_ui.present(forge, view, speech, alerts, idx)
        if cid == "Vorazun":
            units, tier = pool(self, wave, comp)
            wave_eta = sec if wave and not active and not wave.get("window") else None
            shadow = vorazun.visible(self, wave_eta, vorazun.air_risk(units,tier))
            speech = eclipse.present(shadow, view, speech, alerts, idx)
        if cid == "Zagara":
            brood = zagara.visible(self)
            speech = brood_ui.present(brood, view, speech, alerts, idx)
        if cid == "Swann":
            workshop = self._workshop.visible(self)
            if allow_cameo:
                speech = self._workshop.speech(self, view, workshop, speech, alerts, idx)
        if cid == "Artanis":
            adun = spear.visible(self)
            if adun and not alerts and idx in (-2, -3, -4):
                speech = adun.hover(idx, compact=compact_tip) or speech
            if owner_ok:
                medals, speech = hierarch.present(
                    self, view, speech, alerts, self._hover or idx >= 0 or not allow_cameo
                )
        if nuclear_level == 2 and not (alerts or active or urgent):
            # 气泡和挂件同时缩小时，保留最末的反隐动作。
            detail = "有核弹·基地留反隐" if L.b < 0.33 else "敌方有核弹 · 基地留反隐"
            speech = ("red", "幽灵可能潜入", detail)
        forecast_seconds = None
        if mutations:
            # 不把普通波次的敌军、方位套在突变上，尤其是动态选点的进攻部署。
            detail = {"deploy": "留意部队附近的空投", "rift": "及时清理裂隙",
                      "revive": "优先击杀重生者", "seen": "同步时在场 · 优先清理"}
            speech = ("gold", alerts[0], alerts[1] if len(alerts) > 1 else detail[mutations[0][2]])
            if mutations[0][0] > 0:
                forecast_seconds = math.ceil(mutations[0][0])
        elif (not active and not urgent and not alerts and not self._hover and not nuclear_level
              and (not wave or self.current_map == "亡者之夜")
              and self.in_game and self.cfg["persistent_bubble"] and not regroup):
            # 亡者之夜的常规空投可能还很远。较早到达的部署优先，不能覆盖真正的红点。
            status = []
            if self.preferences["deploy"].get():
                _, left = self._mutation_eta("deploy", now)
                if not wave or left < wave["t"] - now:
                    forecast_seconds = math.ceil(left)
                    status.append("进攻部署 · 预计空投")
            if ((status or not wave) and self.preferences["revive"].get()
                    and "revive" in self._factors.detected):
                desc, _ = self._mutation_eta("revive", now)
                status.append("重生者 " + desc)
            if status:
                speech = ("cyan", status[0], status[1] if len(status) > 1 else "突变提醒 · 测试中")
        if train and not urgent and nuclear_level != 2 and not (finished or countdown):
            speech = ("gold", dialogue.LOSS_TITLE, train.bubble[1]) if regroup else train.bubble
            forecast_seconds = train.seconds
        if forecast_seconds is not None:
            # 只有挂件表盘跟随当前气泡。量谱、战术和下一波判断始终按真正的红点计算。
            sec, active, danger = forecast_seconds, False, []
            self._dial_text = eta = self._m.fmt_time(sec)
            view = replace_view(view, seconds=sec, active=False, following=None)
        self._speech = speech
        # 连续刻度或独立技能阈值仍逐秒刷新。分段圆表只在下一格或资料变化时重绘。
        tick_mark = eta if cid in ("Zagara", "Tychus", "Fenix") else dial.steps(sec, active)
        status = (
            nuclear_level,
            pump,
            marriage, rings,
            lab,
            empire,
            hunter,
            admiral,
            ghost,
            lord,
            shadow,
            forge,
            roster,
            brood,
            workshop,
            medals,
            adun,
            ray,
            swarm,
            p3,
            active,
            urgent,
            values,
            hangar,
            speech,
            L,
            cid,
            self._face,
            (tick_mark, bool(wave), len(eta)),
            tuple(alerts),
            self._hover,
            group,
            tuple(danger),
            self.in_game,
            data,
            self._daily,
            self._bars,
            frozenset(self._uncertain),
            getattr(self, "_hover_row", -1),
        )
        if status == self._pet_signature:
            if self._pet_eta == eta:
                return
            if dial.retime(self.pet, self._pet_eta, eta):
                self._pet_eta = eta
                return
        self._pet_eta = eta
        self._pet_signature = status
        c = self.pet
        c.delete("all")
        c.configure(width=L.w, height=L.h)
        p = lambda n: round(n * L.g)
        if pump is not None:
            water_ui.interface(self, L, speech, eta, view, bool(danger), pump)
            petview.nuclear_badge(c, L, nuclear_level)
            return
        if empire is not None:
            imperial_ui.interface(self, L, speech, eta, view, bool(danger), empire)
            petview.nuclear_badge(c, L, nuclear_level)
            return
        if marriage is not None:
            couple_ui.interface(self, L, speech, eta, view, bool(danger), marriage, rings)
            petview.nuclear_badge(c, L, nuclear_level)
            return
        if hunter is not None:
            primal_ui.interface(self, L, speech, eta, view, bool(danger), hunter)
            petview.nuclear_badge(c, L, nuclear_level)
            return
        icon = self.avatar(cid, self._face)

        # 菲尼克斯使用通用圆表，人物与防核角标在下方移动表盘后再各画一次。
        if cid in PORTRAITS and cid != "Fenix":
            if icon:
                c.create_image(L.ax, L.ay, image=icon, tags="avatar")
            petview.nuclear_badge(c, L, nuclear_level)

        if cid == "Zeratul":
            prophet_ui.interface(self, L, speech, eta, view, bool(danger))
            return

        if lab is not None:
            lab_ui.interface(self, L, speech, eta, view, bool(danger), lab)
            return

        if cid == "Stukov":
            admiral_ui.interface(self, L, speech, eta, view, bool(danger), admiral)
            return

        if cid == "Nova":
            ghost_ui.interface(self, L, speech, eta, view, bool(danger), ghost)
            return

        if cid == "Alarak":
            highlord_ui.interface(self, L, speech, eta, view, bool(danger), lord)
            return

        if cid == "Abathur":
            evolution_ui.interface(self, L, speech, eta, view, bool(danger), roster)
            return

        if cid == "Karax":
            solar_ui.interface(self, L, speech, eta, view, bool(danger), forge)
            return

        if cid == "Vorazun":
            eclipse.interface(self,L,speech,eta,view,bool(danger),shadow)
            return

        if cid in ("Swann", "Zagara"):
            if cid == "Swann":
                blueprint.interface(self, L, speech, eta, view, bool(danger), workshop)
            else:
                brood_ui.interface(self, L, speech, eta, view, bool(danger), brood)
            return

        if cid == "Artanis":
            hierarch.interface(self, L, speech, eta, view, bool(danger), medals, adun)
            return

        if cid == "Kerrigan":
            queen.interface(
                self, L, speech, eta, sec, urgent, active, bool(danger), swarm
            )
            return

        if cid == "Raynor":
            bridge.interface(
                self, L, speech, eta, sec, urgent, active, bool(danger), ray, p3
            )
            return

        def rounded(x, y, X, Y, r, color):
            coords = [
                x + r,
                y,
                X - r,
                y,
                X,
                y,
                X,
                y + r,
                X,
                Y - r,
                X,
                Y,
                X - r,
                Y,
                x + r,
                Y,
                x,
                Y,
                x,
                Y - r,
                x,
                y + r,
                x,
                y,
            ]
            c.create_polygon(*map(p, coords), fill=color, smooth=True, splinesteps=16)

        accent = RED if urgent else GOLD if active else ICE

        def oval(x, y, r, color, outline="", width=1):
            c.create_oval(
                p(x - r),
                p(y - r),
                p(x + r),
                p(y + r),
                fill=color,
                outline=outline,
                width=max(1, p(width)),
            )

        def arc(x, y, r, extent, fg, width, start=90):
            if extent > 0:
                c.create_arc(
                    p(x - r),
                    p(y - r),
                    p(x + r),
                    p(y + r),
                    style="arc",
                    start=start,
                    extent=-min(359.98, extent),
                    outline=fg,
                    width=max(1, p(width)),
                )

        def line(coords, color, w=1):
            c.create_line(
                *map(p, coords),
                width=max(1, p(w)),
                capstyle="round",
                joinstyle="round",
                fill=color,
            )

        # The 9 o'clock tick is the 15-second threshold.
        x, y = 145, 77
        metal, glow, face, form = BEZELS[cid]
        accent = RED if urgent else glow

        def poly(points, fill, outline=""):
            c.create_polygon(
                *[p((x if j % 2 == 0 else y) + v) for j, v in enumerate(points)],
                fill=fill,
                outline=outline,
            )

        def mirror(points, color, edge=""):
            for side in (-1, 1):
                poly(
                    [v * side if j % 2 == 0 else v for j, v in enumerate(points)],
                    color,
                    edge,
                )

        def gear(n, r, h):
            for k in range(n):
                a = k * 2 * math.pi / n
                line(
                    [
                        x + r * math.cos(a),
                        y + r * math.sin(a),
                        x + (r + h) * math.cos(a),
                        y + (r + h) * math.sin(a),
                    ],
                    metal,
                    4,
                )

        if form in (
            "forge",
            "gear",
            "gun",
            "scope",
            "marshal",
            "admiral",
            "jet",
            "imperial",
        ):
            if form == "gear":
                gear(12, 33, 4)
            if form == "forge":
                gear(8, 34, 3)
            if form == "gun":
                gear(6, 34, 3)
            if form in ("marshal", "admiral", "imperial", "jet"):
                mirror([10, -29, 36, -35, 30, -21, 35, -22, 27, -12], metal, face)
                mirror([16, -27, 33, -32, 24, -24], glow)
            if form == "scope":
                for i in (-1, 1):
                    line([x + 37 * i, y - 15, x + 37 * i, y + 15], metal, 1)
                    line([x - 15, y + 37 * i, x + 15, y + 37 * i], metal, 1)
        elif form in ("queen", "swarm", "toxin", "bone", "void"):
            horn = {"queen": 38, "swarm": 29, "toxin": 27, "bone": 36, "void": 34}[form]
            mirror([8, -28, horn, -37, 29, -24, 36, -20, 33, -3, 20, -10], metal, face)
            mirror([20, -26, horn - 3, -34, 25, -22], glow)
            mirror([14, 26, 35, 16, 28, 31, 30, 33, 12, 33, 6, 38], metal, face)
            if form in ("swarm", "toxin"):
                mirror([0, -37, 15, -29, 4, -18], metal)
        else:
            if form == "purifier":
                mirror([4,-26, 13,-38, 26,-40, 23,-32, 36,-27, 40,-13, 31,-18, 19,-22],metal,face)
                mirror([14,-35,23,-38,20,-29,35,-24,37,-19,20,-25],"#207680")
                mirror([13,24,38,10,33,27,19,30,14,37,5,35],metal,face)
                mirror([7,33,15,32,21,27,34,20,28,26,18,31,14,35],glow)
            if form in ("crown", "blade", "eclipse", "fang"):
                mirror(
                    [5, -21, 19, -37, 21, -29, 37, -34, 31, -13, 27, -5], metal, face
                )
                mirror([20, -24, 34, -31, 27, -20], glow)
            if form in ("crown", "blade", "psi", "fang", "eclipse"):
                mirror([9, 27, 35, 12, 30, 29, 20, 32, 0, 40], metal, face)
                mirror([12, 29, 31, 18, 23, 28], glow)
            if form == "atom":
                gear(3, 34, 4)
        oval(x, y, 34, face, metal, 2)
        oval(x, y, 30, "", "#354157", 3)
        pct = 1 - min(1, sec / 60) if sec is not None else 0
        arc(x, y, 30, 360 * pct, accent, 3)
        for k in range(12):
            a = k * math.pi / 6
            line(
                [
                    x + math.cos(a) * 24,
                    y + math.sin(a) * 24,
                    x + math.cos(a) * 26,
                    y + math.sin(a) * 26,
                ],
                RED if k == 6 else metal,
            )
        if form == "purifier":
            mirror([1,-8,13,-14,17,-21,7,-18],metal)
            mirror([2,-10,10,-14,14,-18,6,-16],"#12acb9")
            oval(x,y-14,5,accent,"#fff4cc",1)
            oval(x,y-15,2,"#fffde3")
        if form in ("crown", "blade", "eclipse", "psi", "fang", "forge"):
            poly([0, -39, 6, -33, 0, -24, -6, -33], metal, face)
            poly([0, -37, 3, -33, 0, -27, -3, -33], glow)
            if form == "blade":
                mirror([6, -32, 20, -37, 13, -29], metal)
            if form == "eclipse":
                arc(x, y - 15, 5, 245, glow, 2, 85)
            elif form == "fang":
                mirror([0, -10, 9, -21, 3, -18], glow)
            else:
                poly([0, -21, 4, -15, 0, -10, -4, -15], glow)
        elif form == "scope":
            oval(x, y - 15, 4, "", glow)
            line([x - 7, y - 15, x + 7, y - 15], glow)
            line([x, y - 21, x, y - 9], glow)
        elif form in ("imperial", "admiral"):
            poly([-7, -18, -3, -15, 0, -21, 3, -15, 7, -18, 5, -11, -5, -11], metal)
            if form == "admiral":
                mirror([0, -28, 17, -35, 8, -27], glow)
        elif form == "marshal":
            poly(
                [
                    0,
                    -22,
                    2,
                    -17,
                    7,
                    -17,
                    3,
                    -14,
                    4,
                    -9,
                    0,
                    -12,
                    -4,
                    -9,
                    -3,
                    -14,
                    -7,
                    -17,
                    -2,
                    -17,
                ],
                metal,
            )
        elif form == "atom":
            for k in range(3):
                a = 2 * k * math.pi / 3
                oval(x + 6 * math.cos(a), y - 15 + 4 * math.sin(a), 2, glow, metal)
        elif form in ("swarm", "queen", "bone", "toxin", "void"):
            if form in ("swarm", "bone"):
                mirror([1, -21, 8, -18, 2, -10], glow)
            else:
                oval(x, y - 15, 5, metal)
                oval(x, y - 15, 3, glow)
                line([x, y - 18, x, y - 12], face, 2)
            if form == "void":
                mirror([0, 36, 8, 31, 0, 26], glow)
        elif form == "jet":
            mirror([0, -10, 9, -20, 0, -17], glow)
        else:
            oval(x, y - 15, 5, "", metal, 2)
            oval(x, y - 15, 2, glow)
        if urgent:
            oval(x, y - 15, 3, RED)

        c.create_text(
            p(x),
            p(y + 1),
            text=eta,
            font=("Consolas", -max(6, p(15 if len(eta) <= 5 else 13)), "bold"),
            fill=accent,
        )
        if danger:
            line(
                [x - 6, y + 15, x, y + 11, x + 6, y + 15, x, y + 19, x - 6, y + 15],
                GOLD,
                1,
            )
            oval(x, y + 15, 1.5, GOLD)
        if self._bars:
            n = len(self._bars)
            step = 16
            top = y - (n - 1) * step / 2
            rounded(184, top - 9, 262, top + step * (n - 1) + 9, 8, face)
            for i, (tid, level, cap, frac, late) in enumerate(self._bars):
                Y = top + i * step
                X = 198
                color = GOLD if late else glow

                def badge(coords, ink):
                    c.create_polygon(
                        *[
                            p((X if j % 2 == 0 else Y) + z)
                            for j, z in enumerate(coords)
                        ],
                        fill=ink,
                    )

                def mark(coords, ink, width=1):
                    line(
                        [(X if j % 2 == 0 else Y) + z for j, z in enumerate(coords)],
                        ink,
                        width,
                    )

                sky = tid.startswith("air")
                mecha = tid.startswith("vehicle")
                shield = tid == "shield"
                ink = (
                    "#70deff"
                    if sky
                    else "#9df5c4"
                    if mecha
                    else "#ddadff"
                    if shield
                    else "#ffd490"
                )
                dark = (
                    "#216499"
                    if sky
                    else "#317866"
                    if mecha
                    else "#7135a0"
                    if shield
                    else "#ae6024"
                )
                if sky:
                    for sign in (-1, 1):
                        badge(
                            [sign * 2, 0, sign * 12, -6, sign * 10, 0, sign * 4, 4], ink
                        )
                        badge([sign * 5, 3, sign * 10, 1, sign * 6, 5], dark)
                    if tid == "air_attack":
                        badge([0, -7, 3, 3, 0, 1, -3, 3], "#edffff")
                        mark([0, 3, 0, 6], ink, 2)
                    else:
                        badge([-4, -5, 4, -5, 4, 2, 0, 7, -4, 2], dark)
                        mark([-3, -3, 3, -3, 3, 1, 0, 5, -3, 1, -3, -3], "#d9ffff")
                elif shield:
                    oval(X, Y, 6, dark, ink, 1)
                    badge([0, -5, 3, 0, 0, 5, -3, 0], "#f9f1ff")
                    mark([-10, 0, -7, 0], ink)
                    mark([7, 0, 10, 0], ink)
                elif mecha:
                    badge([-8, 0, 8, 0, 6, 5, -6, 5], ink)
                    if tid == "vehicle_attack":
                        badge([-5, 0, -3, -4, 3, -4, 5, 0], dark)
                        mark([0, -2, 9, -5], ink, 2)
                    else:
                        badge([-6, -1, -3, -6, 3, -6, 6, -1], ink)
                    mark([-5, 3, 5, 3], dark, 1)
                elif tid == "missile_attack":
                    for z in (-5, 0, 5):
                        badge([z, -6, z + 2, -2, z, 5, z - 2, -2], ink)
                elif tid == "melee_attack":
                    for z in (-5, 0, 5):
                        badge([z - 3, 6, z - 2, -1, z + 4, -6, z + 1, 0], ink)
                elif "attack" in tid:
                    badge([-4, 1, 2, -6, 7, -7, 6, -2, 0, 4], ink)
                    mark([-6, 6, 4, -4], "#fff6d2", 1)
                    mark([-6, -1, 1, 6], ink, 2)
                else:
                    badge([-7, -4, 0, -7, 7, -4, 5, 3, 0, 7, -5, 3], ink)
                    badge([0, -5, 5, -3, 4, 2, 0, 5], dark)
                    mark([-7, -4, -9, 1], ink)
                    mark([7, -4, 9, 1], ink)
                w = 45 / cap
                for j in range(cap):
                    start = 213 + j * w
                    f = min(1, max(0, level - 1 + frac - j))
                    rounded(start, Y - 3, start + w - 2, Y + 3, 1, "#36475f")
                    key = cid + ":" + tid
                    if (
                        key in self._uncertain
                        and self.cfg["auto_upgrades"]
                        and self.track_levels.get(key, 0) <= j < level - 1
                    ):
                        oval(start + w / 2 - 1, Y, 2, GOLD)
                    elif f:
                        rounded(
                            start, Y - 3, start + max(1, f * (w - 2)), Y + 3, 1, color
                        )
                if late:
                    oval(259, Y, 1.5, GOLD)

        c.move("all", L.gx - p(103), L.gy - p(35))
        if icon:
            y = L.ay
            if L.strip:
                y = min(y, L.h - L.strip - (icon.height() + 1) // 2 - 1)
            portrait = c.create_image(L.ax, y, image=icon, tags="avatar")
            c.tag_lower(portrait)
        else:
            c.create_text(L.ax, L.ay, text=self._current_commander()["zh"], fill=FG)
        petview.draw(c, L, speech)
        fenixstrip.draw(c, L, values, hangar)
        petview.nuclear_badge(c, L, nuclear_level)

    def _frame(self, parent, bg=BG, **kw):
        return tk.Frame(parent, bg=bg, **kw)

    def _txt(self, parent, text="", color=FG, size=9, bold=False, **kw):
        return self._label(
            parent,
            text,
            fg=color,
            bg=parent.cget("bg"),
            font=(FONT, size, "bold" if bold else "normal"),
            **kw,
        )

    def _btn(self, parent, text, command, bg=SOFT, fg=FG, **kw):
        return self._button(
            parent,
            text,
            command,
            bg=bg,
            fg=fg,
            activebackground=LINE,
            activeforeground=ICE,
            disabledforeground="#67839d",
            **kw,
        )

    def _build_ui(self):
        import json, os

        with open(
            os.path.join(
                getattr(self._m, "FIXTURE_DIR", os.path.join(self._m.BASE_DIR, "data")),
                "field.json",
            ),
            encoding="utf8",
        ) as f:
            info = json.load(f)
        self.stats = info["units"]
        for mapname, tiers in info["tiers"].items():
            for e in self.data.schedules[mapname]["events"]:
                if e["wave"] and not e["meta"] and str(e["t"]) in tiers:
                    e["meta"] = "T" + str(tiers[str(e["t"])])
                    e["estimated"] = True
        self.cfg.setdefault("research_factor", 1.0)
        if self.cfg["research_factor"] not in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
            self.cfg["research_factor"] = 1.0
        self._idle = False
        self._forecast_offset = 0
        self._shown = None
        self.cfg.setdefault("threshold", balance.ARMY_GATE)
        if (
            type(self.cfg["threshold"]) not in (int, float)
            or not 0 <= self.cfg["threshold"] <= 200
        ):
            self.cfg["threshold"] = balance.ARMY_GATE
        p = self.px
        self.locked = self.collapsed = False
        self._undo = {}
        self._auto_marks = {}
        self._muted = (
            set(k for k in self.cfg.get("muted_tracks", []) if isinstance(k, str))
            if isinstance(self.cfg.get("muted_tracks"), list)
            else set()
        )
        self._page = 0
        self._fitting = False
        self._night_index = None
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "TCombobox",
            fieldbackground=SOFT,
            background=SOFT,
            bordercolor=LINE,
            arrowcolor=ICE,
            lightcolor=SOFT,
            darkcolor=SOFT,
            padding=p(3),
            arrowsize=p(13),
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", SOFT)],
            foreground=[("readonly", FG)],
            selectbackground=[("readonly", SOFT)],
            selectforeground=[("readonly", FG)],
            bordercolor=[("focus", ICE)],
        )
        for name, value in dict(
            font=(FONT, 9),
            background=PANEL,
            foreground=FG,
            selectBackground=LINE,
            selectForeground=ICE,
        ).items():
            self.root.option_add("*TCombobox*Listbox." + name, value)
        self.main = self._frame(
            self.root, highlightbackground=LINE, highlightthickness=1
        )
        self.main.pack(fill="both", expand=True)
        title = self._frame(self.main)
        title.pack(fill="x", padx=p(10), pady=p(7))
        radar = tk.Canvas(title, width=p(22), height=p(22), bg=BG, highlightthickness=0)
        radar.pack(side="left")
        for r in (5, 9):
            radar.create_oval(
                p(11 - r),
                p(11 - r),
                p(11 + r),
                p(11 + r),
                outline="#398696",
                width=p(1),
            )
        radar.create_line(p(11), p(11), p(18), p(4), fill=ICE, width=p(2))
        radar.create_oval(p(5), p(11), p(9), p(15), fill=ICE, outline="")
        self.title_label = self._txt(title, "合作助手", FG, 10, True)
        self.title_label.pack(side="left", padx=p(5))
        self.api_label = self._txt(title, "待连接", DIM, 8)
        self.api_label.pack(side="left")
        self.demo_btn = self._btn(
            title,
            "退出演示" if self.demo else "演示",
            self.toggle_demo,
            BG,
            ICE,
            padx=p(3),
        )
        self.demo_btn.pack(side="left", padx=p(3))
        for widget in (radar, title, self.title_label, self.api_label):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)
            widget.configure(cursor="fleur")
        self.close_btn = self._btn(
            title, "×", self.shutdown, BG, DIM, font=("Segoe UI", 11)
        )
        self.lock_btn = self._btn(
            title, "锁定", lambda: self._set_locked(not self.locked)
        )
        self.collapse_btn = self._btn(title, "收起", self._toggle_collapsed)
        for w in [self.close_btn, self.lock_btn, self.collapse_btn]:
            w.pack(side="right", padx=p(2))
        self.header = self._frame(self.main)
        self.header.pack(fill="x", padx=p(12), pady=(0, p(10)))
        self.wave_card = self._frame(self.header, PANEL)
        self.wave_card.pack(fill="x")
        self.strip = self._frame(self.wave_card, ICE, width=p(3))
        self.strip.pack(side="left", fill="y")
        left = self._frame(self.wave_card, PANEL)
        left.pack(side="left", padx=(p(11), p(5)), pady=p(7))
        self.timer = tk.Label(
            left,
            text="--:--",
            bg=PANEL,
            fg=ICE,
            font=("Consolas", 23, "bold"),
            anchor="w",
            padx=0,
            pady=0,
        )
        self.timer.pack(anchor="w")
        self.timer_tag = self._txt(left, "下一波", DIM, 8)
        self.timer_tag.pack(anchor="w")
        self.details = self._frame(self.wave_card, PANEL)
        self.details.pack(
            side="left", fill="x", expand=True, padx=(p(6), p(7)), pady=p(7)
        )
        self.status_label = self._txt(self.details, "等待游戏", DIM, 9)
        self.status_label.pack(anchor="w")
        self.headline = self._txt(
            self.details, "等待连接", FG, 11, True, wraplength=p(226)
        )
        self.headline.pack(anchor="w")
        self.subline = self._txt(self.details, "", DIM, 8, wraplength=p(226))
        self.launch_row = LaunchRow(self, self.details, PANEL, ICE, DIM, GOLD, FONT)
        self.progress = tk.Canvas(
            self.header, bg=LINE, height=p(3), highlightthickness=0
        )
        self.progress.pack(fill="x")
        self.fill = self.progress.create_rectangle(0, 0, 0, p(3), fill=ICE, width=0)
        # Original refresh logic writes these fields. The visible card is rendered below.
        self.wave_detail = self._txt(self.header)
        self.wave_head = self._txt(self.header)
        self.body = self._frame(self.main)
        self.body.pack(fill="both", expand=True)
        tabs = self._frame(self.body)
        tabs.pack(fill="x", padx=p(12))
        self.tabs = []
        for i, text in enumerate(
            ("总览", "波次情报", "我方部队", "突变", "设置", "战术", "ACT")
        ):
            b = self._btn(
                tabs, text, lambda i=i: self.page(i), font=(FONT, 9, "bold"), pady=p(5), padx=p(4)
            )
            b.pack(side="left", expand=True, fill="x", padx=1)
            self.tabs.append(b)
        self.fields = self._frame(self.body)
        self.fields.pack(fill="x", padx=p(12), pady=(p(9), 0))

        def field(name):
            f = self._frame(self.fields)
            f.pack(fill="x", pady=p(2))
            self._txt(f, name, DIM, 9, width=6).pack(side="left")
            return f

        f = field("地图")
        self.map_var = tk.StringVar(value="自动识别")
        self.map_combo = self._combo(
            f,
            self.map_var,
            ["自动识别"] + self.data.map_names_for_ui(),
            width=13,
            on_change=self._on_map_selected,
        )
        self.map_combo.pack(side="left", fill="x", expand=True)
        self.map_note = self._txt(f, "", DIM, 8)
        self.map_note.pack(side="right", padx=p(3))
        self.branch_btn = self._btn(f, "换分支", self._toggle_branch)
        f = field("指挥官")
        self.commander_var = tk.StringVar()
        self.commander_combo = self._combo(
            f, self.commander_var, [c["zh"] for c in self.data.commanders], width=9
        )
        self.commander_combo.pack(side="left", fill="x", expand=True)
        self._txt(f, "威望", DIM).pack(side="left", padx=p(5))
        self.prestige_var = tk.StringVar()
        self.prestige_combo = self._combo(f, self.prestige_var, [], width=11)
        self.prestige_combo.pack(side="left", fill="x", expand=True)
        f = field("敌方")
        self.comp_var = tk.StringVar(value="未选择")
        self.comp_combo = self._combo(
            f,
            self.comp_var,
            ["未选择"] + [self._m.pretty_comp_name(c) for c in self.data.comps],
            width=16,
        )
        self.comp_combo.pack(side="left", fill="x", expand=True)
        for combo, which in (
            (self.commander_combo, "commander"),
            (self.prestige_combo, "prestige"),
            (self.comp_combo, "enemy"),
        ):
            combo.bind(
                "<<ComboboxSelected>>",
                lambda e, w=which: self.manual_player(w),
                add="+",
            )
        self.ally_label = self._txt(self.fields, "", ICE, 9)
        self.ally_label.pack(anchor="w", padx=p(4))
        self.ocr_btn = self._btn(f, "读编队", self._ocr_manual, SOFT, ICE, width=7)
        self.ocr_btn.pack(side="right", padx=(p(5), 0))
        self.pages = [self._frame(self.body) for _ in self.tabs]
        overview, tactics, army, mut, settings, tools, stats_page = self.pages
        coach = self._frame(overview, PANEL)
        coach.pack(fill="x", pady=(0, p(6)))
        self.coach_toggle = self._btn(
            coach, "●", lambda: self.check_task(True), PANEL, ICE
        )
        self.coach_toggle.pack(side="left", padx=p(2))
        self.coach_text = self._txt(coach, "", FG, 9)
        self.coach_text.pack(side="left")
        self.coach_ok = self._btn(coach, "战术 ›", lambda: self.page(5), SOFT, ICE)
        self.coach_ok.pack(side="right", padx=p(4), pady=p(4))
        self.timeline_label = self._txt(overview)
        self.timeline = self._frame(overview, PANEL)
        self.timeline.pack(fill="x", pady=(0, p(8)))
        self.lines = []
        for i in range(3):
            f = self._frame(self.timeline, PANEL)
            f.pack(fill="x", padx=p(8), pady=p(2))
            clock = self._txt(f, "", ICE if i == 0 else DIM, 9, True, width=8)
            clock.pack(side="left")
            label = self._txt(f, "", FG if i == 0 else DIM, 9, wraplength=p(272))
            label.pack(side="left")
            self.lines.append((f, clock, label))
        f = self._frame(overview)
        f.pack(fill="x", pady=(p(3), p(5)))
        self._txt(f, "攻防升级", FG, 10, True).pack(side="left")
        self.ad_head_hint = self._txt(f, "手动标记", DIM, 8)
        self.ad_head_hint.pack(side="left", padx=p(7))
        self.undo_btn = self._btn(f, "撤销", self.undo, bg=BG, fg=ICE, state="disabled")
        self.undo_btn.pack(side="right")
        self.up_rows_frame = self._frame(overview)
        self.up_rows_frame.pack(fill="x")
        self.track_widgets = []
        for i in range(5):
            bg = PANEL if i % 2 == 0 else BG
            f = self._frame(self.up_rows_frame, bg)
            row = dict(row=f, id=None)
            row["mute"] = self._btn(
                f,
                "●",
                lambda r=row: self.mute_row(r),
                bg,
                ICE,
                padx=p(5),
                font=("Segoe UI", 9),
            )
            row["mute"].pack(side="left")
            for key, width in (
                ("label", 11),
                ("level", 5),
                ("mode", 5),
                ("elapsed", 7),
            ):
                w = row[key] = self._txt(
                    f,
                    "",
                    FG,
                    9,
                    width=width,
                    anchor="w" if key == "label" else "center",
                )
                w.pack(side="left", expand=True, fill="x")
            row["button"] = self._btn(
                f,
                "+1",
                lambda r=row: self._mark_upgrade(r["id"]) if r["id"] else None,
                SOFT,
                ICE,
                width=4,
                font=(FONT, 9, "bold"),
            )
            row["button"].pack(side="right", pady=p(3), padx=p(4))
            self.track_widgets.append(row)
        self.ad_hint = self._txt(overview, "", DIM, 8, wraplength=p(356))
        self.ad_hint.pack(fill="x", pady=(p(7), 0))
        f = self._frame(tactics)
        f.pack(fill="x", pady=(0, p(5)))
        self.forecast_title = self._txt(f, "", FG, 10, True)
        self.forecast_title.pack(side="left")
        self.next_btn = self._btn(f, "后一波", lambda: self.preview_wave(1), SOFT, ICE)
        self.next_btn.pack(side="right")
        self.prev_btn = self._btn(f, "前一波", lambda: self.preview_wave(-1))
        self.prev_btn.pack(side="right", padx=p(4))
        self.prediction = tk.Label(
            tactics,
            text="",
            font=("Consolas", 10),
            bg=PANEL,
            fg=FG,
            anchor="w",
            justify="left",
            wraplength=p(344),
            padx=p(8),
            pady=p(7),
        )
        self.prediction.pack(fill="x")
        self.counter = self._txt(tactics, "", DIM, 8, wraplength=p(354))
        self.counter.pack(anchor="w", pady=p(5))
        f = self._frame(tactics, PANEL)
        self._portrait_label = self._txt(f)
        f.pack(fill="x")
        top = self._frame(f, PANEL)
        top.pack(fill="x", padx=p(8), pady=(p(5), 0))
        self._txt(top, "当前配兵", ICE, 10, True).pack(side="left")
        self.advice_button = self._btn(top, "战术 ›", lambda: self.page(5), SOFT, ICE)
        self.advice_button.pack(side="right")
        self.reco_label = self._txt(f, "", FG, 9, wraplength=p(339))
        self.reco_label.pack(fill="x", padx=p(10), pady=p(10))

        self.add_tactics(tools)
        self._army_panel(army)
        self.settings_page = self._frame(settings)
        self.zoom_page = self._frame(settings)
        self.settings_page.pack(fill="x")
        self._settings(self.settings_page)
        self.pet_options(self.settings_page)
        self._mutations(mut)
        self._act.build(stats_page)
        self.pref_by_id = self.cfg.get("commander_prestige", {})
        if not isinstance(self.pref_by_id, dict):
            self.pref_by_id = {}
        self.cfg["commander_prestige"] = self.pref_by_id
        self._last_pref = ""
        self.prepare_pet()
        self.page(0, initial=True)
        self.root.after_idle(self._refresh_wave)

    def _demo_pet(self):
        if self.demo:
            self._raynor = raynor.State(8, 3, 60)
            q = self._kerrigan
            q.observe(1300, kerrigan.Sample(4, 0, 0, True, True, 4))
            q.observe(1330, kerrigan.Sample(4, 0, 0, True, True, 4))
            q.observe(1360, kerrigan.Sample(4, 0, 0, True, True, 4))
            q.cast("worm", 1367)
            q.cast("worm", 1374)
            q.observe(1378, kerrigan.Sample(4, 2, 0, True, True, 4))
            q.cast("wave", 1266)
            q.cast("aura", 1276)
        if not self.demo or self._closing or not self.in_game:
            return
        cid = self._current_commander()["id"]
        # 开场设为已经清场，避免上一波挡住演示。中途切人不重置波次和游戏时钟。
        view = self.wave_view()
        if view.active:
            self._clearance.dismiss((self.current_map, view.wave["t"]), (view.wave, *view.simultaneous))
        self._demo_tracks(cid)
        self.changed()
        if not self.collapsed:
            self._toggle_collapsed()

    def _demo_tracks(self, cid):
        if cid == "Artanis":
            self._hierarch.ally = "Zeratul"
        for i, t in enumerate(self._current_upgrade_tracks()):
            key = self._upgrade_track_key(cid, t["id"])
            if key in self.track_levels:
                continue
            remain = [7, 110, 50, -49, 96][i]
            if cid == "Swann":
                remain = [21, -46][i]
            if cid in ("Zagara", "Abathur", "Alarak", "Nova", "Stukov", "Dehaka", "Horner", "Tychus", "Mengsk"):
                remain = [21, -48, 84, 96][i]
            if cid in ("Vorazun", "Karax", "Stetmann"):
                remain = [21, 110, 50, -48, 96][i]
            if cid == "Artanis" and self.cfg.get("artanis_medals", True):
                # 四连、翻面、空转、研究将完成、红点预警的演示顺序。
                remain = [21, 110, 50, -46, 96][i]
            self.track_levels[key] = 4 - i if cid == "Tychus" else 1 + (i % 2)
            self.track_marks[key] = self.DEMO_START + remain - 160
            self._durations[key] = 160
            self._research[key] = self.DEMO_START + remain

    def page(self, index, initial=False):
        if index == 1:
            self._forecast_offset = 0
            self.render()
        self._page = index
        for i, b in enumerate(self.tabs):
            b.configure(
                bg="#193942" if index == i else PANEL, fg=ICE if index == i else DIM
            )
            self.pages[i].pack_forget()
        if index >= 2:
            self.fields.pack_forget()
        elif not self.fields.winfo_manager():
            self.fields.pack(fill="x", padx=self.px(12), pady=(self.px(9), 0))
        self.pages[index].pack(
            fill="x", padx=self.px(12), pady=(self.px(10), self.px(12))
        )
        if not initial:
            self._fit_height()

    def _select_from_config(self):
        super()._select_from_config()
        self._last_pref = self._current_commander()["id"]
        if self.args.prestige is None and self._last_pref in self.pref_by_id:
            p = self.pref_by_id[self._last_pref]
            if type(p) == int and 0 <= p <= 3:
                self._sync_prestige_values(self._current_commander(), p)
                self._last_prestige_index = p
        self.pref_by_id[self._last_pref] = self._current_prestige_index()

    def _on_combo_changed(self):
        cid = self._current_commander()["id"]
        if cid != self._last_pref or self._current_prestige_index() != self._last_prestige_index:
            self._clear_hover()
        if cid != self._last_pref:
            p = self.pref_by_id.get(cid, 0)
            self._last_prestige_index = p if type(p) == int and 0 <= p <= 3 else 0
            self._last_pref = cid
            if self.demo and self.in_game:
                self._demo_tracks(cid)
        super()._on_combo_changed()
        self.pref_by_id[cid] = self._current_prestige_index()

    def _mutations(self, parent):
        p = self.px
        self.mutations = {
            "prop": "同化体",
            "deploy": "进攻部署",
            "hero": "风暴英雄",
            "unseen": "来去无踪",
            "rift": "虚空裂隙",
            "revive": "虚空重生者",
        }
        self._deploy_anchor = self._revive_anchor = None
        self.mutbar = self._txt(self.header, "", GOLD, 8, True, wraplength=p(355))
        self._txt(parent, "本局突变  ·  测试中", FG, 10, True).pack(anchor="w")
        self.preferences["auto_mutators"] = tk.BooleanVar(value=self.cfg["auto_mutators"])
        tk.Checkbutton(
            parent, text="自动匹配已验证的因子", variable=self.preferences["auto_mutators"],
            bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG, activeforeground=ICE,
            font=(FONT, 9), highlightthickness=0, command=self.apply_prefs,
        ).pack(anchor="w")
        self.factor_note = self._txt(
            parent,
            "",
            DIM,
            9,
            wraplength=p(348),
        )
        self.factor_note.pack(anchor="w", pady=p(5))
        self.mutdetail = {}
        tips = [
            "靠近会同化，优先远程击杀。每只基础生命 450。",
            "约 04:50 起每 2 分 10 秒一轮，提前 10 秒提示。可按落地校时。",
            "显示英雄池补充时间，英雄随符合条件的波次出场。",
            "敌方单位永久隐形，每波都要带反隐。",
            "02:20 起每 90 秒刷新，08:20 起每次 4 个。",
            "自动按同步快照报数量增加，可能晚约 30 游戏秒。手动计时仅供参考。",
        ]
        for (key, name), tip in zip(self.mutations.items(), tips):
            v = self.preferences[key] = tk.BooleanVar(value=False)
            f = self._frame(parent, PANEL)
            f.pack(fill="x", pady=p(2))
            row = self._frame(f, PANEL)
            row.pack(fill="x", padx=p(6), pady=(p(4), 0))
            tk.Checkbutton(
                row,
                text=name,
                variable=v,
                bg=PANEL,
                fg=FG,
                selectcolor=BG,
                font=(FONT, 9, "bold"),
                activebackground=PANEL,
                activeforeground=ICE,
                highlightthickness=0,
                bd=0,
                command=self.changed,
            ).pack(side="left")
            self.mutdetail[key] = self._txt(row, "", ICE, 9)
            self.mutdetail[key].pack(side="right")
            self._txt(f, tip, DIM, 8, wraplength=p(342)).pack(
                anchor="w", padx=p(8), pady=(0, p(5))
            )

        def reanchor(first):
            if self.in_game:
                self._revive_anchor = self.game_time + (10 if first else 0)
                self.preferences["revive"].set(True)
                self.changed()

        self.revive_controls = controls = self._frame(parent)
        controls.pack(fill="x", pady=p(2))
        for title, first in (("刚击杀首个敌人", True), ("重生者刚出现", False)):
            self._btn(controls, title, lambda v=first: reanchor(v), SOFT, ICE).pack(
                side="left", expand=True, fill="x", padx=p(2)
            )

        def calibrate():
            if self.in_game:
                self._deploy_anchor = self.game_time
                self.preferences["deploy"].set(True)
                self.changed()

        self.deploy_reset = self._btn(parent, "进攻部署刚落地，重新计时", calibrate, SOFT, ICE)
        self.deploy_reset.pack(fill="x", pady=p(5))

    def _mutation_ticks(self, now):
        # 手动校时会落在非整秒。周期为整数，按与锚点的整秒差刷新两层缓存。
        return tuple(
            math.ceil(anchor - now) if anchor is not None else None
            for anchor in (
                getattr(self, "_revive_anchor", None), getattr(self, "_deploy_anchor", None)
            )
        )

    def _mutation_eta(self, key, now):
        if key == "revive" and "revive" in self._factors.detected:
            count = self._factors.reading(now)
            if count is None:
                return "待同步", None
            return f"上次同步 {count}/4", None
        anchor = self._revive_anchor if key == "revive" else self._deploy_anchor
        return mutator(key, now, anchor)

    def mutation_display(self):
        now = self.game_time
        highlights = []
        names = [info[2] + ("（仅识别）" if key == "outbreak" else "")
                 for key, info in mutation_watch.PROVEN.items() if key in self._factors.detected]
        note = "已识别　" + "、".join(names) if names else "可手动勾选，取消后本局不再自动开启。"
        if self.factor_note.cget("text") != note:
            self.factor_note.configure(text=note)
            if "revive" in self._factors.detected:
                self.revive_controls.pack_forget()
            elif not self.revive_controls.winfo_manager():
                self.revive_controls.pack(fill="x", pady=self.px(2), before=self.deploy_reset)
            self.root.after_idle(self._fit_height)
        for key, name in self.mutations.items():
            selected = self.preferences[key].get()
            text = "未开启"
            if selected:
                text = "等待开局"
                if self.in_game:
                    desc, eta = self._mutation_eta(key, now)
                    text = desc
                    if eta is not None:
                        text += "  " + self._m.fmt_time(math.ceil(eta))
                        highlights.append(
                            (
                                eta,
                                {
                                    "hero": "英雄池",
                                    "prop": "同化",
                                    "deploy": "部署",
                                    "revive": "重生者",
                                    "rift": "裂隙",
                                }[key]
                                + text.replace("池 ", ""),
                            )
                        )
                    elif key == "unseen":
                        highlights.append((999, "全隐"))
                    elif key == "revive" and key in self._factors.detected:
                        highlights.append((998, "重生者 " + text))
            self.mutdetail[key].configure(text=text, fg=ICE if selected else DIM)
        if highlights:
            highlights.sort()
            self.mutbar.configure(
                text="  /  ".join(x[1] for x in highlights),
                fg=GOLD if highlights[0][0] <= 30 else ICE,
            )
            if not self.mutbar.winfo_manager():
                self.mutbar.pack(fill="x", pady=(self.px(4), 0))
        else:
            self.mutbar.pack_forget()

    def _end_game(self):
        self._clear_hover()
        for key in self.mutations:
            self.preferences[key].set(False)
        super()._end_game()
        self._refresh_recommendation()

    def _settings(self, parent):
        p = self.px
        self._txt(parent, "提醒与显示", FG, 10, True).pack(anchor="w", pady=(0, p(6)))
        self.preferences = {}
        for key, label, opts in [
            ("lead_seconds", "红点提前量（秒）", [0, 10, 15, 20, 30, 45, 60]),
            (
                "research_factor",
                "预计研究耗时倍率",
                [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
            ),
            (
                "upgrade_interval",
                "首升建议时间（秒）",
                [60, 90, 120, 180, 240, 300, 360],
            ),
            ("threshold", "首升建议人口须大于", [0, 5, 10, 15, 20, 25, 30, 40, 50, 60]),
            ("alpha", "悬浮窗不透明度", [0.55, 0.7, 0.8, 0.9, 0.94, 1.0]),
        ]:
            f = self._frame(parent)
            f.pack(fill="x", pady=p(2))
            self._txt(f, label).pack(side="left")
            var = self.preferences[key] = tk.StringVar(value=f"{self.cfg[key]:g}")
            self._combo(
                f, var, list(map(str, opts)), width=9, on_change=self.apply_prefs
            ).pack(side="right")
        for key, label in [
            ("sound", "语音提醒（红点、攻防、列车和突变）"),
            ("ocr_auto", "悬停识别敌方编队"),
            ("auto_upgrades", "自动读取支持的升级线"),
            ("suggest_first", "额外提醒还没点过的升级（首升）"),
            ("auto_commander", "自动识别本人指挥官与威望"),
            ("auto_enemy", "自动识别敌方编队（无需悬停）"),
            ("auto_army", "按兵种估算人口与护甲"),
        ]:
            v = self.preferences[key] = tk.BooleanVar(value=self.cfg.get(key, False))
            tk.Checkbutton(
                parent,
                text=label,
                variable=v,
                bg=BG,
                fg=FG,
                selectcolor=SOFT,
                font=(FONT, 9),
                activebackground=BG,
                activeforeground=ICE,
                highlightthickness=0,
                bd=0,
                command=self.apply_prefs,
            ).pack(anchor="w", pady=p(2))
        self.footer = self._txt(
            parent,
            "未启用全局热键" if self.args.no_hotkeys else "正在注册热键…",
            DIM,
            8,
            wraplength=p(352),
        )
        self.footer.pack(fill="x", pady=p(8))
        self._txt(parent, "威望无法确认时沿用手选。队友信息只读。", DIM, 8).pack(
            anchor="w"
        )
        self._txt(
            parent,
            "演示模式不写入配置" if self.demo else "更改立即生效，正常退出后保存。",
            ICE,
            8,
        ).pack(anchor="w")

    def apply_prefs(self):
        old = self.cfg["auto_army"]
        if self.cfg["auto_mutators"] and not self.preferences["auto_mutators"].get():
            for key in self._factors.detected:
                if key in self.mutations:
                    self.preferences[key].set(False)
            self._factors = mutation_watch.Watch()
        for key, v in self.preferences.items():
            if key in self.mutations:
                continue
            self.cfg[key] = v.get() if isinstance(v, tk.BooleanVar) else float(v.get())
        if not self.cfg["sound"]:
            self._speaker.reset()
            self._finish.voice = None
        if not self.cfg["auto_upgrades"]:
            self._finish = upgrade_alerts.Finish()
        self.root.attributes("-alpha", self.cfg["alpha"])
        self._window_style()
        if old and not self.cfg["auto_army"]:
            self.clear_auto_army()
        if not old and self.cfg["auto_army"]:
            self.restore_army(self._current_commander()["id"])
        self.changed()

    def _army_panel(self, parent):
        p = self.px
        self._txt(parent, "作战人口  ·  自动估算 / 手填 / 框选", FG, 10, True).pack(
            anchor="w"
        )
        self.use_limit = tk.BooleanVar(value=bool(self.cfg.get("filter_supply", False)))
        tk.Checkbutton(
            parent,
            text=f"仅首升建议使用人口门槛（默认 >{balance.ARMY_GATE}）",
            variable=self.use_limit,
            bg=BG,
            fg=ICE,
            selectcolor=SOFT,
            activebackground=BG,
            activeforeground=FG,
            highlightthickness=0,
            command=lambda: (self.manual_army(), self.changed()),
            font=(FONT, 9),
        ).pack(anchor="w", pady=p(6))
        self.supply_rows = []
        for i in range(3):
            f = self._frame(parent, PANEL)
            f.pack(fill="x", pady=p(2))
            label = self._txt(f, "", FG, 9, True, width=8)
            label.pack(side="left", padx=p(7))
            var = tk.StringVar(value="0")
            entry = tk.Entry(
                f,
                textvariable=var,
                font=("Consolas", 12),
                bg=SOFT,
                fg=FG,
                insertbackground=ICE,
                bd=0,
                width=5,
                justify="center",
            )
            entry.pack(side="left")
            entry.bind("<KeyPress>", lambda e: self.manual_army())
            entry.bind("<Return>", lambda e: self.save_supply())
            self._txt(f, "人口", DIM, 8).pack(side="left", padx=p(4))
            for amount in [-5, 5, 10]:
                self._btn(
                    f,
                    f"{amount:+}",
                    lambda i=i, a=amount: self.add_supply(i, a),
                    width=3,
                ).pack(side="left", pady=p(7), padx=p(2))
            self.supply_rows.append((f, label, var))
        self._btn(
            parent, "应用人口并返回总览", self.save_supply, SOFT, ICE, pady=p(5)
        ).pack(fill="x", pady=p(8))
        self.army_note = self._txt(parent, "", DIM, 9, wraplength=p(354))
        self.army_note.pack(fill="x")
        self.sensor_panel(parent)

    def add_supply(self, i, amount):
        self.manual_army()
        v = self.supply_rows[i][2]
        try:
            n = float(v.get())
        except ValueError:
            n = 0
        v.set(f"{min(200, max(0, n + amount)):g}")

    def save_supply(self):
        try:
            vals = [float(r[2].get()) for r in self.supply_rows[: len(self.categories)]]
            if any(not 0 <= x <= 200 for x in vals) or sum(vals) > 200:
                raise ValueError
        except ValueError:
            self.army_note.configure(text="请输入非负人口，合计不超过 200。", fg=RED)
            return
        self.manual_army()
        self.sensor_reset()
        self.army_note.configure(text="换局或切换指挥官后需要重新输入。", fg=DIM)
        self.supply = vals
        for i, value in enumerate(vals):
            self.supply_rows[i][2].set(f"{value:g}")
        self.use_limit.set(True)
        self.changed()
        self.page(0)

    def sync_army(self, cid):
        key = (self._ocr_token, cid)
        if key == getattr(self, "army_key", None):
            return
        self._finish = upgrade_alerts.Finish()
        self.army_key = key
        # 自动填入人口时会暂时勾选首升门槛。切换后恢复玩家的实际偏好。
        if self._army_active:
            self.use_limit.set(bool(self.cfg.get("filter_supply", False)))
            self.show_army_label()
        self._manual_supply = False
        self._army = None
        self._army_active = False
        self.army_choice.set("按人口判断")
        self.categories = categories(cid)
        self.supply = [0] * len(self.categories)
        self._reminders = []
        if getattr(self, "_marks_token", None) != self._ocr_token:
            self._marks_token = self._ocr_token
            self._undo.clear()
            self._auto_marks.clear()
            self._nag.clear()
            self._research.clear()
            self._durations.clear()
        self._forecast_offset = 0
        self.sensor_reset()
        for i, (f, label, var) in enumerate(self.supply_rows):
            var.set("0")
            if i < len(self.categories):
                label.configure(text=self.categories[i])
                for child in f.winfo_children():
                    if child.winfo_class() in ("Entry", "Button"):
                        child.configure(state="normal")
            else:
                label.configure(text="—")
                for child in f.winfo_children():
                    if child.winfo_class() in ("Entry", "Button"):
                        child.configure(state="disabled")
        self.army_note.configure(
            text="人口用于威胁评估和可选的首升建议。已点的攻防始终跟踪，单项静音除外。",
            fg=DIM,
        )
        self.restore_army(cid)

    def changed(self):
        if not self._army_active:
            self.cfg["filter_supply"] = self.use_limit.get()
        self._upgrade_key = self._wave_key = self._shown = None
        self.refresh_clock()
        self._update_ad_head_hint()
        self._fit_height()

    def mute_row(self, row):
        if not row["id"]:
            return
        key = self._upgrade_track_key(self._current_commander()["id"], row["id"])
        self._muted.symmetric_difference_update([key])
        self.cfg["muted_tracks"] = sorted(self._muted)
        self.changed()

    def _undo_key(self):
        # 同一局中每位指挥官各保留最后一次手动校准，按钮只处理当前页。
        prefix = self._current_commander()["id"] + ":"
        return next((key for key in self._undo if key.startswith(prefix)), None)

    def undo(self):
        key = self._undo_key()
        if key is None:
            return
        level, mark, alerted, end, duration, *flags = self._undo.pop(key)
        if flags and flags[0]:  # 旧的五项快照没有待核标记。
            self._uncertain.add(key)
        self.track_levels[key] = level
        self.track_marks[key] = mark
        self.ad_alerted[key] = alerted
        for values, value in ((self._research, end), (self._durations, duration)):
            if value is None:
                values.pop(key, None)
            else:
                values[key] = value
        self.changed()

    def _fit_height(self):
        if self._closing or self._fitting:
            return
        self._fitting = True
        try:
            self.root.update_idletasks()
            w = self.pet_layout().w if self.collapsed else self.px(390)
            h = self.pet_layout().h if self.collapsed else self.root.winfo_reqheight()
            point = getattr(self, "_restore_xy", None)
            if point is None:
                anchor = getattr(self, "_anchor", None)
                point = (
                    anchor - w if anchor is not None else self.root.winfo_x(),
                    self.root.winfo_y(),
                )
            x, y = desktop.fit(*point, w, h)
            geo = f"{w}x{h}+{x}+{y}"
            if self.root.geometry() != geo:
                self.root.geometry(geo)
        finally:
            self._fitting = False

    def _set_locked(self, locked):
        if locked and not self.can_unlock():
            self.lock_btn.configure(text="无法锁定")
            self._lock_label_state = None
            self.root.after(1500, self._refresh_lock_labels)
            return
        super()._set_locked(locked)
        locked = self.locked
        if locked:
            self._pressed = None
            self._clear_hover()
            if self.collapsed:
                self.update_pet()
            self.launch_row.cancel(refresh=True)

    def _refresh_lock_labels(self):
        locked = self.locked
        tray_ok = bool(self.tray and self.tray.available)
        state = locked, tray_ok, self.hotkey_map.get("lock", "")
        if getattr(self, "_lock_label_state", None) == state:
            return
        self._lock_label_state = state
        self.title_label.configure(text="合作助手" if not locked else "已锁定")
        self.lock_btn.configure(
            text=("托盘解锁" if tray_ok else "解锁 " + self.hotkey_map.get("lock", ""))
            if locked
            else "锁定"
        )

    def _set_wave_card(self, head, detail, color, bg=None, border=None):
        self.wave_head.configure(text=head)
        self.wave_detail.configure(text=detail)

    def _refresh_status(self):
        if self.collapsed:
            return
        route, _ = self._display_route()
        key = self.in_game, self.api_status, route, int(self.game_time)
        if key == self._status_key:
            return
        self._status_key = key
        self.status_label.configure(
            text=(route or "识别地图中")
            + "   "
            + self._m.fmt_time(self.game_time)
            if self.in_game
            else "星际争霸 II   /   合作任务"
        )
        live = (
            "等待" not in self.api_status
            and "未连接" not in self.api_status
            and "无响应" not in self.api_status
        )
        self.api_label.configure(
            text="" if self.demo else ("已连接" if live else "离线"),
            fg=GOLD if self.demo else ICE if live else DIM,
        )

    def _apply_snapshot(self, snapshot, new_game=False):
        if (
            not self.manual_map
            and not self.current_map
            and snapshot.map_hint
            and not snapshot.players
        ):
            self.current_map = self.data.resolve_map(snapshot.map_hint) or ""
        super()._apply_snapshot(snapshot, new_game=new_game)

    def _handle_snapshot(self, snapshot, status):
        if snapshot is not None and not snapshot.in_game:
            return super()._handle_snapshot(None, "游戏在菜单中")
        if snapshot is not None and (
            not math.isfinite(snapshot.display_time) or snapshot.display_time < 0
        ):
            return super()._handle_snapshot(None, "无响应")
        super()._handle_snapshot(snapshot, status)

    def _start_game(self, snapshot):
        self._clear_hover()
        if self.in_game:
            for k in self.mutations:
                self.preferences[k].set(False)
        self._deploy_anchor = self._revive_anchor = None
        self._forecast_offset = 0
        self._sync_commander_id = ""
        self._sync_commander_applied = False
        super()._start_game(snapshot)
        self._refresh_recommendation()

    def _refresh_recommendation(self):
        super()._refresh_recommendation()
        lines = self.reco_label.cget("text").splitlines()
        if lines and lines[0].startswith("敌方："):
            lines = lines[1:]
        text = "\n".join(lines)
        if "反隐" in text.replace("敌方有隐形单位，记得带反隐。", ""):
            text = text.replace("敌方有隐形单位，记得带反隐。", "")
        self.reco_label.configure(text=text)
        self._shown = None
        if hasattr(self, "prediction"):
            self.render()

    def _ocr_ready_time(self):
        return 120 if self.current_map == "亡者之夜" else super()._ocr_ready_time()

    def _commander_clock(self):
        """两层刷新缓存共用相同边界。只在实际显示值变化时重绘。"""
        return (
            self._couple.expired(self),
            self._pump.clock_key(self),
            self._prophet.clock_key(self),
            self._scientist.clock_key(self),
            self._emperor.clock_key(self),
        )

    def render(self):
        """返回是否已刷新画面。攻防可以单独变化，不必每次都更新两遍挂件。"""
        now = self.game_time
        focus = self.wave_view()
        ev = focus.wave
        comp = self._current_comp()
        panel = (
            focus.active,
            focus.urgent,
            self.train_view(),
            focus.lanes if ev else "",
            focus.gathering,
            focus.following and focus.following["t"],
            self._ocr_token,
            self.current_map,
            self.wave_state,
            ev and ev["t"],
            self.comp_var.get(),
            self.commander_var.get(),
            self._forecast_offset,
            self.preferences["unseen"].get(),
            self._idle,
            tuple(getattr(self, "supply", [])),
            self.army_choice.get(),
            self._current_prestige_index(),
            self.in_game,
            self.cfg["lead_seconds"],
        )
        sign = (
            panel,
            focus.header,
            int(now),
            bool(now % 1),
            self._mutation_ticks(now),
            self._commander_clock(),
        )
        if sign == self._shown:
            return False
        only_clock = self._shown is not None and self._shown[0] == panel
        self._shown = sign
        self.mutation_display()
        # 仍计算挂件、战损和提示。后台完整面板仅在波次、配置或同步数据有变时刷新。
        if self.collapsed and only_clock:
            self.update_pet()
            return True
        fmt = self._m.fmt_time
        schedule = self.active_schedule() if self.in_game else {}
        events = schedule.get("events", [])
        upcoming = [
            e for e in events if e["t"] > now
            and not (e.get("wave") and self._clearance.is_closed(self.current_map, e))
        ]
        active = focus.active
        remaining = ev["t"] - now if ev else 0
        warn = bool(ev and remaining <= self.cfg["lead_seconds"])
        shade = RED if active else GOLD if warn else ICE
        tag = "正在进攻" if active else "红点预警" if warn else "下一波"
        clock = fmt(math.ceil(max(0, remaining))) if ev else "--:--"
        title = (
            self._m.summarize_wave(ev) + (" · 推算" if ev.get("estimated") else "")
            if ev
            else "战网启动参数"
            if not self.in_game
            else "请选择地图"
            if not schedule
            else "固定波次结束"
        )
        sub = (
            "可在地图栏手动选择"
            if not schedule
            else "留意任务目标的进度"
        )
        if active:
            clock = "+" + fmt(now - ev["t"])
        if ev:
            sub = f"预计 {fmt(ev['t'])} 刷新" if not active else "红点已刷新"
        if self.current_map == "亡者之夜" and self.in_game:
            n, day, change = night_phase(now, self._night_clock)
            sub = f"第 {n} {'天' if day else '夜'}  ·  {fmt(math.ceil(change - now))} 后{'入夜' if day else '天亮'}"
            if not warn:
                title = f"第 {n} 天  ·  清理建筑" if day else f"第 {n} 夜  ·  回防"
                tag = "距入夜" if day else "距天亮"
                clock = fmt(math.ceil(change - now))
                sub = "首夜无常规空投" if n == 1 else "空投时间为估计值"
        if self.current_map == "净网行动" and self.in_game and not ev:
            title = "攻基地预估结束"
            sub = "留意运输机和压制塔"
        if schedule.get("pending") and not ev:
            title = "等待本局路线"
            sub = ("首波约 " + schedule["possible_first"] + "，可手动换分支" if now < schedule["pending_until"]
                   else "正在复核路线，可手动换分支")
        if schedule.get("advisory") and not ev:
            title, sub = schedule["advisory"]
        future = waveclock.grouped(e for e in upcoming if e.get("wave"))
        if focus.simultaneous:
            title = focus.lanes + (" · 推算" if ev.get("estimated") else "")
        risks = threats(self, ev, comp)
        if risks:
            sub = (self.risk(ev, comp).warning or "带反隐") + " · " + "、".join(risks)
        if ev and ev.get("gather"):
            if "T" in ev.get("label", "") and not focus.simultaneous:
                title = ev["label"]
            tail = ev.get("ping_slack", 0)
            window = f"～{fmt(ev['t'] + tail)}" if tail else ""
            sub = f"{fmt(ev['spawn'])} 出兵 · 约 {fmt(ev['t'])}{window} 红点" + (
                (" · " + self.risk(ev, comp).warning) if risks else ""
            )
            tag = "集结中" if focus.gathering else "预计进攻" if active else tag
        if ev and ev.get("window"):
            lo, hi = ev["window"]
            delta = ev["t"] - ev.get("base", ev["t"])
            sub = f"运输机触发 · 预计 {fmt(lo + delta)}～{fmt(hi + delta)}" + (
                (" · " + self.risk(ev, comp).warning) if risks else ""
            )
            tag = "预计攻基地"
        if ev and ev.get("estimate_only") and not ev.get("window"):
            tag = "预计进攻"
            sub = ev.get("estimate_hint", "出发时间以小地图为准")
            if risks:
                sub += " · " + (self.risk(ev, comp).warning or "带反隐")
        imminent = focus.following
        if imminent:
            sub += (
                f"  /  {waveclock.lane(imminent)} {math.ceil(imminent['t'] - now)} 秒"
            )
        train = self.train_view() if not focus.urgent else None
        if train:
            sub = train.bubble[2]
            title = train.title
            remaining = train.seconds
            tag, shade, clock = "列车预报", GOLD, fmt(remaining)
        self.timer.configure(
            text=clock,
            fg=shade,
            font=("Consolas", 19 if len(clock) > 5 else 23, "bold"),
        )
        self.timer_tag.configure(text=tag if ev or train else "红点计时", fg=shade)
        self.strip.configure(bg=shade)
        self.headline.configure(text=title)
        if self.in_game or self.demo:
            self.launch_row.show(False)
            self.subline.configure(text=sub, fg=GOLD if risks else DIM)
            self.subline.pack(anchor="w")
        else:
            self.subline.pack_forget()
            self.launch_row.show(not self.collapsed)
        width = self.px(364)
        frac = (
            max(0, min(1, 1 - remaining / max(60, self.cfg["lead_seconds"])))
            if ev or train
            else 0
        )
        self.progress.coords(self.fill, 0, 0, int(frac * width), self.px(3))
        self.progress.itemconfigure(self.fill, fill=shade)
        for i, (f, c, l) in enumerate(self.lines):
            if i < len(upcoming):
                a = upcoming[i]
                c.configure(text=fmt(a["t"]))
                l.configure(
                    text=(
                        self._m.summarize_wave(a)
                        + ("*" if a.get("estimated") else "")
                        + ("  ·  反隐" if threats(self, a, comp) else "")
                    )
                    if a.get("wave")
                    else a["label"]
                )
                if not f.winfo_manager():
                    f.pack(fill="x", padx=self.px(8), pady=self.px(2))
            else:
                f.pack_forget()
        self.forecast(([ev] if ev else []) + [a for a in future if a != ev], comp)
        self.update_pet()
        self.portrait(self._face)
        newsize = (
            title,
            sub,
            len(upcoming[:3]),
            self.prediction.cget("text"),
            self.mutbar.winfo_reqheight(),
        )
        if newsize != getattr(self, "_layout", None):
            self._layout = newsize
            self.root.after_idle(self._fit_height)
        return True

    def forecast(self, waves, comp):
        current = (self.current_map, waves[0]["t"] if waves else None)
        if current != getattr(self, "_preview_key", None):
            self._forecast_offset = 0
            self._preview_key = current
        self._forecast_offset = max(0, min(len(waves) - 1, self._forecast_offset))
        ev = waves[self._forecast_offset] if waves else None
        self.prev_btn.configure(state="normal" if self._forecast_offset else "disabled")
        self.next_btn.configure(
            state="normal" if self._forecast_offset + 1 < len(waves) else "disabled"
        )
        self.forecast_title.configure(
            text=(
                "当前 / 下一波"
                if not self._forecast_offset
                else f"后续第 {self._forecast_offset} 波"
            )
            + ("   " + self._m.fmt_time(ev["t"]) if ev else "")
        )
        lines, alarm = prediction(self, ev, comp)
        estimate = self.estimate(ev, comp)
        if estimate:
            lines = estimate[0] + "  " + estimate[1] + "\n" + estimate[2] + "\n" + lines
        elif ev:
            lines = "本波样本不足，暂不估算总血盾\n" + lines
        if ev:
            report = self.risk(ev, comp)
            if report.targets or report.detection:
                lines = (
                    f"{report.profile} · {report.level}  {report.short()}\n{report.advice}\n"
                    + lines
                )
        self.prediction.configure(text=lines)
        if ev and report.warning:
            alarm = report.warning + " · " + alarm
        self.counter.configure(text=alarm, fg=GOLD if "反隐" in alarm else DIM)

    def preview_wave(self, step):
        self._forecast_offset = max(0, self._forecast_offset + step)
        self.render()

    def portrait(self, state):
        import os

        cid = self._current_commander()["id"]
        key = cid, state
        if key == getattr(self, "art_key", None):
            return
        self.art_key = key
        self._portrait_label.pack_forget()
        for pose in (state, "normal"):
            path = os.path.join(
                self._m.BASE_DIR, "data", "portraits", cid, pose + ".png"
            )
            if not os.path.isfile(path):
                continue
            try:
                img = tk.PhotoImage(file=path)
                factor = max(1, math.ceil(max(img.height(), img.width()) / self.px(92)))
                self._photo = img.subsample(factor)
                self._portrait_label.configure(image=self._photo)
                self._portrait_label.pack(side="right", padx=self.px(3))
                break
            except tk.TclError:
                continue

    def sensor_panel(self, parent):
        p = self.px
        self.sensor_job = None
        self.sensor_epoch = 0
        self.zones = {}
        self.sensor_status = self._txt(
            parent,
            "仅限同种兵的独立编队。框选一个编队数量，再指定每只占用的人口。",
            DIM,
            8,
            wraplength=p(353),
        )
        self.sensor_status.pack(fill="x", pady=p(6))
        f = self._frame(parent)
        f.pack(fill="x")
        self.slot = tk.StringVar()
        self.selector = self._combo(f, self.slot, [], width=7, on_change=lambda: None)
        self.selector.pack(side="left")
        self.multiplier = tk.StringVar(value="1")
        self._txt(f, " × ", DIM).pack(side="left")
        self._combo(
            f,
            self.multiplier,
            ["0.5", "1", "2", "3", "4", "5", "6", "8"],
            width=4,
            on_change=lambda: None,
        ).pack(side="left")
        self._btn(f, "框选数量", self.pick_region, SOFT, ICE).pack(
            side="left", padx=p(5)
        )
        self._btn(f, "停止", self.sensor_reset).pack(side="left")
        self.root.after(1000, self.sensor_tick)

    def sensor_reset(self):
        for i in self.zones:
            if i < len(self.supply):
                self.supply[i] = 0
                self.supply_rows[i][2].set("0")
        self.sensor_epoch += 1
        self.zones.clear()
        self.samples = {}
        self.last_read = {}
        if hasattr(self, "categories"):
            self.selector.configure(values=self.categories)
            self.slot.set(self.categories[0])
        self.sensor_status.configure(
            text="可选 OCR · 选类别和单只人口，再框选同兵种编队的数量。每类限一框，仅在游戏前台读取。"
        )

    def pick_region(self):
        if self.demo or not self.in_game:
            self.sensor_status.configure(
                text="需要在实际对局中使用，请以窗口或无边框模式启动游戏。"
            )
            return
        self.sensor_status.configure(
            text="3 秒内切回游戏，拖框只圈编队数量。Esc 取消。"
        )
        epoch = self.sensor_epoch

        def begin():
            if epoch != self.sensor_epoch or not self._sc2_is_foreground():
                self.sensor_status.configure(text="未找到前台 SC2，已取消。")
                return
            w = tk.Toplevel(self.root)
            w.overrideredirect(True)
            w.geometry(f"{w.winfo_screenwidth()}x{w.winfo_screenheight()}+0+0")
            w.attributes("-topmost", True)
            w.attributes("-alpha", 0.32)
            cv = tk.Canvas(w, bg="#112336", cursor="crosshair", highlightthickness=0)
            cv.pack(fill="both", expand=True)
            box = cv.create_rectangle(0, 0, 0, 0, outline="white", width=2)
            anchor = []

            def drag(e):
                if anchor:
                    cv.coords(box, *anchor, e.x, e.y)

            def done(e):
                w.destroy()
                if not anchor or epoch != self.sensor_epoch:
                    return
                x, y = anchor
                if not (5 <= abs(x - e.x) <= 180 and 6 <= abs(y - e.y) <= 100):
                    self.sensor_status.configure(text="框选范围不合适，仅圈住数字。")
                    return
                i = self.categories.index(self.slot.get())
                self.manual_army()
                self.zones[i] = (
                    (min(x, e.x), min(y, e.y), max(x, e.x), max(y, e.y)),
                    float(self.multiplier.get()),
                )
                self.sensor_epoch += 1
                self.samples.clear()
                self.supply[i] = 0
                self.supply_rows[i][2].set("0")
                self.use_limit.set(True)
                self.sensor_status.configure(text="待读数，切回游戏后自动更新。")
                self.changed()

            cv.bind(
                "<ButtonPress-1>", lambda e: anchor.__setitem__(slice(None), [e.x, e.y])
            )
            cv.bind("<B1-Motion>", drag)
            cv.bind("<ButtonRelease-1>", done)
            w.bind("<Escape>", lambda e: w.destroy())
            w.focus_force()

        self.root.after(3000, begin)

    def sensor_tick(self):
        if self._closing:
            return
        self.root.after(1000, self.sensor_tick)
        if not self.zones or not self.in_game or self.demo:
            return
        now = time.monotonic()
        if self.sensor_job is not None and not self.sensor_job.is_alive():
            self.sensor_job = None
            epoch, values = self.sensor_result
            if epoch == self.sensor_epoch:
                for i, value in values.items():
                    if value is not None and self.samples.get(i) == value:
                        self.last_read[i] = now
                        self.supply[i] = value
                        self.supply_rows[i][2].set(f"{value:g}")
                    self.samples[i] = value
        for i in self.zones:
            if now - self.last_read.get(i, 0) > 18:
                self.supply[i] = 0
                self.supply_rows[i][2].set("0")
                if self.last_read.pop(i, None) is not None:
                    self.samples.pop(i, None)
        self.sensor_status.configure(
            text="编队估算 · "
            + "   ".join(
                self.categories[i]
                + (" " + str(self.supply[i]) if i in self.last_read else " 待读")
                for i in self.zones
            )
        )
        if (
            self.sensor_job
            or self.ocr_busy
            or now - getattr(self, "_scan_time", 0) < 4
            or not self._sc2_is_foreground()
        ):
            return
        import threading

        zones = dict(self.zones)
        epoch = self.sensor_epoch
        self._scan_time = now
        self.sensor_result = (epoch, {})

        def read():
            values = {}
            for i, (box, scale) in zones.items():
                if (
                    self._closing
                    or epoch != self.sensor_epoch
                    or not self._sc2_is_foreground()
                ):
                    break
                values[i] = read_count(self._m.ocr, box, scale)
            self.sensor_result = (epoch, values)

        self.sensor_job = threading.Thread(target=read, daemon=True)
        self.sensor_job.start()


def read_count(ocr, box, multiplier):
    import tempfile, os, subprocess, re

    try:
        from PIL import ImageGrab

        img = ImageGrab.grab(bbox=box).convert("L")
        from PIL import Image

        img = img.point(lambda p: 0 if p > 146 else 255)
        crop = img.point(lambda p: 255 - p).getbbox()
        if not crop:
            return None
        img = img.crop(crop)
        w = max(3, int(img.width * 36 / img.height))
        if w > 180:
            return None
        with Image.open(os.path.join(ocr.BASE_DIR, "data", "marker.png")) as marker:
            framed = Image.new("L", (marker.width * 2 + w + 64, 75), 255)
            framed.paste(marker, (12, 20))
            framed.paste(img.resize((w, 36)), (marker.width + 32, 20))
            framed.paste(marker, (marker.width + w + 52, 20))
        img = framed.convert("RGB")
        with tempfile.TemporaryDirectory(prefix="sc2_count_") as temp:
            src = os.path.join(temp, "n.png")
            dest = os.path.join(temp, "n.txt")
            img.save(src)
            subprocess.run(
                [
                    ocr._powershell(),
                    "-NoProfile",
                    "-NonInteractive",
                    "-File",
                    ocr.SCRIPT,
                    src,
                    dest,
                ],
                creationflags=0x08000000,
                timeout=4,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            with open(dest, encoding="utf-8-sig") as f:
                raw = f.read().strip()
            m = re.fullmatch(r"SC\s*([0-9]{1,3})\s*SC", raw, re.I)
            if m and int(m[1]) * multiplier <= 200:
                return int(m[1]) * multiplier
    except Exception:
        return None


def categories(cid):
    if cid in ("Raynor", "Stukov", "Nova"):
        return ["步兵", "地面机械", "空军"]
    if cid in ("Kerrigan", "Stetmann"):
        return ["近战", "远程", "空军"]
    return ["地面", "空军"]


def relevant(cid, tid, values, threshold):
    land = sum(values[:-1]) > threshold
    air = values[-1] > threshold
    if tid.startswith("infantry"):
        return values[0] > threshold
    if tid.startswith("vehicle") and len(values) == 3:
        return values[1] > threshold or air
    if tid.startswith("air"):
        return air
    if tid.startswith("ground"):
        return land
    if tid in ("melee_attack", "missile_attack") and len(values) == 3:
        return land and values[0 if tid == "melee_attack" else 1] > 0
    if tid == "missile_attack":
        return land
    return land or air


RISK = dict(
    DarkTemplar="常驻隐形",
    ArbiterMP="范围隐形",
    Ghost="可能隐形",
    Banshee="技能隐形",
    Wraith="可能隐形",
    LurkerMP="潜地攻击",
    SwarmHostMP="潜地风险",
)
DETECT = dict(
    Raynor="析象扫描",
    Kerrigan="眼虫",
    Artanis="侦测器",
    Swann="科学船",
    Zagara="眼虫",
    Vorazun="先知",
    Karax="侦测器",
    Abathur="眼虫",
    Alarak="浩劫",
    Nova="铁鸦II型",
    Stukov="眼虫",
    Fenix="侦测器",
    Dehaka="原始蠕虫",
    Horner="忒伊亚铁鸦",
    Tychus="天狼星的战狼炮台",
    Zeratul="萨尔纳加观察者",
    Stetmann="机械眼虫",
    Mengsk="帝国见证者",
)


def _wave_tiers(app, event):
    return waveclock.wave_tiers(event)


def pool(app, event, comp):
    if not event or not comp:
        return [], ""
    tiers = _wave_tiers(app, event)
    if tiers:
        # 同秒的另一条路线可能有首路没有的隐形或埋地单位。语音和界面共用这份候选。
        units = dict.fromkeys(
            u for tier in tiers
            for u in (app.data.enemy_tier(comp["id"], tier) or {}).get("possible_units", ())
        )
        return list(units), tiers[0]
    return sorted(
        {
            u
            for n in range(1, 8)
            for u in (app.data.enemy_tier(comp["id"], f"T{n}") or {}).get(
                "possible_units", []
            )
        }
    ), ""


def risk(uid, t):
    if uid == "Banshee" and t < 720:
        return ""
    return RISK.get(uid, "")


def threats(app, event, comp):
    if app.preferences["unseen"].get():
        return ["全隐突变"]
    units, tier = pool(app, event, comp)
    # 缺本波科技等级时，pool 是整套编队的并集，只用于展开页候选列表。
    if not tier:
        return []
    return [app.stats[u][0] for u in units if risk(u, event["t"])]


def prediction(app, event, comp):
    units, tier = pool(app, event, comp)
    hits = threats(app, event, comp)
    advice = (
        "建议反隐 · " + DETECT.get(app._current_commander()["id"], "侦测单位")
        if hits
        else "仅估算标准波次，不含额外突变和地图守军。"
    )
    if not event or not comp:
        return (
            "等待固定波次"
            if not event
            else "请先选择敌方编队，或悬停游戏内敌方图标读取。"
        ), advice
    if not tier:
        potential = [app.stats[u][0] for u in units if risk(u, event["t"])]
        if potential and not hits:
            advice = "编队可能含" + "、".join(potential) + " · 本波未确认"
        return "无本波科技等级，仅列编队候选\n" + "、".join(
            app.stats[u][0] for u in units
        ), advice
    if event.get("estimated"):
        advice = "* 科技等级按波次推算。" + advice
    lines = ["＋".join(_wave_tiers(app, event)) + " 候选单位    生命   护盾   特性"]
    for u in sorted(units, key=lambda x: not risk(x, event["t"])):
        name, hp, shield, air = app.stats[u]
        padding = "  " * (7 - len(name))
        lines.append(
            f"{name}{padding} {hp:>4}    {shield:>3}   "
            + (risk(u, event["t"]) or ("空中" if air else "地面"))
        )
    for token in event.get("meta", "").split("|")[1:]:
        u, _, n = token.partition("*")
        if u.lower().startswith("hybrid") or u not in app.stats:
            continue
        name, hp, sh, _ = app.stats[u]
        count = int(n or 1)
        lines.append(f"{name} ×{count}   合计 {(hp + sh) * count} 血盾")
    return "\n".join(lines), advice


def mutator(key, now, anchor=None):
    if key in ("rift", "revive"):
        if key == "revive" and anchor is None:
            return "请标记首杀或出现", None
        start, period = (140, 90) if key == "rift" else (anchor, 55)
        target = (
            start
            if now < start
            else start + period * (1 + int((now - start) // period))
        )
        return ("×2" if target < 500 else "×4") if key == "rift" else "约", target - now
    if key == "prop":
        starts = (*range(208, 569, 90), *range(628, 1289, 60), 1328, 1378)
        t = next((x for x in starts if x > now), None)
        if t is None:
            t = 1428 + 50 * max(0, int((now - 1428) // 50) + 1)
        amount = 1 if t < 748 else 2 if t < 1108 else 4 if t < 1428 else 5
        return "×" + str(amount), t - now
    if key == "deploy":
        return "约", mutation_watch.deployment(now, anchor)[1]
    if key == "hero":
        t = next(
            (t for t in (*range(300, 841, 90), *range(900, 1201, 60)) if t > now), None
        )
        if t is None:
            t = 1200 + 30 * (int((now - 1200) // 30) + 1)
        return ("池 +2" if t == 300 else "池 +1"), t - now
    return "需反隐", None
