"""挂件布局和两行战术提示。所有尺寸以 96 DPI 为基准，独立于展开面板。"""

def nuclear_badge(canvas, layout, level):
    """角色下方固定提示，不占上方的红点、升级或反隐气泡。"""
    if not level:
        return
    w = layout.avatar
    cx = layout.ax
    cy = min(layout.h-0.11*w, layout.ay+0.50*w)
    if getattr(layout, "strip", 0):
        # 双重 50% 缩放时最小字号仍需留出几像素。
        cy = min(cy, layout.h - layout.strip - max(6, 0.11*w))
    scale = w/114
    fg = "#fff1a3" if level == 1 else "#fffadd"
    bg = "#491827" if level == 1 else "#a21f29"
    def point(x, y):
        return round(cx+x*scale),round(cy+y*scale)
    canvas.create_polygon(
        *(point(x,y) for x,y in ((-44,0),(-38,-9),(38,-9),(44,0),(38,9),(-38,9))),
        fill=bg,outline="#ff9e4c",width=max(1,round(scale)),tags="nuclear")
    for a in (30,150,270):
        canvas.create_arc(*point(-35,-7),*point(-21,7),start=a,extent=60,
                          outline="",fill=fg,tags="nuclear")
    canvas.create_oval(*point(-31,-3),*point(-25,3),fill=bg,outline="",tags="nuclear")
    canvas.create_oval(*point(-30,-2),*point(-26,2),fill=fg,outline="",tags="nuclear")
    canvas.create_text(*point(7,0),text="幽灵防核" if w >= 55 else "防核",fill=fg,
                       font=("Microsoft YaHei UI", -max(5,round(12*scale)), "bold"),tags="nuclear")

import tkinter as tk
from dataclasses import dataclass

SIZES = {
    "pet_zoom": "整体",
    "pet_actor": "角色",
    "pet_gauge": "仪表",
    "pet_bubble": "气泡",
}

# 单独绘制的表情放在 data/crew/<指挥官>-<表情>.png，常态仍从旧三格原稿取。
REACTIONS = {
    "Raynor": {"wave", "regroup"},
    "Kerrigan": {"wave", "ascended", "idle", "regroup"},
    "Swann": {"wave", "idle", "regroup"},
    "Zagara": {"wave", "idle", "regroup"},
    "Vorazun": {"wave", "idle", "regroup"},
    "Karax": {"wave", "idle", "regroup"},
    "Abathur": {"wave", "idle", "regroup"},
    "Alarak": {"wave", "idle", "regroup"},
    "Stukov": {"wave", "idle", "regroup"},
    "Fenix": {"wave", "idle", "regroup"},
    "Dehaka": {"wave", "idle", "regroup"},
    "Horner": {"wave", "idle", "regroup"},
    "Tychus": {"wave", "idle", "regroup"},
    "Zeratul": {"wave", "left", "storm", "idle", "idle3", "braid", "regroup"},
    "Stetmann": {"wave", "idle", "regroup"},
    "Mengsk": {"wave", "idle", "regroup"},
    "Nova": {"wave", "idle", "regroup", "aim"},
}


def pose(cid, view, idle):
    # 出兵后的前 4 秒同时属于紧急提醒和接敌。表情跟随仪表的本波，避免继续惊慌。
    if view.active and "ascended" in REACTIONS.get(cid, ()):
        return "ascended"
    if cid in ("Zagara", "Vorazun", "Karax", "Abathur", "Alarak", "Nova", "Stukov", "Fenix", "Dehaka", "Horner", "Tychus", "Zeratul", "Stetmann", "Mengsk") and view.active:
        return "wave"
    if view.urgent:
        return "wave"
    return "idle" if idle else "normal"


def percent(v):
    try:
        return max(50, min(200, round(float(v))))
    except (TypeError, ValueError, OverflowError):
        return 100


@dataclass(frozen=True)
class Layout:
    w: int
    h: int
    avatar: int
    ax: int
    ay: int
    gx: int
    gy: int
    g: float
    bx: int
    by: int
    b: float
    strip: int = 0
    rows: int = 1


def layout(cfg, dpi, sw, sh, fenix=False):
    z, a, g, b = [percent(cfg.get(k, 100)) / 100 for k in SIZES]
    right = max(162 * g, 196 * b)
    width = 114 * a + right + 4
    # 菲尼克斯的全身像较高。按最大允许高宽比 1.236 预留整套表情的高度。
    actor_height = (142 if fenix else 118) * a
    height = max(actor_height, 52 * b + 86 * g) + 4
    rows = 2 if width < 275 or width * z * dpi < 235 else 1
    strip = (
        (rows+1) * 26 * min(1.35 if rows == 1 else 1.8, width / (306 if rows == 1 else 153))
        if fenix
        else 0
    )
    ratio = min(z * dpi, (sw - 4) / width, (sh - 40) / (height + strip))
    p = lambda n: round(n * ratio)
    x = 114 * a
    top = (height - 52 * b - 86 * g) / 2
    return Layout(
        p(width),
        p(height) + p(strip),
        p(114 * a),
        p(58 * a),
        p(height - actor_height / 2 - 1),
        p(x + (right - 162 * g) / 2),
        p(top + 52 * b),
        g * ratio,
        p(x),
        p(top),
        b * ratio,
        p(strip),
        rows,
    )


def message(report, comp, group, urgent, sec, alerts, hidden, hover, prefer, info):
    """红点优先，当前波次建议常驻。悬停圆表切换血盾，不挤占紧急提醒。"""
    names = report.short().removeprefix("留意 ")
    det = hidden or report.detection
    tip = report.advice
    if urgent:
        first = ("接敌！" if not sec else f"{sec} 秒接敌") + (
            " · " + (report.warning or "带反隐") if det else ""
        )
        other = alerts[1] if len(alerts) > 1 else ""
        if "防核" in report.warning:
            first = ("接敌" if not sec else f"{sec}秒") + " · 幽灵隐形防核"
        return "red", first, other or names or (tip if comp else "留意小地图红点")
    if alerts:
        return "gold", alerts[0], (alerts[1] if len(alerts) > 1 else names or info)
    if hover:
        return (
            "cyan",
            group[0] if group else "本波样本不足",
            group[1] if group and group[0].startswith("参考") else names or info,
        )
    if not prefer:
        return None
    if not comp and not names:
        return "cyan", "等待敌方编队", "注意反隐" if det else "可展开手选编队"
    if not names:
        return (
            "cyan",
            info or "下一波",
            tip if report.detection else "保持阵型，留意增援",
        )
    return ("danger" if report.level in ("极高", "高") else "cyan"), names, tip


def direction(wave):
    if not wave:
        return None
    if wave.get("window"):
        a, b = wave["window"]
        delta = wave["t"] - wave.get("base", wave["t"])
        a, b = a + delta, b + delta
        return (
            "cyan",
            "下波攻基地 · 预计",
            f"{a // 60:02}:{a % 60:02}～{b // 60:02}:{b % 60:02}",
        )
    from waveclock import lane

    label = lane(wave)
    t = max(0, int(wave["t"]))
    return (
        "cyan",
        "下波  " + (label or "方位待定"),
        f"{t // 60:02}:{t % 60:02}  " + ("预计红点" if wave.get("gather") else "预计出兵"),
    )


def fighting(report, wave):
    names = report.short().removeprefix("留意 ")
    if report.warning:
        return "danger", names or wave["label"], report.warning + " · 带反隐"
    if names:
        return (
            ("danger" if report.level in ("极高", "高") else "cyan"),
            names,
            report.advice,
        )
    return "cyan", wave["label"], report.advice if report.detection else "留意本波增援"


def draw(canvas, L, msg):
    if not msg:
        return
    theme, title, text = msg
    # 用实色浅底和深色描边，在亮地图与暗地图上都保留轮廓。
    fill, ink, band = {
        "red": ("#fff0ea", "#9e172d", "#ce2339"),
        "gold": ("#fff4d7", "#884507", "#bd5c0b"),
        "danger": ("#fff4e0", "#823b0f", "#bb510d"),
        "cyan": ("#e2f8ff", "#0c475e", "#087390"),
    }[theme]
    s = L.b
    X = lambda x: L.bx + round(x * s)
    Y = lambda y: L.by + round(y * s)

    def points(coords):
        return [Y(n) if i % 2 else X(n) for i, n in enumerate(coords)]

    def polygon(coords, color, **kw):
        canvas.create_polygon(*points(coords), fill=color, tags="speech", **kw)

    def box(x, y, w, h, r, color):
        R = x + w
        B = y + h
        polygon(
            [
                x + r,
                y,
                R - r,
                y,
                R,
                y,
                R,
                y + r,
                R,
                B - r,
                R,
                B,
                R - r,
                B,
                x + r,
                B,
                x,
                B,
                x,
                B - r,
                x,
                y + r,
                x,
                y,
            ],
            color,
            smooth=True,
            splinesteps=18,
        )

    box(0, 1, 195, 49, 10, "#071a2e")
    polygon([3, 25, -7, 40, 9, 36], "#071a2e")
    box(1.5, 2.5, 192, 45, 9, fill)
    polygon([5, 24, -4, 37, 10, 34], fill)
    if theme == "red":
        box(2, 2, 191, 23, 8, band)
        polygon([2, 13, 193, 13, 193, 25, 2, 25], band)
        ink = "white"
    emblem = "white" if theme == "red" else band
    if theme in ("red", "gold", "danger"):
        polygon([14, 6, 22, 20, 6, 20], emblem)
        canvas.create_text(
            X(14),
            Y(15),
            text="!",
            font=("Arial", -max(6, round(11 * s)), "bold"),
            fill=band if theme == "red" else fill,
            tags="speech",
        )
    else:
        polygon([14, 6, 21, 13, 14, 20, 7, 13], band)
        polygon([14, 10, 17, 13, 14, 16, 11, 13], fill)

    def label(x, y, txt, color, base):
        item = canvas.create_text(
            X(x), Y(y), text=txt, anchor="w", fill=color, tags=("speech", "speech_text")
        )
        for size in range(max(6, round(base * s)), max(5, round(10 * s)) - 1, -1):
            canvas.itemconfigure(item, font=("Microsoft YaHei UI", -size, "bold"))
            if canvas.bbox(item)[2] <= X(190):
                return
        short = txt
        while short and canvas.bbox(item)[2] > X(190):
            short = short[:-1]
            canvas.itemconfigure(item, text=short + "…")

    label(27, 14, title, ink, 15)
    label(9, 35, text, "#172b43", 13)


class PetControls:
    def pet_layout(self):
        if self._current_commander()["id"] == "Swann":
            import blueprint

            return blueprint.layout(self.cfg, self.scale, self.root.winfo_screenwidth(),
                                    self.root.winfo_screenheight())
        cid = self._current_commander()["id"]
        if cid == "Mengsk":
            import imperial_ui

            return imperial_ui.layout(
                self.cfg, self.scale, self.root.winfo_screenwidth(), self.root.winfo_screenheight(),
                self.in_game, self._current_prestige_index(),
            )
        if cid == "Stetmann":
            import swarm_panel

            return swarm_panel.layout(
                self.cfg, self.scale, self.root.winfo_screenwidth(), self.root.winfo_screenheight(),
                self.in_game, actor_width=166, actor_height=172, rail_height=36,
            )
        if cid == "Zeratul":
            import swarm_panel

            return swarm_panel.layout(
                self.cfg, self.scale, self.root.winfo_screenwidth(), self.root.winfo_screenheight(),
                False, actor_width=146, actor_height=166,
            )
        if cid == "Tychus":
            import swarm_panel

            return swarm_panel.layout(
                self.cfg, self.scale, self.root.winfo_screenwidth(), self.root.winfo_screenheight(),
                self.in_game, actor_width=174, actor_height=174,
                rail_height=64 if self._current_prestige_index() == 2 else 32,
            )
        if cid == "Horner":
            import swarm_panel

            return swarm_panel.layout(
                self.cfg, self.scale, self.root.winfo_screenwidth(), self.root.winfo_screenheight(),
                self.in_game, actor_width=166, actor_height=166, rail_height=64,
            )
        if cid in ("Kerrigan", "Zagara", "Abathur", "Dehaka"):
            import swarm_panel

            return swarm_panel.layout(
                self.cfg,
                self.scale,
                self.root.winfo_screenwidth(),
                self.root.winfo_screenheight(),
                self.in_game and (cid != "Abathur" or self._current_prestige_index() != 1),
                actor_width=166 if cid == "Dehaka" and self._current_prestige_index() == 3 else 114,
            )
        if cid in ("Artanis", "Vorazun", "Karax", "Alarak", "Nova", "Stukov"):
            import hierarch

            return hierarch.layout(self.cfg, self.scale, self.root.winfo_screenwidth(),
                                    self.root.winfo_screenheight(), self.in_game,
                                    rows={"Vorazun": 2, "Karax": 3, "Alarak": 1, "Nova": 2, "Stukov": 2}.get(cid))
        if self._current_commander()["id"] == "Raynor":
            import bridge

            return bridge.layout(
                self.cfg,
                self.scale,
                self.root.winfo_screenwidth(),
                self.root.winfo_screenheight(),
                self.in_game and self._current_prestige_index() != 1,
            )
        return layout(
            self.cfg,
            self.scale,
            self.root.winfo_screenwidth(),
            self.root.winfo_screenheight(),
            self.in_game and self._current_commander()["id"] == "Fenix",
        )

    def pet_options(self, parent):
        from ui import BG, ICE, FG, SOFT, DIM, FONT

        p = self.px
        self.zoom_vars = {}

        def return_settings():
            self.zoom_page.pack_forget()
            self.settings_page.pack(fill="x")
            self._fit_height()

        def enter_settings():
            self.settings_page.pack_forget()
            self.zoom_page.pack(fill="x")
            self._fit_height()

        self._btn(
            parent, "挂件缩放与常驻气泡 · 雷达和列车  ›", enter_settings, SOFT, ICE, pady=p(4)
        ).pack(fill="x", pady=p(3))
        body = self.zoom_page
        self._btn(body, "‹  返回设置", return_settings, SOFT, ICE).pack(
            anchor="w", pady=p(6)
        )
        self._txt(body, "简易面板缩放", FG, 11, True).pack(anchor="w")
        self._txt(body, "收起后按住 Ctrl 滚轮缩放，Ctrl + 0 恢复默认。", DIM, 9).pack(
            anchor="w", pady=p(4)
        )
        for key, name in SIZES.items():
            line = self._frame(body)
            line.pack(fill="x", pady=p(4))
            self._txt(line, name, FG, 9, width=5).pack(side="left")
            value = self.zoom_vars[key] = tk.IntVar(
                value=percent(self.cfg.get(key, 100))
            )
            lab = self._txt(line, f"{value.get()}%", ICE, 9, True, width=5)
            lab.pack(side="right")

            def moved(*_, k=key, v=value, w=lab):
                self.cfg[k] = percent(v.get())
                w.configure(text=str(self.cfg[k]) + "%")

            value.trace_add("write", moved)
            tk.Scale(
                line,
                from_=50,
                to=200,
                resolution=5,
                variable=value,
                orient="horizontal",
                showvalue=False,
                highlightthickness=0,
                bg=ICE,
                fg=FG,
                troughcolor=SOFT,
                activebackground="#a1fff2",
                sliderlength=p(17),
                width=p(14),
                bd=0,
            ).pack(side="left", fill="x", expand=True, padx=p(4))
        for key, label in (
            ("wave_radar", "来向雷达 · 出兵前最后 15 秒显示"),
            ("train_alerts", "湮灭快车 · 列车、双车与奖励车提醒"),
        ):
            flag = self.preferences[key] = tk.BooleanVar(value=self.cfg.get(key, True))
            tk.Checkbutton(
                body, text=label, variable=flag, bg=BG, fg=ICE, selectcolor=SOFT,
                activebackground=BG, activeforeground=ICE, highlightthickness=0,
                font=(FONT, 9), command=self.apply_prefs,
            ).pack(anchor="w", pady=p(1))
        var = self.preferences["persistent_bubble"] = tk.BooleanVar(
            value=self.cfg.get("persistent_bubble", True)
        )
        medals = self.preferences["artanis_medals"] = tk.BooleanVar(
            value=self.cfg.get("artanis_medals", True)
        )
        tk.Checkbutton(
            body, text="阿塔尼斯 · 功勋四连与战损彩蛋", variable=medals,
            bg=BG, fg=ICE, selectcolor=SOFT, activebackground=BG,
            activeforeground=ICE, highlightthickness=0, font=(FONT, 9),
            command=self.apply_prefs,
        ).pack(anchor="w", pady=p(2))
        tk.Checkbutton(
            body,
            text="常驻下波方位，接敌时显示战术",
            variable=var,
            bg=BG,
            fg=ICE,
            selectcolor=SOFT,
            activebackground=BG,
            activeforeground=ICE,
            highlightthickness=0,
            font=(FONT, 9),
            command=self.apply_prefs,
        ).pack(anchor="w", pady=p(6))
        self._txt(
            body,
            "悬停仪表看血盾。接敌后中键点挂件可收起本波战术。关闭常驻后仍保留紧急提醒。",
            DIM,
            9,
            wraplength=p(346),
        ).pack(anchor="w")
        self._btn(body, "全部还原 100%", self.reset_zoom, SOFT, FG, pady=p(5)).pack(
            fill="x", pady=p(10)
        )

    def reset_zoom(self, event=None):
        for v in self.zoom_vars.values():
            v.set(100)
        self.resize_pet()
        return "break"

    def wheel_zoom(self, event):
        if not self.collapsed or self.locked:
            return
        v = self.zoom_vars["pet_zoom"]
        v.set(percent(v.get() + (10 if event.delta > 0 else -10)))
        self.resize_pet()
        return "break"

    def resize_pet(self):
        if self.collapsed:
            self._anchor = self.root.winfo_x() + self.root.winfo_width()
            self._clear_hover()
            self._pet_signature = None
            self.update_pet()
            self._fit_height()
            self._anchor = None
