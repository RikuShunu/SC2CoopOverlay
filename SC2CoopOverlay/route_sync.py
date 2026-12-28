"""对局内的分支复核。仅接收各地图已完成结构和取值核验的证据。"""

from dataclasses import dataclass


@dataclass
class Selection:
    key: object = None
    t: float = -1
    candidate: object = None

    def accept(self, key, t):
        """首次完整证据即采用。冲突先收起有争议的预报，再用下一帧复核。"""
        if key is None or not t > self.t:
            return False
        gap, self.t = t - self.t, t
        if self.key is not None and self.key != key:
            if self.candidate != key or gap > 65:
                self.candidate = key
                return False
        self.key, self.candidate = key, None
        return True
