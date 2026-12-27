"""完整面板的战网参数行。只有玩家点过添加才会等待客户端退出。"""

import tkinter as tk

import battle_net

# 按钮文案、辅助说明。无风险的正常状态不额外占一行。
LABELS = {
    "add": ("一键添加", ""),
    "ready": ("✓ 已配置", ""),
    "saved": ("✓ 已添加", "已备份，重启游戏后生效。"),
    "waiting": ("取消等待", "请从托盘退出战网，退出后自动添加。"),
    "conflict": ("重新检查", "已有其他端口或参数冲突，保留原设置。"),
    "missing": ("重新检查", "请先在战网启动一次星际Ⅱ，再检查。"),
    "invalid": ("重新检查", "配置格式异常，请在战网手动核对。"),
    "busy": ("重新检查", "文件被占用或没有权限，请退出战网后重试。"),
    "changed": ("重新检查", "配置刚被修改，本次未写入。"),
    "verify": ("重新检查", "写入后配置有变化，请核对战网设置。"),
}


class LaunchRow:
    def __init__(self, app, parent, panel, accent, muted, gold, font):
        self.app = app
        self.accent, self.muted, self.gold = accent, muted, gold
        self.current = None
        self.job = None
        p = app.px
        self.box = app._frame(parent, panel)
        line = app._frame(self.box, panel)
        line.pack(fill="x")
        self.selector = tk.Menubutton(
            line,
            bg=panel,
            fg=muted,
            font=(font, 8),
            bd=0,
            padx=0,
            pady=0,
            activebackground="#263e55",
            activeforeground=accent,
            disabledforeground=muted,
            takefocus=True,
        )
        self.menu = tk.Menu(self.selector, tearoff=False)
        self.selector.configure(menu=self.menu)
        self.selector.pack(side="left")
        app._label(
            line, battle_net.ARGUMENT, fg="#eef6ff", bg=panel, font=("Consolas", 9)
        ).pack(side="left", padx=p(6))
        self.button = app._btn(
            line, "一键添加", self.click, font=(font, 8, "bold"), padx=p(6), pady=p(3)
        )
        self.button.pack(side="right")
        self.note = app._txt(self.box, "", gold, 8, wraplength=p(224))

    def show(self, visible):
        if visible == bool(self.box.winfo_manager()):
            return
        if not visible:
            self.cancel()
            self.box.pack_forget()
        else:
            self.box.pack(fill="x", pady=(self.app.px(3), 0))
            self._display(battle_net.check(self.current.region if self.current else ""))

    def _display(self, result):
        self.current = result
        name = battle_net.REGIONS.get(result.region, "战网")
        switch = bool(
            result.choices
            and (len(result.choices) > 1 or result.region not in result.choices)
        )
        self.menu.delete(0, "end")
        for key in result.choices:
            self.menu.add_command(
                label=battle_net.REGIONS[key],
                command=lambda k=key: self._display(battle_net.check(k)),
            )
        self.selector.configure(
            text=name + (" ▾" if switch else ""),
            cursor="hand2" if switch else "",
            state="normal" if switch and result.state != "waiting" else "disabled",
        )
        label, note = LABELS[result.state]
        good = result.state in ("ready", "saved", "add")
        self.button.configure(
            text=label,
            fg=self.accent if good else self.gold,
            bg="#193942" if good else "#3a3025",
        )
        if note:
            self.note.configure(text=note, fg=self.muted if good else self.gold)
            self.note.pack(anchor="w", pady=(self.app.px(3), 0))
        else:
            self.note.pack_forget()
        self.app.root.after_idle(self.app._fit_height)

    def cancel(self, *, refresh=False):
        if self.job is not None:
            self.app.root.after_cancel(self.job)
            self.job = None
            if refresh:
                self._display(battle_net.check(self.current.region))

    def click(self):
        if (
            self.app.in_game
            or self.app.demo
            or self.app.collapsed
            or self.app._closing
            or self.app.locked
        ):
            return
        # 已配置、冲突、取消等待等按钮只做检查，不会悄悄变成添加操作。
        apply = self.current.state == "add" and not self.app.args.test
        self.cancel()
        result = battle_net.check(self.current.region, apply=apply)
        self._display(result)
        if result.state == "waiting":
            self.job = self.app.root.after(1500, self._wait)

    def _wait(self):
        self.job = None
        if self.app._closing or self.current.state != "waiting" or self.app.args.test:
            return
        if self.app.in_game or self.app.demo or self.app.collapsed or self.app.locked:
            self._display(battle_net.check(self.current.region))
            return
        # 保留点击时的区服，但重新读取磁盘上的最新参数。战网退出时可能再次保存。
        result = battle_net.check(self.current.region, apply=True)
        if result.state == "waiting":
            self.job = self.app.root.after(1500, self._wait)
        else:
            self._display(result)
