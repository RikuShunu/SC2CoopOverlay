"""阿塔尼斯挂件。只读已有的红点、攻防和战损数据，不参与预警或语音调度。"""

from dataclasses import dataclass, replace
from functools import lru_cache
from dial import paint as paint_ring, steps as ring_steps

from PIL import Image, ImageDraw

from engine import DATA
from battle import ARTANIS_LOSS_SECONDS
import bridge
import petview
import dialogue

FRONT = ("手刃", "降服", "重创", "最强")
BACK = ("今天", "谁在", "反抗", "……")
LOSS = dialogue.alert("Artanis", "loss")[1:]
BOAST = ("手刃！黑暗教长！", "降服！泰伦帝国！", "重创！刀锋女王！", "最强！指挥官！")
# 以下是同人对白，不是对战中真的收到的队友消息。
REPLIES = {
    "Zeratul": (0, "泽拉图：我当时在救你。", "埃蒙申请共同署名。"),
    "Mengsk": (1, "蒙斯克：谁签的降书？", "瓦伦里安：那是盟约！"),
    "Kerrigan": (2, "凯瑞甘：谁打的？念。", "混合体：我。"),
    "Fenix": (3, "摩约：侦察机给您备好了。", "您先从船上下来。"),
    "Raynor": (3, "雷诺：行，下一波你上。", "大主教已中断通讯。"),
}
PRESTIGE = {
    0: ("守护之壳，轻拿轻放。", "龙骑士：怎么是瓦楞的？"),
    1: ("龙骑士：我增强了什么？", "凯拉克斯：您的造价。"),
    2: ("部队都折跃过去了，您呢？", "你刚才圈到我了吗？"),
    3: ("炮弹里都装上战士了。", "大主教还是没下船。"),
}


@dataclass(frozen=True)
class Medals:
    light: int = -1  # 气泡配套的短时金边。-1 只展示底牌和队友的常亮标记。
    reverse: bool = False
    line: str = ""
    ally_light: int = -1  # 已确认队友的蓝色长亮标记，独立于对白。


class Ceremony:
    def __init__(self):
        self.ally = ""
        self.start = None
        self.done = set()
        self.current = None
        self.next_at = 0

    @staticmethod
    def oath(t):
        if 0 <= t < 8:
            i = int(t / 2)
            return Medals(i, False, BOAST[i])
        if 8 <= t < 10:
            return Medals(4, False, "凯拉克斯：全票通过。共一票。")
        return Medals()

    def play(self, a, view, safe):
        """只在已进对局的微缩挂件调用。计时用游戏秒，暂停不会跳过对白。"""
        now = a.game_time
        if a.demo:
            t = now - 1378
            if safe and 10 <= t < 10 + ARTANIS_LOSS_SECONDS:
                return Medals(4, True)
            return self.oath(t) if safe else Medals()
        # 当前局、当前地图、本人阿塔尼斯的有效战损才可翻面。预警期不抢占表情或气泡。
        if (
            a._loss.identity == (a.current_map, "Artanis")
            and now < a._loss.until
            and safe
        ):
            return Medals(4, True)
        if not safe or now < 3:
            return Medals()
        if self.start is None:
            if view.seconds is not None and view.seconds <= a.cfg["lead_seconds"] + 10:
                return Medals()
            self.start = now
            self.next_at = now + 25
        if now < self.start + 10:
            return self.oath(now - self.start)
        # 每种插话每局至多一次。队友身份和自己的威望都只认本局读数或本人的手选。
        p = a._current_prestige_index()
        if self.current:
            at, ally, prestige, which, *lines = self.current
            # 识别更正或手选威望后，不能继续接上一位队友或旧威望的下半句。
            if (
                ally in (None, self.ally)
                and prestige in (None, p)
                and 0 <= now - at < len(lines) * 3
            ):
                return Medals(which, False, lines[int((now - at) // 3)])
            self.current = None
        if now < self.next_at or (
            view.seconds is not None and view.seconds <= a.cfg["lead_seconds"] + 10
        ):
            return Medals()
        if self.ally in REPLIES and "ally" not in self.done:
            key, item = "ally", REPLIES[self.ally]
        elif (
            a.track_levels.get("Artanis:shield", 0)
            and "shield" not in self.done
            and "Artanis:shield" not in a._uncertain
        ):
            key, item = "shield", (3, "护盾已经到齐。", "战士呢？")
        elif (
            "prestige" not in self.done
            and (a._manual_prestige or a._auto_prestige)
            and p in PRESTIGE
            and (p != 1 or a._army and a._army.main == "龙骑士")
        ):
            key, item = "prestige", (3, *PRESTIGE[p])
        elif "door" not in self.done and a._army and a._army.main == "龙骑士":
            key, item = (
                "door",
                (
                    3,
                    "大主教亲征，先下了个狂热者。",
                    "舱门又开了。一台龙骑士。",
                    "凯拉克斯：还是刚才那位。",
                ),
            )
        else:
            return Medals()
        self.current = (
            now,
            self.ally if key == "ally" else None,
            p if key == "prestige" else None,
            *item,
        )
        self.done.add(key)
        self.next_at = now + 60
        return Medals(item[0], False, item[1])


def present(a, view, speech, alerts, hover):
    if not a.in_game or not a.cfg.get("artanis_medals", True):
        return None, speech
    if not a.demo and a.cfg["auto_commander"] and not a._manual_identity:
        # 本局核实过的队友不会随一次身份缺失而消失。明确识别成别人时仍收起。
        if a._sync_commander_id != "Artanis" and (
            a._sync_commander_id or not a._hierarch.ally
        ):
            return None, speech
    quiet = not (
        alerts
        or hover
        or view.urgent
        or view.active
        or (view.wave and view.wave.get("window"))
    )
    state = a._hierarch.play(a, view, quiet)
    if quiet and state.reverse:
        a._face = "scout"
        return state, ("medal", *LOSS)
    reply = REPLIES.get(a._hierarch.ally)
    if reply and not state.reverse:
        state = replace(state, ally_light=reply[0])
    if quiet and state.line:
        # 原有方位行留下，出兵时间仍在表盘。关闭常驻的玩家仍能看到短时彩蛋。
        head = speech[1] if speech else "达拉姆大主教"
        return state, ("medal", head, state.line)
    return state, speech


def artwork(canvas, pose, side):
    return bridge.fit_actor(canvas, actor(pose), side, 1.20)


@lru_cache(maxsize=4)
def actor(pose):
    with Image.open(DATA / "crew" / ("artanis-" + pose + ".png")) as f:
        return f.convert("RGBA")


def layout(cfg, dpi, sw, sh, ingame, rows=None):
    z, a, g, b = [petview.percent(cfg.get(key, 100)) / 100 for key in petview.SIZES]
    w = max(114 * a + 196 * max(g, b), 310 * g) + 4
    body = max(140 * a, 52 * b + 84 * g) + 4
    if rows is None:
        rows = 1 + int(cfg.get("artanis_medals", True))
    if not ingame:
        rows = 0
    h = body + rows * 25 * g
    scale = min(z * dpi, (sw - 4) / w, (sh - 40) / h)
    p = lambda n: round(n * scale)
    left = (w - 114 * a - 196 * max(g, b)) / 2
    mid = left + 114 * a + 98 * max(g, b)
    top = (body - 52 * b - 84 * g) / 2
    return petview.Layout(
        p(w),
        p(h),
        p(114 * a),
        p(left + 57 * a),
        p(body / 2),
        p(mid - 98 * g),
        p(top + 52 * b),
        g * scale,
        p(mid - 98 * b),
        p(top),
        b * scale,
        rows=rows,
    )


def rail_origin(L):
    return (L.w / 2 - 153 * L.g, L.h - 25 * L.rows * L.g)


def hit(L, x, y, p):
    x0, y0 = rail_origin(L)
    x = (x - x0) / L.g
    if 0 <= y - y0 < 25 * L.g and 0 <= x < 306:
        if x < 110:
            return -2
        return -4 if p in (2, 3) and x >= 210 else -3
    return None


@lru_cache(maxsize=24)
def art(name):
    with Image.open(DATA / "hierarch" / (name + ".png")) as im:
        return im.convert("RGBA")


def tracks(a, face, pen, xy, cid="Artanis", colors=("#394968", "#07a6cd", "#91f8ff"), *, icons=art):
    """共用进度及缺失标志，按指挥官选择图标。"""
    n = len(a._bars)
    if not n:
        face.alpha_composite(art("crest"), (102 * 5, 14 * 5))
    for i, (tid, lv, cap, progress, late) in enumerate(a._bars):
        cy = 42 + (i - (n - 1) / 2) * 13.3
        icon = {"attack": "ground_attack", "armor": "ground_armor"}.get(tid, tid) if cid == "Alarak" else tid
        face.alpha_composite(icons(icon), (round(93 * 5), round((cy - 6.5) * 5)))
        key = cid + ":" + tid
        for j in range(cap):
            w = 62 / cap
            x = 115 + j * w

            def segment(end, fill):
                pen.polygon(
                    xy(x + 2, cy - 3.5, end + 2, cy - 3.5, end, cy + 3.5, x, cy + 3.5),
                    fill=fill,
                )

            segment(x + w - 3, colors[0])
            f = min(1, max(0, lv - 1 + progress - j))
            if (
                key in a._uncertain
                and a.cfg["auto_upgrades"]
                and a.track_levels.get(key, 0) <= j < lv - 1
            ):
                pen.ellipse(xy(x + 8, cy - 1.7, x + 11.4, cy + 1.7), fill="#ffda6a")
            elif f:
                end = x + (w - 3) * f
                segment(end, "#ed8520" if late else colors[1])
                pen.polygon(
                    xy(x + 2, cy - 3.4, end + 2, cy - 3.4, end + 1, cy, x + 1, cy),
                    fill="#ffe4a2" if late else colors[2],
                )
        if late:
            pen.ellipse(xy(179, cy - 1.8, 182.6, cy + 1.8), fill="#ffb540")


def interface(a, L, speech, eta, view, hidden, state, power):
    c, s = a.pet, L.g
    c._hierarch_images = []

    def put(im, x, y, tag, fixed=None):
        photo = bridge.texture(c, im, round(im.width * s / 5), fixed=fixed, layer=tag)
        c._hierarch_images.append(photo)
        c.create_image(
            L.gx + round(x * s), L.gy + round(y * s), image=photo, anchor="nw", tags=tag
        )

    def text(x, y, msg, color, size, width, tag, font="Microsoft YaHei UI"):
        it = c.create_text(
            L.gx + round(x * s), L.gy + round(y * s), text=msg, fill=color, tags=tag
        )
        for px in range(max(5, round(s * size)), 1, -1):
            c.itemconfigure(it, font=(font, -px, "bold"))
            left, _, right, _ = c.bbox(it)
            if right - left <= width * s:
                break

    mode = "red" if view.urgent else "gold" if view.active else "cyan"
    tint, bright = {
        "red": ("#ff6158", "#ffefda"),
        "gold": ("#ffb750", "#fff0ac"),
        "cyan": ("#40eaff", "#ddfcff"),
    }[mode]
    face = art(mode).copy()
    pen = ImageDraw.Draw(face)

    def xy(*coords):
        return tuple(round(n * 5) for n in coords)

    ticks = ring_steps(view.seconds, view.active)
    for r, width, color in ((29, 3.3, tint), (28.4, 0.85, bright)):
        paint_ring(
            face, xy(46 - r, 42 - r, 46 + r, 42 + r),
            ticks, color, round(width * 5),
        )
    if hidden:
        pen.polygon(xy(36, 55, 46, 50.2, 56, 55, 46, 60), fill="#ffcf67")
        pen.ellipse(xy(42.4, 51.4, 49.6, 58.6), fill="#142036")
        pen.ellipse(xy(44, 53, 48, 57), fill="#fff7da")
    tracks(a, face, pen, xy)
    put(face, 0, 0, "dial")
    text(46, 42, eta, bright, 16.4 if len(eta) <= 5 else 13.7, 50, "time", "Consolas")
    if power:
        x0, y0 = rail_origin(L)
        rx, ry = (x0 - L.gx) / s, (y0 - L.gy) / s
        put(art("energy"), rx, ry, "adun", fixed="energy")
        text(
            rx + 37,
            ry + 12.5,
            "—" if power.energy is None else str(power.energy),
            "#e0feff",
            15,
            32,
            "adun_energy",
            "Consolas",
        )
        text(
            rx + 78.5, ry + 12.5, "+0.28/s", "#85dbef", 12, 52, "adun_rate", "Consolas"
        )
        width = 194 if len(power.skills) == 1 else 96
        for i, skill in enumerate(power.skills):
            xx = rx + 112 + i * 98
            put(art(f"skill-{skill.key}-{width}"), xx, ry, "adun", fixed=f"skill{i}")
            col = {"冷": "#ffe09d", "能": "#7cdfff"}.get(
                skill.reason, "#89ffbd" if skill.seconds == 0 else "#97aabf"
            )
            text(
                xx + (111 if width == 194 else 59.5),
                ry + 12.5,
                skill.compact(),
                col,
                13,
                66,
                "adun_skill",
            )
    if state is not None:
        rev = state.reverse
        # 常驻底牌。气泡让位给预警时，队友标记仍保留。战损翻面暂时遮住正面。
        row = art("back" if rev else "front").copy()
        if 0 <= state.ally_light < 4:
            row.alpha_composite(art("ally"), (5 * (2 + 48 * state.ally_light), 0))
        if 0 <= state.light < 4:
            row.alpha_composite(art("shine"), (5 * (2 + 48 * state.light), 0))
        put(row, rx + 55, ry + 25, "medals")
        for j, label in enumerate(BACK if rev else FRONT):
            ink = (
                "#ffebbc" if rev else "#fff6be" if state.light in (j, 4)
                else "#c6ffff" if state.ally_light == j else "#83a5bd"
            )
            text(
                rx + 55 + 33.4 + j * 48, ry + 37.4, label, ink, 12.5, 28, "inscription"
            )
    if speech and speech[0] == "medal":
        plate = bridge.texture(c, art("ribbon"), round(196 * L.b), fixed="speech")
        c._hierarch_images.append(plate)
        c.create_image(L.bx, L.by, image=plate, anchor="nw", tags="speech")
        for line, dx, dy, width, color, size in (
            (speech[1], 29, 13.8, 154, "#d2f6ff", 13.8),
            (speech[2], 15, 34.4, 169, "#ffe09b", 15),
        ):
            it = c.create_text(
                L.bx + round(dx * L.b),
                L.by + round(dy * L.b),
                text=line,
                fill=color,
                anchor="w",
                tags=("speech", "speech_text"),
            )
            for px in range(max(5, round(size * L.b)), 1, -1):
                c.itemconfigure(it, font=("Microsoft YaHei UI", -px, "bold"))
                left, _, right, _ = c.bbox(it)
                if right - left <= width * L.b:
                    break
    else:
        petview.draw(c, L, speech)
