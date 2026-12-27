"""按已完工实体的阵亡核对建筑损失。名义价值 = 矿物 + 瓦斯，不估算采矿机会成本。"""

# 局内 LostTechnology 混有取消、主动回收和部分临时单位，又漏掉一部分防御塔。
# 战后只数表内真实建筑的死亡；不直接累加该计分，也不靠名称前缀猜类型。
# 价格取合作模式客户端 UnitData。虫族建筑按计分含消耗的工蜂价值。
_PRICES = {
    75: """Refinery RefineryMengsk Assimilator AutomatedAssimilator AutomatedAssimilatorZeratul
           Extractor ExtractorStetmann SIRefinery TechLab BarracksTechLab FactoryTechLab
           StarportTechLab SIBarracksTechLab SIFactoryTechLab SIStarportTechLab SITechLab""",
    100: """KelMorianMissileTurret MissileTurret MissileTurretMengsk SIMissileTurret Bunker
            BunkerDepotMengsk SupplyDepot SupplyDepotLowered Pylon ShieldBattery Reactor
            BarracksReactor FactoryReactor StarportReactor""",
    125: """EngineeringBay SIEngineeringBay TychusEngineeringBay HHMercCompound EvolutionChamber
            EvolutionChamberStetmann SporeCrawler SporeCrawlerUprooted""",
    150: """PhotonCannon TychusSCVAutoTurret KelMorianGrenadeTurret Forge Gateway WarpGate
            CyberneticsCore ZeratulCyberneticsCore ZeratulGateway ZeratulWarpGate Barracks
            BarracksFlying BarracksMengsk BarracksMengskFlying SIBarracks SIBarracksFlying
            TychusGhostAcademy TychusArmory TychusMercCompound SpineCrawler SpineCrawlerUprooted
            HHMercStarportNoArmy HHMercStarportUpgraded PerditionTurret PerditionTurretUnderground""",
    200: """NydusCanal HHBomberPlatform BanelingNest RoachWarren ScourgeNest GhostAcademyNova""",
    225: "BileLauncherZagara",
    250: """ArtilleryMengsk DehakaBarracks DehakaBarracksUprooted Armory SIArmory
            Factory FactoryFlying SIFactory SIFactoryFlying Starport StarportFlying
            SIStarport SIStarportFlying TwilightCouncil SpawningPool SpawningPoolStetmann
            InfestationPit InfestationPitStetmann HydraliskDen HydraliskDenStetmann""",
    300: """ZeratulPhotonCannon DehakaNydusDestroyer FusionCore RoboticsFacility
            RoboticsFacilityWarp ZeratulRoboticsFacility Stargate StargateWarp ZeratulDarkShrine""",
    350: "Hatchery HatcheryStetmann DehakaGlevigStructure TemplarArchive",
    400: """KhaydarinMonolith SIInfestedBunker SIInfestedBunkerUprooted TychusMedivacPlatform
            CommandCenter CommandCenterFlying CommandCenterMengsk CommandCenterMengskFlying
            HHCommandCenter HHCommandCenterFlying SICommandCenter SICommandCenterFlying
            TychusCommandCenter Nexus NydusNetwork RoboticsBay UltraliskCavern""",
    450: "DehakaHatchery DehakaDakrunStructure DehakaMurvarStructure Spire",
    550: "OrbitalCommand OrbitalCommandFlying",
    600: "Lair LairStetmann",
    950: "Hive HiveStetmann",
}
BUILDINGS = {name: value for value, keys in _PRICES.items() for name in keys.split()}
EXCLUDE = frozenset((
    "ZeratulPhotonCannonProjection", "ZeratulKhaydarinMonolithProjection",
    "ZeratulKhaydarinMonolith", "DehakaNydusDestroyerTimedNoFood", "BunkerDepotMengskDrop",
    "TychusWarhoundAutoTurret", "TychusMarauderHealingWard", "AutoTurret", "AutoTurret_BlackOps",
))
BETTY = ("PerditionTurret", "PerditionTurretUnderground")
BETTY_UPGRADE = "SwannKelMorianTurretUpgrades"


def value(cid, prestige, name, root, cheaper=False):
    if name in EXCLUDE or root in EXCLUDE:
        return 0
    if name in BETTY and cid == "Swann" and cheaper:
        return 75
    if name == "HHBomberPlatform" and prestige == 3 and cid == "Horner":
        return 400
    if name in ("SpineCrawler", "SpineCrawlerUprooted") and cid == "Zagara":
        return 125
    return BUILDINGS.get(name, 0)
