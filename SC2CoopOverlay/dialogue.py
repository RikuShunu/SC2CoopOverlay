"""挂件文案。触发条件由业务层提供，角色台词只占第二行，绝不改写波次。"""

from dataclasses import dataclass
from math import ceil

import balance
from battle import LOSS_SUPPLY

LOSS_TITLE = f"战损 · 减员≥{LOSS_SUPPLY}人口"


@dataclass(frozen=True)
class Lines:
    soon: str
    idle: str
    loss: str


LINES = {
    "Raynor": Lines(
        "伙计们，新货快到了。", "斯旺，又去喝酒了？", "点名。咱们回去接人。"
    ),
    "Kerrigan": Lines(
        "我听见虫群在蜕变。", "还要我亲自孵化吗？", "埃蒙，这笔账记下了。"
    ),
    "Artanis": Lines(
        "达拉姆将更加强大。", "凯拉克斯，进展如何？", "我要为我的护盾提供战士"
    ),
    "Swann": Lines("嘿，猜猜我又装了啥？", "伙计，扳手都锈了。", "得重造半支舰队了。"),
    "Zagara": Lines("虫群，准备破茧！", "阿巴瑟！还没好吗？", "给我更多幼虫！"),
    "Vorazun": Lines("利刃即将出鞘。", "我停的是时间，懂吗？", "海盗船又打延长战？"),
    "Karax": Lines("再拧半圈……就好了。", "我没睡。你看我眼睛。", "这下得坐起来了。"),
    "Abathur": Lines("序列稳定。即将完成。", "宿主，效率低下。", "样本损失……没什么。"),
    "Alarak": Lines("你总算有点用处了。", "你在研究我的耐心？", "惨重？我可毫发无伤。"),
    "Nova": Lines("新装备即将交付。", "我以为她点了。", "刚才那段，删掉。"),
    "Stukov": Lines("新装备就快送到了，同志。", "很好。只有我抵达了前线。", "同志，死并非终点。"),
    "Fenix": Lines(
        "我的利刃已迫不及待！", "相位技师，可还在线？", "换一副躯壳，再战！"
    ),
    "Dehaka": Lines("快了。新的精华。", "不进化，就会被吃掉。", "弱者倒下。精华留下。"),
    "Horner": Lines("米拉，你的货快到了。", "上次我赢了，就结婚了。", "往好处想，我们回了点本。"),
    "Tychus": Lines("水压上来了，伙计！", "喂，谁把水给我停了？", "这回真得捞人了。"),
    "Zeratul": Lines("预言即将应验。", "迷雾遮住了前路吗？", "虚空铭记他们的名字。"),
    "Stetmann": Lines("盖瑞，快记下来！笔呢？", "我充满了！它怎么没动？", "盖瑞，你备份了吧？对吧？"),
    "Mengsk": Lines("让前线的将士们先用。", "谁批准他们休息的？", "把这段剪掉。"),
}
SHORTAGE = "看来，得挑个贵点的了。"
FENIX_RESERVE = "给勇士备好下一副躯壳！"
SUNGLASSES = "大主教，把你那艘船的灯关了。"


def alert(cid, kind, *, label="", seconds=0, missing=0, prestige=0):
    """事实和对白一起生成。红点没有此入口。"""
    lines = LINES[cid]
    if cid == "Horner" and prestige == 1:
        lines = Lines("马特，准备验货！", "亲爱的，再来一局？", lines.loss)
    if kind == "soon":
        return "gold", f"{label}快升好了 · {max(1, ceil(seconds))}秒", lines.soon
    if kind == "idle":
        return "gold", f"{label}空转满 {balance.IDLE_SECONDS} 秒", lines.idle
    if kind == "loss":
        return "gold", LOSS_TITLE, lines.loss
    if kind == "short" and cid == "Alarak" and missing > 0:
        return "gold", f"本轮死徒不足 · 缺{missing}名", SHORTAGE
    raise ValueError((cid, kind))
