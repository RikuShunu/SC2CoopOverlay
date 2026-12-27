"""战后双人复盘。Tk 原生窗口，不启动浏览器，不访问网络。"""

import tkinter as tk
from datetime import datetime, timezone
from functools import lru_cache

import act_graph
from act_burst import peak_index
from act_model import (DEMO, ECONOMY, HISTORY, LIVE, NOTICE, OVERVIEW, RATIO, REPLAY,
                       SNAPSHOT_ROWS, STOPS, fmt_time, medians)
from act_strip import ALLY, GOLD, SELF, crown
import desktop

W, H = 820, 698
BG, PANEL, EDGE = "#0b1524", "#132338", "#24394d"
WHITE, DIM, MINT = "#eef6ff", "#a2b7ce", "#71e4d4"
FONT = "Microsoft YaHei UI"


class ReviewWindow:
    def __init__(self, app, review, navigate, save, closed):
        self.app, self.navigate, self.save, self.closed = app, navigate, save, closed
        top = self.top = tk.Toplevel(app.root)
        top.withdraw()
        top.title("SC2 合作助手  ·  ACT 复盘")
        top.resizable(False, False)
        top.configure(bg=BG)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda _: self.close())
        top.bind("<Left>", lambda e: self._arrow(e, -1))
        top.bind("<Right>", lambda e: self._arrow(e, 1))
        self.k = min(app.scale, (top.winfo_screenwidth()-42)/W, (top.winfo_screenheight()-104)/H)
        self.c = tk.Canvas(top, width=self.px(W), height=self.px(H), bg=BG,
                           borderwidth=0, highlightthickness=0)
        self.c.pack()
        self.c.bind("<Button-1>", self._press)
        self.c.bind("<B1-Motion>", self._motion)
        self.c.bind("<Motion>", self._move)
        self.c.bind("<ButtonRelease-1>", lambda _: setattr(self, "drag", False))
        self.c.bind("<MouseWheel>", lambda e: self.seek_index(self.index+(1 if e.delta>0 else -1)))
        self.input = tk.Entry(self.c, font=(FONT, -self.px(13)), bd=0, bg="#1a3047", fg=WHITE,
                              insertbackground=MINT, relief="flat", selectbackground="#38638d")
        self.input.bind("<Return>", lambda _: self._save_note())
        self.section = self.sub = 0
        self.selected = [0, 0]
        self.drag = False
        self.areas = []
        self.pics = {}
        self.load(review)
        w, h = self.px(W), self.px(H)
        center = (top.winfo_screenwidth() - w)//2, (top.winfo_screenheight() - h)//2 - 18
        x, y = desktop.fit(*center, w+10, h+42)
        top.geometry(f"{w}x{h}+{x}+{y}")
        top.deiconify()
        top.lift()
        top.attributes("-topmost", True)
        self.lower_id = top.after(250, self._lower)

    def _lower(self):
        self.lower_id = None
        if self.top.winfo_exists():
            self.top.attributes("-topmost", False)

    def close(self):
        if self.lower_id:
            self.top.after_cancel(self.lower_id)
            self.lower_id = None
        self.pics.clear()
        self._baseline.cache_clear()
        self.top.destroy()
        self.closed()

    def load(self, review, preserve=False):
        was_end = not preserve or self.index == len(self.match.points)-1
        sec = None if not preserve else self.sec
        keep_edit = preserve and self.match.key and self.match.key == review.current.key
        self.review, self.match = review, review.current
        self.rows = SNAPSHOT_ROWS if self.match.source == LIVE else OVERVIEW
        if self.selected[0] >= len(self.rows):
            self.selected[0] = 0
        self.peak_indices = tuple(peak_index(self.match.points, i) for i in (0,1))
        self.index = len(self.match.points)-1 if was_end else act_graph.closest(self.match.points, sec)
        self.saved = ""
        if not keep_edit:
            self.input.delete(0, "end")
            self.input.insert(0, review.note)
        self._baseline.cache_clear()
        self.pics.clear()
        self.redraw()

    @property
    def sec(self):
        return self.match.points[self.index].t

    def _arrow(self, e, delta):
        if e.widget is not self.input:
            self.seek_index(self.index+delta)

    def seek_index(self, index):
        v = max(0, min(len(self.match.points)-1, index))
        if v != self.index:
            self.index = v
            self.redraw()

    def _jump(self, x):
        ratio = (x-act_graph.LEFT)/(act_graph.RIGHT-act_graph.LEFT)
        self.seek_index(act_graph.closest(self.match.points, ratio*self.match.end))

    def _hit(self, x, y):
        for l, t, r, b, cb in self.areas:
            if l <= x <= r and t <= y <= b:
                return cb

    def _scrub(self, x, y):
        return 48 <= x <= 810 and (564 <= y <= 623 or (not self.section and 450 <= y <= 564))

    def _press(self, e):
        self.c.focus_set()
        x, y = e.x/self.k, e.y/self.k
        self.drag = self._scrub(x, y)
        if self.drag:
            self._jump(x)
        elif cb := self._hit(x, y):
            cb()

    def _move(self, e):
        x, y = e.x/self.k, e.y/self.k
        self.c.configure(cursor="sb_h_double_arrow" if self._scrub(x, y) else (
            "hand2" if self._hit(x, y) else ""))

    def _motion(self, e):
        if self.drag:
            self._jump(e.x/self.k)

    def _save_note(self):
        note = self.save(self.match, self.input.get())
        if note is None:
            self.saved = "保存失败"
        else:
            self.input.delete(0, "end")
            self.input.insert(0, note)
            self.saved = "已保存" if note else "已清空"
        self.redraw()

    def px(self, x):
        return round(x*self.k)

    def text(self, x, y, text, color=WHITE, size=14, bold=False, anchor="center", digit=False):
        self.c.create_text(self.px(x), self.px(y), text=text, anchor=anchor,
                           fill=color, font=("Consolas" if digit else FONT, -self.px(size),
                                             "bold" if bold else "normal"))

    def rect(self, l, t, r, b, color):
        self.c.create_rectangle(*map(self.px, (l,t,r,b)), width=0, fill=color)

    def dot(self, x, y, r, color, edge):
        self.c.create_oval(*map(self.px, (x-r, y-r, x+r, y+r)), fill=color, outline=edge)

    def line(self, *points, color=EDGE, width=1, dash=None):
        self.c.create_line(*map(self.px, points), fill=color, width=max(1,self.px(width)), dash=dash)

    def button(self, l, t, r, b, name, cb, active=False):
        color = MINT if active else ("#d5e2f1" if cb else "#61778f")
        self.rect(l,t,r,b,"#1c3a47" if active else "#172a40")
        self.text((l+r)/2,(t+b)/2,name,color,13,active)
        if active:
            self.line(l,t,l,b,color=MINT,width=2)
        if cb:
            self.areas.append((l,t,r,b,cb))

    def _tab(self, section, sub=None):
        self.section = section
        if sub is not None:
            self.sub = sub
        self.redraw()

    def _select(self, index):
        self.selected[self.sub] = index
        self.redraw()

    def metric(self):
        return (ECONOMY if self.sub else self.rows)[self.selected[self.sub]]

    def who(self, i):
        cid, p = self.match.players[i]
        return self.app.data.commander_by_id[cid]["zh"], ("P"+str(p) if p is not None else "威望待核")

    def portrait(self, i, x, y, height):
        from ui import PORTRAITS
        cid, prestige = self.match.players[i]
        # 立绘按挂件边长等比绘制，实际高度可以超过边长。按可见栏高排版两侧头像。
        # 长发、兜帽和高马尾会把眼睛压到立绘中段，留出下颌和肩部的位置。
        scale = 1.24 if cid in ("Dehaka", "Abathur") else (
            1.31 if cid in ("Fenix", "Zagara", "Kerrigan", "Vorazun") else 1.45)
        side = round(height * scale)
        key = cid, prestige, height
        if key not in self.pics:
            art = PORTRAITS[cid]
            extra = {"han": True} if cid == "Horner" and prestige in (1,3) else {}
            self.pics[key] = art(self.c, "normal", self.px(side), **extra)
        self.c.create_image(self.px(x), self.px(y), image=self.pics[key], anchor="n")

    def _top(self):
        self.rect(0,0,W,46,PANEL)
        self.rect(18,15,21,31,MINT)
        self.text(31,23,self.match.title,WHITE,17,True,"w")
        stamp = fmt_time(self.match.end)
        if self.match.when:
            try:
                when = (self.match.when - 116444736000000000)/10_000_000
                stamp += "    " + datetime.fromtimestamp(when, timezone.utc).astimezone().strftime("%m/%d %H:%M")
            except (ValueError, OSError, OverflowError):
                pass
        self.text(152,23,stamp,DIM,13,anchor="w",digit=True)
        if self.match.source == REPLAY:
            for j,(name,key) in enumerate((("上一局",self.review.older),("下一局",self.review.newer))):
                x = 350 + j*76
                self.button(x,9,x+68,37,name,(lambda key=key:self.navigate(key)) if key else None)
        for i,name in enumerate(("本局复盘","历史数据")):
            x = 575 + 113*i
            if i == self.section:
                self.rect(x,0,x+113,46,BG)
                self.line(x+22,44,x+91,44,color=MINT,width=2)
            self.text(x+57,23,name,WHITE if i==self.section else DIM,15,i==self.section)
            self.areas.append((x,0,x+113,46,lambda i=i:self._tab(i)))

    def _duo(self):
        self.rect(0,46,410,150,"#231f2b")
        self.rect(410,46,W,150,"#102838")
        for i in range(28):
            x = i*30
            self.line(x,149,x+45,46,color="#2b2735" if x < 410 else "#163041")
        self.c.create_polygon(*map(self.px,(283,46,538,46,483,150,338,150)),fill="#0f192b")
        self.portrait(0,76,48,102)
        self.portrait(1,742,48,102)
        for i,color in enumerate((SELF,ALLY)):
            name, p = self.who(i)
            x, anchor = (154,"w") if not i else (648,"e")
            self.text(x,89,name,color,23,True,anchor)
            self.text(x,120,("本人   ·   " if not i else "队友   ·   ")+p,WHITE,13,True,anchor)
        self.text(410,88,fmt_time(self.sec),WHITE,32,True,digit=True)
        self.text(410,119,"回看时刻",DIM,12)
        # 挡住人物下身，让头像沿用挂件原图比例。
        self.rect(0,150,W,H,BG)
        self.rect(0,150,W,192,PANEL)
        for i,label in enumerate(("总览","经济")):
            self.button(16+78*i,156,84+78*i,185,label,lambda i=i:self._tab(0,i),self.sub==i)
        current = self.match.points[self.index].pair
        label = self.match.source
        if any(s.uncertain for s in current):
            label += "  ·  部分来源待核，交换比不排名"
        elif self.match.source == LIVE:
            label += "  ·  未用录像校正"
        self.text(794,170,label,GOLD if any(s.uncertain for s in current) else DIM,13,anchor="e")

    def _compare(self):
        pair = self.match.points[self.index].pair
        rows = ECONOMY if self.sub else self.rows
        h = 204/len(rows)
        for j,row in enumerate(rows):
            top = 192+j*h
            y = top + h/2 - 17
            selected = row == self.metric()
            self.rect(0,top,W,top+h,"#1a334b" if selected else (BG if j%2 else "#101d30"))
            if selected:
                self.rect(0,top,3,top+h,MINT)
            self.areas.append((0,top,W,top+h,lambda j=j:self._select(j)))
            values = tuple(map(row.get,pair))
            name = row.label
            if self.match.source == LIVE and not self.sub:
                name = {"loss":"估算战损","buildings":"建筑估值","ratio":"估算交换比"}.get(row.key,name)
            self.text(410,y+17,name,WHITE if selected else "#c1d1e2",14,selected)
            leader = row.lead(pair)
            labels = []
            edge = 101
            for i,s in enumerate(pair):
                v = values[i]
                text = row.show(v)
                if row == RATIO and s.loss == 0 and s.killed and not s.uncertain:
                    text = "无战损"
                if s.uncertain and v and row.key in ("loss","ratio","units"):
                    text = "~" + text
                if s.uncertain and not v and row.key in ("loss","units") and s.replacement is not None:
                    text = "—"
                labels.append(text)
                # 长数字向内借用条形图的空间，双方条长按同一尺度缩短。
                if len(text) > 7:
                    face = ("Consolas", -self.px(15), "bold")
                    width = self.c.tk.call("font", "measure", face, text)
                    edge = max(edge, 33 + round(width/self.k))
            for i,color in enumerate((SELF,ALLY)):
                v, text = values[i], labels[i]
                self.text(edge if not i else W-edge,y+17,text,WHITE,15,True,"e" if not i else "w",
                          text != "无战损")
                if i == leader:
                    x = 19 if not i else 801
                    self.c.create_polygon(*map(self.px,crown(x,y+17,1.04)),fill=GOLD)
                    self.line(x-5,y+23,x+5,y+23,color=GOLD,width=1.5)
                left, right = (edge+14,339) if not i else (481,W-edge-14)
                self.rect(left,y+14,right,y+20,"#2b3544" if not i else "#203a4c")
                if v and None not in values and sum(values)>0:
                    w = max(2,(right-left)*v/sum(values))
                    x = left if i else right-w
                    self.rect(x,y+14,x+w,y+20,color)
        self.line(0,396,W,396)
        row = self.metric()
        self.text(23,416,row.label+"趋势",WHITE,15,True,"w")
        self.text(794,416,"点击指标切换曲线",DIM,12,anchor="e")
        hint = row.hint
        if row == STOPS and pair[0].stops is None:
            hint = "当前时刻还没有能确认归属的完整波次。无法区分击杀来源时留空。"
        elif row == STOPS and self.match.awards:
            complete = [e for e in self.match.awards if e[1] < self.sec]
            if complete:
                at, _, a, b = complete[-1]
                hint = f"最近确认的红点 {fmt_time(at)}   本人 {a:,}  /  队友 {b:,}   ·   按波内歼敌价值，未确认的波次不计"
        if row.key in ("units","loss","ratio","buildings") and self.match.source == LIVE:
            hint = "局内只能估算。建筑计分可能缺项，免费兵或召唤可能混入战损。匹配录像后再核对来源。"
        elif row.key in ("units","loss"):
            hint = self._breakdown(pair)
        self.text(23,438,hint,DIM,12,anchor="w")
        act_graph.step(self,row,self.index)

    def _breakdown(self, pair):
        parts = []
        for (cid,_), s, label in zip(self.match.players, pair, ("本人","队友")):
            suffix = ""
            if s.units is None or (s.uncertain and not s.units and s.replacement is not None):
                detail = "部队待核"
            elif cid == "Tychus":
                detail = f"英雄阵亡装备 {s.units:,}"
            elif cid == "Stukov":
                detail = f"常驻兵 {s.units:,} · 人海及弹药不计"
            else:
                detail = f"部队 {s.units:,}"
                if s.free:
                    suffix = f"（已抵扣 {s.free:,}）"
            building = "待核" if s.buildings is None else f"{s.buildings:,}"
            parts.append(f"{label}  {detail} + 建筑 {building}{suffix}")
        return "      /      ".join(parts)

    @lru_cache(maxsize=24)
    def _baseline(self, index):
        sec = self.match.points[index].t
        return (medians(self.review.mine,sec,0), medians(self.review.allies,sec,1))

    def _history(self):
        v = self.review
        self.rect(0,46,W,128,"#112236")
        self.portrait(0,63,48,80)
        name, prestige = self.who(0)
        self.text(130,72,f"{name}   {prestige}   ·   全地图",SELF,19,True,"w")
        info = (f"历史本人 {len(v.mine)} 局    匹配队友 {len(v.allies)} 局 / {v.peers} 人"
                if self.match.source != LIVE else "当前仅有快照，启用录像并匹配后才能核对历史")
        if self.match.source == DEMO:
            info += "    ·    演示数据"
        self.text(130,102,info,DIM,13,anchor="w")
        self.text(791,86,fmt_time(self.sec),WHITE,28,True,"e",True)
        self.rect(0,128,W,565,BG)
        self.rect(0,128,W,162,"#192c42")
        for x,txt,col in ((26,"对比项目",DIM),(286,"本局本人",SELF),(487,"本人中位",WHITE),(699,"匹配队友中位",ALLY)):
            self.text(x,145,txt,col,14,True,"w" if x==26 else "center")
        base = self._baseline(self.index)
        current = self.match.points[self.index].pair[0]
        h = 300 / len(HISTORY)
        for j,row in enumerate(HISTORY):
            y = 162+j*h
            if not j%2:
                self.rect(0,y,W,y+h,"#111f32")
            y += h/2
            name = row.label
            value = row.show(row.get(current))
            if self.match.source == LIVE:
                name = {"loss":"估算战损","ratio":"估算交换比","buildings":"建筑估值"}.get(row.key,name)
            if row.key == "units":
                cid = self.match.players[0][0]
                name = {"Tychus":"其中阵亡装备","Stukov":"其中常驻部队"}.get(cid,name)
            if current.uncertain and row.key in ("loss","ratio","units") and row.get(current):
                value = "~"+value
            if current.uncertain and row.key in ("loss","units") and not row.get(current) and current.replacement is not None:
                value = "—"
            self.text(26,y,name,"#d2e0ed",13,anchor="w")
            self.text(286,y,value,SELF,15,True,digit=True)
            for col,values in enumerate(base):
                x = 487+212*col
                val,n = values[row.key]
                self.text(x-16,y,row.show(val),(ALLY if col else WHITE) if n else DIM,14,
                          True,digit=True)
                self.text(x+61,y,f"{n} 局",DIM,11)
        self.rect(15,471,805,559,PANEL)
        peer, p = self.who(1)
        if self.match.source == REPLAY:
            self.text(29,490,f"本局队友   {peer} {p}    ·    本地第 {v.meetings} 次相遇",WHITE,13,True,"w")
            self.text(790,490,self.saved or "仅保存在本机 · 最多 80 字",MINT,12,anchor="e")
            self.text(29,529,"备注",DIM,13,anchor="w")
            self.input.place(x=self.px(75),y=self.px(514),width=self.px(600),height=self.px(30))
            self.button(687,514,790,544,"保存备注",self._save_note,True)
        else:
            self.text(30,498,"队友备注只绑定已核实的本地录像。",WHITE,14,True,"w")
            self.text(30,532,"演示和未配对的快照不会写入历史。",DIM,13,anchor="w")

    def redraw(self):
        self.c.delete("all")
        self.areas.clear()
        if not self.section or self.match.source != REPLAY:
            self.input.place_forget()
        self._top()
        if self.section:
            self._history()
        else:
            self._duo()
            self._compare()
        act_graph.timeline(self)
        self.rect(0,670,W,H,PANEL)
        self.text(19,684,NOTICE,DIM,12,anchor="w")
        self.text(797,684,"左 / 右方向键切换采样点   ·   Esc 关闭",DIM,12,anchor="e")
