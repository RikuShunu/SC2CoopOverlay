# 项目与素材来源

SC2 合作助手是玩家制作的非官方工具，与暴雪娱乐、网易没有隶属或合作关系。《星际争霸 II》、相关名称、角色、游戏标识和设定归原权利人所有。

## 项目沿革

本项目沿用了朋友制作的 SC2CoopOverlay v0.5 的合作任务提醒思路、部分基础数据和录音。当前界面、计时与本地识别逻辑是独立的 Python 实现。感谢原作者、数据整理者和参与测试的玩家。

## 地图与兵种

- 地图波次的时间、方位和地图识别特征参考了 [ylkangpeter/sc2-expo-native](https://github.com/ylkangpeter/sc2-expo-native) 的地图表和识别思路。这里只保留助手需要的事件和匹配条件，未随附该项目的源码和原始地图文件。该来源没有标示开源许可证。
- 编队、指挥官和国服译名参考[星际争霸中文维基](https://starcraft.huijiwiki.com/wiki/合作任务)、[SC2 Co-op](https://starcraft2coop.com/) 和游戏内说明。兵种权重由《星际争霸 II》编辑器中的编队规则整理。候选兵种、出兵概率和实际到场单位有区别。
- 单位数值参考 Aommaster 的 [Starcraft 2 Co-op / Units](https://starcraft2coop.com/units/)，经筛选、中文化和重排，相关整理表沿用 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hans)。血量和护盾估算使用聚合区间，未包含个人对局、录像或玩家标识。

## 图像与声音

指挥官立绘使用 ImageGen 制作。部分动作、表情和笑点参考了游戏及 [CarbotAnimations](https://www.youtube.com/watch?v=LCjOKt1vv6E) 的合作任务动画。挂件、仪表和单位图标参考游戏内造型绘制。游戏客户端和原始贴图不在发行包中。

当前版本包含 87 条离线短音频，沿用原版和朋友 0.8.1 版的录音，新增列车和突变提示使用原版离线晓晓组件生成。原组件相关权利归 ACT.TTS_CN 作者和 Microsoft 等权利人所有。发行包只含播放所需的短音频，不含语音模型、合成器或密钥。

雷达地标采用固定任务目标的相对位置。列车和突变机制对照了游戏事件与 SC2 Co-op 的[湮灭快车](https://starcraft2coop.com/missions/oblivionexpress)、[进攻部署](https://starcraft2coop.com/mutators/aggressive-deployment)和[虚空重生者](https://starcraft2coop.com/mutators/void-reanimators)资料。重生者间隔在实际对局中会变化，自动模式按已观察到的数量变化提醒。

## 战损与技能复核

单位类型、研究项目和计分由本机客户端与游戏录像交叉核实。威望及技能行为对照了[暴雪 5.0 更新说明](https://news.blizzard.com/en-us/article/23482838/starcraft-ii-5-0-patch-notes)及 SC2 Co-op 的[泰凯斯](https://starcraft2coop.com/commanders/tychus)、[斯托科夫](https://starcraft2coop.com/commanders/stukov)、[泽拉图](https://starcraft2coop.com/commanders/zeratul)、[思旺](https://starcraft2coop.com/commanders/swann)与[蒙斯克](https://starcraft2coop.com/commanders/mengsk)资料。ACT 的折算规则由本项目自定，未随附游戏录像或原始客户端数据。

录像解析使用 [mpyq](licenses/mpyq.txt) 和暴雪的 [s2protocol](licenses/s2protocol.txt)，许可文本随包提供。

## 运行环境

Windows 版本使用 [Python](licenses/Python.txt)、[Tcl/Tk](licenses/TclTk.txt) 和 [Pillow](licenses/Pillow.txt)，由 [PyInstaller](licenses/PyInstaller.txt) 打包。字符识别使用系统自带的 Windows OCR。发行包中保留各运行组件的许可说明。

各项第三方内容保留原有权利和许可条件。公开源码便于查阅、修改与维护，不代表所有代码、立绘、语音和游戏相关内容共用同一许可。
