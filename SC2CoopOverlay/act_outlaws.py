"""泰凯斯战损使用英雄倒下当时已购的个人装备。价格按游戏研究项和当局升级修正。"""

# CommanderTychus / TychusHeroResearch(2)。每行最后一项为终极装备，
# 在游戏数据里并非所有英雄的最后一个按钮都是终极装备。
GEAR = {
    "TychusCoop": ("ACImplosionGrenades", "ACPiercingRounds", "ACRageGrenades", "ACBandofBrothers"),
    "TychusReaper": ("ReaperBombDamage", "ReaperBombStun", "ReaperEvasionBuff", "ReaperBombCharges"),
    "TychusWarhound": ("WarhoundFear", "WarhoundHaywireMissiles", "WarhoundDeathExplosion",
                       "WarhoundTurretUpgrade"),
    "TychusHERC": ("HercGrappleStun", "HercGrappleArmor", "HercRage", "HercCrit"),
    "TychusFirebat": ("FirebatPremiumPetroleum", "FirebatBlueFlameOil",
                      "FirebatIncendiaryPetroleum", "FirebatShield"),
    "TychusMarauder": ("MarauderSuperStim", "MarauderHealingWardBuff",
                       "MarauderHealingWardSpeedBuff", "MarauderAttackSplash"),
    "TychusMedic": ("MedicAdvancedHealingSpray", "MedicDoubleBeam",
                    "MedicSuperHealing", "MedicDefensiveMatrix"),
    "TychusSpectre": ("SpectreSuperUltrasonicPulse", "SpectreExtendedPulseGun",
                      "SpectreVisionSuit", "SpectreBrillianceAura"),
    "TychusGhost": ("GhostDominatingDomination", "GhostDominateBuff",
                    "GhostPsychicSnare", "GhostConcentrationHelmet"),
}
ITEMS = {"Tychus"+suffix: (hero, i == 3) for hero, tree in GEAR.items()
         for i, suffix in enumerate(tree)}
DISCOUNT = "TychusCoopEquipmentCostUpgrade"
LONE = "CommanderPrestigeTychusLoneWolf"
PERK = LONE + "Perk"


def price(ultimate, discount, lone, perk):
    # P2 的 25% 在游戏里分矿、气取整，普通装备加 175 矿和 63 气。
    if ultimate:
        return 1200 + 400
    return 700 + 250 - 200*int(discount) + 238*int(lone) - 50*int(perk)


class Outlaws:
    """只记已完成装备和有归属的英雄阵亡。复活不清装备，未归属的重复阵亡不猜人。"""
    def __init__(self, prestige):
        self.p = prestige
        self.flags = set()
        self.costs = {}
        self.total = self.hires = 0
        self.falls = []
        self.orders = []
        self.unassigned = []
        self.last_tick = None
        self.uncertain = False

    def upgrade(self, key, count, tick=0):
        if key in (DISCOUNT, LONE, PERK):
            if count > 0:
                self.flags.add(key)
            else:
                self.flags.discard(key)
            return
        if count <= 0 or key not in ITEMS or key in self.costs:
            return
        hero, ultimate = ITEMS[key]
        lone = LONE in self.flags
        if ((self.p is not None and (self.p == 2) != lone)
                or (PERK in self.flags and not lone) or (lone and ultimate)):
            self.uncertain = True
            return
        self.costs[key] = price(ultimate, DISCOUNT in self.flags, lone, PERK in self.flags)
        self.orders.append((tick, hero, self.costs[key]))

    def death(self, name, tick=0, tag=None, cause="enemy"):
        if name not in GEAR:
            return
        value = sum(self.costs.get("Tychus"+part, 0) for part in GEAR[name])
        # 天狼星的死亡自爆有时把击杀者记为自己，必须有该英雄的对应装备。
        counted = cause == "enemy" or (cause == "self" and name == "TychusWarhound"
                                      and "TychusWarhoundDeathExplosion" in self.costs)
        if tag is not None:
            self.falls.append((tick, name, tag, counted, value))
        if not counted:
            return
        self.total += value
        if name != "TychusCoop":
            self.hires += 1

    def settle(self, delta, odin, tick=None):
        # 部分复活后的死亡仅有累计变动，缺少单位标签。不能从 1000/200 认出哪位队员。
        m, g = delta[0] - odin*800, delta[1] - odin*200
        if (m, g) != (0, 0):
            if not self.hires or min(m, g) < 0 or g > self.hires*300 or m > self.hires*1500:
                self.uncertain = True
                if (not self.hires and tick is not None and self.last_tick is not None
                        and 0 < tick-self.last_tick <= 10*16 and (m,g) in ((500,100),(1000,200),(1500,300))):
                    self.unassigned.append((self.last_tick,tick))
        self.hires = 0
        self.last_tick = tick
        return self.total, self.uncertain
