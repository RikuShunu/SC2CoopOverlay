"""玩家可调的时间放在这里。统一使用游戏内秒数。"""

GUIDANCE_LIMIT = 40  # 无可靠清场证据时，限制本波战术占用时间
WAVE_LEAD = 15  # 只决定首次启动的默认值，之后用设置页保存的值
FINISH_LEAD = 5  # 预计研究结束前的预告
IDLE_SECONDS = 60  # 预计结束后未续升的等待时间
ARMY_GATE = 20  # 必须严格大于，不含等于
NORMAL_TIME = (160, 190, 220)
TYCHUS_TIME = (120, 140, 160, 180, 200)
TIME_STOP_FIRST = 240
TIME_STOP_CD = 240
NUKE_FIRST = 600
NUKE_CD = 420
SUPPLICANT_RESERVE = 4  # 建议起点，可在战术页覆盖
