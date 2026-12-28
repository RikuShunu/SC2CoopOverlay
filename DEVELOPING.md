# 修改和维护

## 先选一种运行方式

**只想改现有逻辑、立绘或提示文字**，先解压可修改版 ZIP，复制一份 `SC2CoopOverlay-Win64-Editable` 目录作备份。进入这个目录，修改 `SC2CoopOverlay` 中的文件，然后退出并重开同目录的启动器。它直接加载这一份 `.py`，不需要重新构建。请只运行来源可信的修改版，启动器会执行它旁边的代码。

- `SC2CoopOverlay-Win64-Editable.exe` 是无控制台的启动器，`runtime/` 提供 Python、Tk、Pillow 和当前用到的标准库。不要单独挪走 EXE。
- `SC2CoopOverlay/main.py` 是程序入口。文字文件使用 UTF-8。改图建议保留原始文件名、画幅和透明通道，改语音请对照[提醒语音清单](SC2CoopOverlay/提醒语音清单.md)。
- 先点「演示」检查布局。涉及读取、计时和玩家归属的改动需要测试数据或实战验证。演示不访问本局读数。
- 新增依赖、运行测试或生成新的单文件 EXE 时，使用下面的完整开发环境。已有的单文件版不读取外置源码。

## 从源码启动

以下命令在项目根目录的 PowerShell 中执行。建议使用 64 位 Python 3.11，安装时保留 Tcl/Tk 和 Python 启动器。虚拟环境不用激活。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r SC2CoopOverlay\requirements.txt
.\.venv\Scripts\python.exe -X utf8 SC2CoopOverlay\main.py --demo
```

去掉 `--demo` 后正常连接游戏。单独加 `--no-hotkeys` 禁止注册全局热键，`--no-save` 禁止写入偏好。`--test` 使用默认设置且不启动自动轮询、托盘和热键，便于用合成数据驱动界面。

## 从哪里改起

| 目标 | 文件 | 约定 |
| --- | --- | --- |
| 入口、配置、生命周期 | `main.py`、`overlay.py`、`runtime.py` | Tk 控件只在主线程改。后台结果通过队列返回。换局后丢弃过期结果。 |
| 面板与挂件 | `ui.py`、`petview.py`、`data/crew/` | 分别检查常态、红点、空转和战损。缩放要检查控件边界与悬停命中。 |
| 地图与波次 | `engine.py`、`waveclock.py`、`clearance.py`、`data/schedules.json` | 使用游戏秒。区分计划出兵、实际接敌和清场，同秒多路要合并。`base` 是采样、去重和手调索引，动态时间写入事件副本的 `t`。 |
| 读取与复核 | `route_script.py`、`route_sync.py`、`ai_clock.py`、`difficulty_clock.py`、`difficulty_routes.py` | 先验证独立游戏钟、触发器和字段布局。时间推进、分支、双人难度是不同证据。每局重建跟踪器，未确认不套低难。 |
| 分支与方向 | `void_clock.py`、`temple.py`、`temple_clock.py`、`paired_routes.py`、`cradle_clock.py` | 自动模式持续读本局分支和任务阶段。未知用候选，切线不重播同一波。手选只接管本局显示。 |
| 特殊任务钟 | `net_clock.py`、`launch_clock.py`、`molten_clock.py`、`night_clock.py`、`ascension.py` | 根据护送阶段、AI 计时、昼夜或混合体暂停分别校时。`estimate_only` 和 `window` 不发已出语音。接线与重置见 `sync_ui.py`。 |
| 来向雷达 | `wave_radar.py`、`radar_face.py`、`radar_window.py` | 依次负责来向和地标、绘制、Windows 透明窗。只接受明确方位，候选路向保留问号。 |
| 湮灭快车 | `train_clock.py`、`lock_stop.py` | 用原定时间区分车次。列车是任务事件，不应进入红点预测、清场或战损。 |
| 突变（测试中） | `mutation_watch.py`、`live.py`、`sync_ui.py`、`ui.py` | 只认本局已启用标识与对应图标的组合。普通局也有脚本目录，不能仅凭字符串判定。手动关闭只影响本局。 |
| 本地识别与校时 | `live.py`、`probe.py`、`sync_ui.py`、`resync.py` | 先确认本人槽位。数据缺失时保留未知状态，不能把队友读数填过来。 |
| 攻防和语音 | `data/upgrade_rules.json`、`upgrade_alerts.py`、`balance.py`、`voice.py` | 跟踪研究中、已完成、空转和满级，检查取消与重连，避免重复播报。 |
| 指挥官 | 例如 `fenix.py` 和 `fenixstrip.py`、`mengsk.py` 和 `imperial_ui.py` | 读数和绘图分开修改。名称参照[国服译名表](SC2CoopOverlay/国服译名.md)。 |
| 战网参数与窗口 | `battle_net.py`、`launch_row.py`、`desktop.py`、`tray.py` | 测试只用合成配置。验证追加、冲突、取消等待、解锁和退出。 |

## ACT 与诺娃

所有时间都用游戏秒，录像原始事件每 16 个循环换算为 1 秒。下表按数据流排列。

| 模块 | 职责 | 修改后重点核对 |
| --- | --- | --- |
| `act_panel.py`、`act_jobs.py` | 开关、后台任务、对局切换、窗口生命周期 | 三个开关默认关。演示、测试和禁止保存模式不读用户录像。换局、切换目录或撤销权限后忽略旧任务。 |
| `act_live.py`、`act_estimate.py` | 双人快照按本人、队友排序。先验证槽位、人口分项和计分边界 | 不同威望、掉帧、缺行、计分回退、负值、玩家交换和手动切图。不要以在场数量净减少直接推断死亡。 |
| `act_replay.py` | 读本地 MPQ，解出开局、追踪事件与计分。自动匹配还需核对匿名身份、指挥官、地图、时长及至少两个不同的双人经济样本 | 旧协议、文件写到一半、非本人、同地图连开、错位及断点。不要靠文件名或修改时间认人。 |
| `act_loss.py`、`act_buildings.py` | 用单位标签和回收序号追溯来源、完成状态、换主和死亡。每个计分区间只抵扣能确认进入 LostArmy 的部分。建筑另计 | 同名免费兵与手造兵、母体先死、变形、投影、主动回收和面板召唤。禁止直接把 LostTechnology 等同于建筑损失。 |
| `act_mengsk.py`、`act_stukov.py` | 冲锋队掉枪与捡枪，感染部队常驻单位名单 | 蒙斯克 P3 不复用其他威望的掉枪抵扣。斯托科夫变形时去重，P1 价格按折扣核对。 |
| `act_outlaws.py`、`act_revive.py` | 个人装备账单按当时的价格和已完成项目计算。只对有阵亡记录且版本已验证的泰凯斯对局补查复活指令和原实体再次入选的证据 | 不读取聊天。仅暂存对应英雄和指令时间。重复阵亡缺少死亡标签时不推断精确时刻，装备变化或多人归属冲突时不补金额。新增客户端版本先核对指令编号和槽序。 |
| `act_burst.py` | 从两人累计歼敌价值逐点计算各自的单分钟爆发 | 局内、录像、历史和演示使用同一算法。验证跨整分、漏采、无击杀、时间倒退及并列纪录。 |
| `act_wave_replay.py` | 战后按进攻槽、出生时间、单位标签和击杀者核对主力拦截 | 只有完整、能核实归属的波次才计入。没有匹配录像的快照不显示拦截行。 |
| `act_model.py`、`act_store.py` | 统一指标、逐时刻中位数、本地 SQLite 与备注 | 两列历史都按本局本人指挥官和威望过滤，一局一份。修改缓存字段顺序或折算规则时递增 REVISION 并重新导入。 |
| `act_strip.py`、`act_review.py`、`act_graph.py` | 三行穿透窗、战后切页、共享时间轴 | `act_background` 为 0 到 100 的底色百分比，默认 45。保留文字和皇冠的描边。复盘头像按栏高与角色调整构图。 |
| `nova_reserve.py`、`griffin.py`、`ghost_ui.py` | 关键帧估算净支出中位数，结合余额、精通、共享冷却和两波间隔 | 只取最近三个连续区间。首帧、超过 45 秒的旧读数、90 秒以外远波和断档不作肯定判断。 |

### 单分钟爆发和主力拦截

1. `MinutePeak.push` 只用同局、同身份、按本人和队友排好的全图累计歼敌价值。每 30 游戏秒取一次样本。保留两个旧边界，新点与前两点都间隔 30 秒才计算 60 秒增量。第 1 个游戏帧的双零样本视作开局。中途开启时不假设初值为零。
2. 遇到漏采或计分回退就重新积累完整窗口，已经确认的个人最高值保留到换局。完整的零击杀窗口显示 0，尚无窗口时为 None。个人峰值互相独立，最高值相同取最早的结束时刻。
3. 录像里的 10 秒采样可以用来回看，只有与实机对齐的半分钟边界参加比较。图表和历史中位数都按回看时刻以前的峰值计算。复盘底部的两枚按钮用于跳转到本局各自的最高峰。
4. `Score.burst` 由累计歼敌序列派生，不写入 SQLite。读旧缓存时一边还原两个 Score 一边推进 MinutePeak。保留第 5 版 15 个持久化字段和原顺序，不更改队友备注、身份索引或对局键。
5. `Session.spawns` 保留局内校准过的出兵时刻，供录像匹配。主力拦截只由 `act_wave_replay.Waves` 计算。归属不明的单位即使全给落后方也不能改变胜负时才计分。旧的 `act_waves.py` 和 `act_wave_units.py` 仅保留作离线对照，常规局内计分不调用。只有离线调用 `act_live.decode(..., audit_waves=True)` 才解析额外的 13 个非玩家槽。

两个公开版共用 `%LOCALAPPDATA%\SC2CoopAssistant\public`。本地 `act.sqlite3` 记录去重标识、设备随机盐派生的玩家索引、对局时间、地图、指挥官、威望、双人计分序列、拦截记录和手填备注。自选目录只写在用户配置里，历史库不保存录像路径。测试版的历史库与读取授权不会自动迁移。不要把这个目录、游戏录像或快照放进分发文件。

## 测试

局部回归可以直接运行以下命令。实机检查见[实测清单](TESTING.md)。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 offline_suite.py test_act.py test_act_burst.py test_act_inputs.py test_act_intercepts.py test_act_loss.py test_act_revive.py test_act_ui.py test_nova_reserve.py
```

改动雷达、突变和列车时，先运行以下几组离线用例。它们使用模拟数据，不要求登录游戏。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 offline_suite.py test_radar.py test_train.py test_voice.py test_mutation_clock.py test_mutation_match.py
```

实机核对时查看双路提示能否各自消失，确认没有方向的波次只保留文字，锁定后雷达不拦鼠标。进攻部署用实际落地时刻核对。重生者只对照同步时刻的在场数量，峰值不能当作累计出生数。验证新版因子时同时复测无突变的普通局和手动取消。发布时只带合成测试数据。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 offline_suite.py test_public.py test_launch.py
.\.venv\Scripts\python.exe -B -X utf8 offline_suite.py
.\.venv\Scripts\python.exe -B -X utf8 SC2CoopOverlay\inputs_test.py
```

第一条选跑指定脚本，第二条跑完整离线套件。每个脚本有自己的临时目录和用户配置，完整结果写在 `suite-full.json`。最后一条另外验证本机回环接口、目录监听以及 Windows OCR，使用合成数据、临时文件和随机端口。OCR 检查需要可用的 Windows 文字识别组件。

新增识别规则时，请加入最小合成样例。至少覆盖正确归属、同一单位出现在队友槽位、数据缺失、切换指挥官和换局。不要提交录像、原始同步帧、个人路径、战网配置、账号和本地测试报告。

## 打包

发布前在 `SC2CoopOverlay/release_version.py` 设置三段数字版本号。窗口标题、托盘和两个 EXE 的 Windows 文件属性都使用它。更新 README 下载链接，打包后核对文件属性中的产品版本。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 build.py both --out .\build\release-01
```

也可把 `both` 改成 `onefile` 或 `editable`。产物在输出目录的 `dist` 内。再次构建可编辑版时请指定新目录，避免覆盖自己改过的文件。

`build.py` 中的 `assets()` 列出可发行的表和素材位置。新增目录或数据表时同步维护它。外置启动器仅自带当前程序需要的模块，增加第三方包还要更新 `requirements.txt` 和 `modules()`。构建前请复核所有新增的源码和素材，尤其是图片、音频元数据及文档截图。

发布前把两份成品分别复制到空目录，从 EXE 启动，验证正常退出、演示、托盘解锁和设置保存。再在可编辑版的副本中改一处可见文字，退出并重开，确认读到外部源码。最后用实战核对本机识别与时间轴。
