# 修改和维护

## 先选一种运行方式

**只想改现有逻辑、立绘或提示文字**，从 [Releases](https://github.com/RikuShunu/SC2CoopOverlay/releases) 下载文件名带 `Editable` 的 ZIP，完整解压并复制一份作备份。编辑其中的 `SC2CoopOverlay` 文件夹，然后退出并重开同目录的启动器。它直接加载这一份 `.py`，不需要重新构建。请只运行来源可信的修改版，启动器会执行它旁边的代码。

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
| 地图与波次 | `engine.py`、`waveclock.py`、`temple_clock.py`、`clearance.py`、`data/schedules.json` | 使用游戏秒。区分计划出兵、实际接敌和清场，同秒多路要合并。 |
| 来向雷达 | `wave_radar.py`、`radar_face.py`、`radar_window.py` | 依次负责来向和地标、绘制、Windows 透明窗。只接受明确方位，候选路向保留问号。 |
| 湮灭快车 | `train_clock.py`、`lock_stop.py` | 用原定时间区分车次。列车是任务事件，不应进入红点预测、清场或战损。 |
| 突变（测试中） | `mutation_watch.py`、`live.py`、`sync_ui.py`、`ui.py` | 只认本局已启用标识与对应图标的组合。普通局也有脚本目录，不能仅凭字符串判定。手动关闭只影响本局。 |
| 本地识别与校时 | `live.py`、`probe.py`、`sync_ui.py`、`resync.py` | 先确认本人槽位。数据缺失时保留未知状态，不能把队友读数填过来。 |
| 攻防和语音 | `data/upgrade_rules.json`、`upgrade_alerts.py`、`balance.py`、`voice.py` | 跟踪研究中、已完成、空转和满级，检查取消与重连，避免重复播报。 |
| 指挥官 | 例如 `fenix.py` 和 `fenixstrip.py`、`mengsk.py` 和 `imperial_ui.py` | 读数和绘图分开修改。名称参照[国服译名表](SC2CoopOverlay/国服译名.md)。 |
| 战网参数与窗口 | `battle_net.py`、`launch_row.py`、`desktop.py`、`tray.py` | 测试只用合成配置。验证追加、冲突、取消等待、解锁和退出。 |

## 测试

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

```powershell
.\.venv\Scripts\python.exe -B -X utf8 build.py both --out .\build\release-01
```

也可把 `both` 改成 `onefile` 或 `editable`。产物在输出目录的 `dist` 内。再次构建可编辑版时请指定新目录，避免覆盖自己改过的文件。

`build.py` 中的 `assets()` 列出可发行的表和素材位置。新增目录或数据表时同步维护它。外置启动器仅自带当前程序需要的模块，增加第三方包还要更新 `requirements.txt` 和 `modules()`。构建前请复核所有新增的源码和素材，尤其是图片、音频元数据及文档截图。

发布前把两份成品分别复制到空目录，从 EXE 启动，验证正常退出、演示、托盘解锁和设置保存。再在可编辑版的副本中改一处可见文字，退出并重开，确认读到外部源码。最后用实战核对本机识别与时间轴。
