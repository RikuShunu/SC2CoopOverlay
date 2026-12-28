"""从本局两名进攻 AI 的合作升级缓存交叉确认难度。只提供双人档位。"""
from dataclasses import dataclass
from hashlib import sha256
from struct import unpack_from

from route_script import game_time_matches, locate


# LibCOMI 的缓存按槽位存放，含初始化标记、难度、升级数和两个 101 项数组。
_ROW = 9 + 2 * 101 * 4
# StarCoop CoopAIUpgrade 的 74 项 TimePerDifficult 按脚本的一基下标和
# 4096 定点数计算摘要。版本、顺序或档位不符时，不根据单个难度值改表。
_PROFILES = {
    1: "aa975877a34d87a8a3b6cdbce21e11a191cdde0d87e2daa106280ae890743339",
    2: "4b3935182f97ff15dbca94a3070cfc344ba689f01d3d1c7c5e8149c0886878bd",
    3: "4b0a89c3d47a4508b6a4c2176bc0d48aa4225f07f704dddfd320f71c578ccd44",
    4: "f8b9e5df6e24abb4d4a132ea980cdf004913fd103e8465b6e27a3993b87bf928",
}


@dataclass(frozen=True)
class Sample:
    t: float
    pair: tuple[int, int]


def _level(blob, pos):
    ready, level, count = unpack_from("<BII", blob, pos)
    if ready != 1 or level not in _PROFILES or count != 74:
        return
    refs = unpack_from("<101I", blob, pos + 9)
    if refs[0] or any(refs[75:]) or not all(refs[1:75]) or len(set(refs[1:75])) != 74:
        return
    # 第零项和未占用的尾部必须为空。
    if any(blob[pos + 413:pos + 417]) or any(blob[pos + 713:pos + _ROW]):
        return
    if sha256(blob[pos + 417:pos + 713]).hexdigest() == _PROFILES[level]:
        return level


def sample(blob, t):
    """在线双人任务中，玩家 1、2 的难度分别取自进攻 AI 槽 3、4。"""
    if not isinstance(blob, (bytes, bytearray)) or not game_time_matches(blob, t):
        return
    section = locate(blob, b"gt_Init01LoadData_Func")
    if not section:
        return
    offset = section.offset(b"libCOMI_gv_cM_CoopAI_CachedUpgradeData")
    if (not offset or section.offset(b"libCOMI_gv_cM_CoopAI_Players") != offset - 4
            or section.offset(b"libCOMI_gv_cM_CoopAIPlayer_AttackGroup") != offset + 9 * _ROW):
        return
    pos = section.start + offset
    for i in range(3):
        if unpack_from("<BII", blob, pos + i * _ROW) != (0, 6, 0):
            return
    first, second = (_level(blob, pos + i * _ROW) for i in (3, 4))
    if first and second:
        return Sample(t, (first, second))


@dataclass
class Tracker:
    """每局新建。两次独立采样才确认，缺帧保留，可信的新冲突撤销确认。"""
    last: Sample | None = None
    pair: tuple[int, int] | None = None

    def observe(self, s):
        prev = self.last
        if (not isinstance(s, Sample) or type(s.t) not in (int, float)
                or not 0 < s.t < 86400 or s.t * 16 % 1
                or not isinstance(s.pair, tuple) or len(s.pair) != 2
                or any(type(x) is not int or x not in _PROFILES for x in s.pair)
                or (prev and s.t <= prev.t)):
            return self.pair
        self.last = s
        if self.pair != s.pair:
            self.pair = None
        if prev and prev.pair == s.pair and s.t - prev.t <= 65:
            self.pair = s.pair
        return self.pair
