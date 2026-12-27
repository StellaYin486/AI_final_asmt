# FocusProbe 0.12 · 在另一台电脑上交付双击练习场

**给接手的 Agent**　最终交付一个名为 **启动手势练习场.command** 的入口。首次配置、授权和真人验收完成后，玩家只需登录 Steam、关闭其他 tModLoader 窗口、双击入口。练习场带取景窗，按 **G** 结印，**K** 开战，**V** 切换近远程。游戏过程中不需要 Agent、API 密钥或云端模型。

> 玩家可把这段话直接发给新电脑上的 Agent
>
> 请读仓库根目录的 `agents_readme.md`，先检查这台电脑能否运行。使用独立目录和我有权使用的资源包完成本机配置，给我一个能双击的练习场入口。不要改我的 Steam 文件、角色、世界或个人 Mods，不要上传任何素材。先做不打开相机的检查，告诉我哪些已通过。等我明确说可以体验后，再由我双击并完成真人验收。

## 1. 先判断可以交付到哪一步

| 目标 | 需要什么 | 可以承诺什么 |
| --- | --- | --- |
| 离线看效果 | 解压仓库，浏览器打开 `手势分类实验台.html` | 可交互查看分类和历史回放，无需相机、游戏或 Python |
| 复现机器学习实验 | Python 3.13、`requirements-core.txt`，见 [README](README.md) | 从特征表重训三种模型。不能据此判定实机能玩 |
| 实时游戏 | 下列 Mac 条件、正版游戏、完整依赖及单独的授权资源包 | 准备后双击进入单人练习世界。换玩家后识别效果单独验收 |
| Windows | 见文末的移植清单 | 目前只做过依赖预检查，不要把 Mac 启动器改后缀交给 Windows 玩家 |

**先核对材料，缺游戏资源时先交付离线实验。** 私有仓库中有部署好的个人 SVM，缺少游戏图像和声音。首装另需由有权提供者单独交付的 `游戏演示资源.zip`，内有 21 张 PNG 和 25 个 WAV，大小 11,103,112 字节。所需的 Google 手部模型会由工具下载。原声台词可选，提示 `0/8` 时仍可玩。

- 只在获准的设备与人员范围内使用。特征表、个人模型和演示素材有各自使用范围，参阅[材料说明](https://github.com/StellaYin486/AI_final_asmt/blob/main/SOURCES.md)。不要公开仓库、资源包或转发个人数据。无需拷贝原机的 `work/`、个人录制、语音、存档、登录状态、`.venv` 和 `.tools`。
- 用有权访问的账号克隆 [main](https://github.com/StellaYin486/AI_final_asmt) 或取相同版本的授权源码。放在固定、可写、非同步的新目录。根目录须有 `tools/prepare_player_mac.py`、`tools/focus`、`FocusProbe/`、`RoofDuel/`、`tests/FocusBench/` 和 `models/onset-v1/svm.joblib`。冻结的课程源码包可能早于本指南。
- 如果只想玩，不用给玩家开 GitHub 写权限。若没有获准的源码或资源，明确报告缺项。原开发目录里的离线网页位于 `课程提交/`，GitHub 版位于根目录。不要从网络搜同名压缩包、用空贴图绕过校验或加载外部 joblib。

## 2. Agent 首次配置

**建议从有内置摄像头的 Apple Silicon Mac 开始。** 基线为 macOS 26.4.1、原生 arm64 Python 3.13.16、Terraria 1.4.4.9、tModLoader 2026.10.3.1、.NET SDK 8.0.428。锁定的 [OpenCV 安装包](https://pypi.org/project/opencv-contrib-python/5.1.0.95/#files) 要求 macOS 15+。其他系统或 tModLoader 版本需另验。当前取景实现排除 iPhone 连续互通及外接 USB 相机。无内置相机的 Mac 无法直接实时结印。

1. 让设备主人在 Steam 登录拥有 Terraria 的账号，安装并各自运行 Terraria 和 [tModLoader](https://store.steampowered.com/app/1281930/tModLoader/) 一次，等初始化完成再退出游戏。保留 Steam 登录。不要复制他人的游戏目录或登录凭据。
2. 使用原生终端，在仓库根目录运行下列检查。若找不到 `python3.13` 或 clang，按需使用 [Python 官方安装包](https://www.python.org/downloads/macos/) 和 [Apple 命令行工具](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools)。首次系统安装、Steam 登录和权限对话框由设备主人处理。
3. 默认 Steam 库如命令所示。自定义库从 Steam 的本地文件页找到实际目录，替换 `TMLHome`。目标是包含 `tModLoader.dll` 的文件夹。项目 SDK 负责编译，游戏目录自带的 dotnet 负责打包和游戏进程。基线里二者均为 x64，Apple Silicon 可能需要 [Rosetta](https://support.apple.com/en-us/102527)。Python 仍使用 arm64。

```bash
python3.13 -c 'import platform,sys; print(sys.version, platform.machine(), platform.mac_ver()[0])'
/usr/bin/xcrun --find clang
export TMLHome="$HOME/Library/Application Support/Steam/steamapps/common/tModLoader"
file "$TMLHome/dotnet/dotnet"
ls "$TMLHome/tModLoader.dll" "$TMLHome/tMLMod.targets"
```

**在同一终端执行一次下面的配置命令。** 更换资源路径和入口位置。默认示例把入口放在桌面，若桌面已同步到云端或不可写，可省略 `--launcher`，入口将生成在项目 `work/` 中。目标必须是新文件，或此前生成的相同入口。

```bash
python3.13 -I tools/prepare_player_mac.py \
  --tml "$TMLHome" \
  --assets "$HOME/Downloads/游戏演示资源.zip" \
  --install-sdk \
  --launcher "$HOME/Desktop/启动手势练习场.command"
```

[配置工具](tools/prepare_player_mac.py) 会核验资源摘要，检查现有内容再逐项解压，下载并校验 [Hand Landmarker](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) 和 [微软 SDK](https://dotnet.microsoft.com/en-us/download/dotnet/thank-you/sdk-8.0.428-macos-x64-binaries-targz)，创建 `.venv`，按 `requirements.txt` 安装二进制依赖，检查空帧、加载 SVM、编译相机桥，最后隔离打包三个模组。此时不会取景、创建玩家或进入游戏。

- 已有兼容 SDK 时，将 `--install-sdk` 替换成 `--sdk-root "/包含 dotnet 的绝对目录"`。有微软原版压缩包可用 `--sdk-archive "/路径/dotnet-sdk-8.0.428-osx-x64.tar.gz"`。项目内 `.tools/dotnet` 优先，不能用游戏内 runtime 代替 SDK。下载失败可原命令重试。
- 工具只给自己创建的虚拟环境安装依赖。遇到原有的环境不匹配或已有不同文件，保留旧目录，另选新目录配置。脚本不会去掉系统隔离属性或绕过安全提示。
- 入口写入了**本机绝对路径**和 `FOCUS_ONSET=svm`。移动项目、更换 Steam 库或换电脑后重新生成，勿把旧入口复制过去。运行阶段仍会构建模组，项目、SDK 和 Python 环境都要保留。

## 3. 两次验收，分开报告

### A. Agent 先完成，无需玩家出镜

从**项目目录以外**运行入口检查，确保不依赖当前终端的工作目录。下例使用桌面路径。若未指定 `--launcher`，把第一行换成 `entry="$PWD/work/启动手势练习场.command"`。

```bash
entry="$HOME/Desktop/启动手势练习场.command"
( cd "$HOME" && /bin/bash -n "$entry" && "$entry" --check )
```

看到“本机准备检查通过”后才可把入口交给玩家。`--check` 只检查路径、模型、资源、SDK 和 Python 依赖版本，不重装、不打包、不取景。入口双击时会自动先检查。要完整复核，在项目根目录运行下列命令。若选用了外部 SDK，请先导出相同的 `DOTNET_ROOT`，自定义 Steam 库保留 `TMLHome`。

```bash
.venv/bin/python -B -m course.reproduce
.venv/bin/python -B -m unittest discover -s tests -t .
./tools/focus purple-check
./tools/focus melee-check
./tools/focus duel-check
```

- 参考基线为重训与部署 SVM 在 157 个窗口上的预测相同。这是版本一致性检查。不要把它写成 100% 的识别准确率。
- 未附私人录制和可选公共样图时，部分 Python 测试会标为 skipped。核对跳过原因并报告实际数。C# 基线为 78 组、591 个近战姿态、64,270 项决斗断言。不得以手动编辑日志代替验收。
- 日常游玩不使用 `./tools/focus install`，它面向个人 Mods。`gesture-test` 依赖原机私有关键点，不能作为新玩家首装条件。无需单独启动 `ai_backend.gesture_live` 或第二份手势服务。

### B. 玩家有空再测，第一轮约两分钟

由玩家双击交付的入口。首次启动时，由玩家在系统提示中确认相机授权。保留终端和取景窗，等待练习世界生成，点回游戏。若没有权限，先让玩家处理系统提示。禁止自动调整系统隐私、关闭系统保护或开启录屏。

1. 不按 G，把手放进画面。应能看到镜像预览，不锁定、不发招。按 G 后不做手势，约 4 秒超时。重复按 G 不会重置识别。每次新动作前按一次 G。
2. 以本人真实左右手为准。手腕和指尖都入镜，先确认起手锁定，再完成下一步。先用练习靶，避免 Boss 打断。

| 技能 | 动作 | 游戏里要看到 |
| --- | --- | --- |
| 赫 | 左手侧掌，小指靠屏幕，竖食指。锁定后转腕指向屏幕 | 沿鼠标方向射出，命中爆开 |
| 茈 | 左掌向上捏合，保持掌面，锁定约 0.62 秒后完全张开 | 融合后大球，刚锁定便张开为小球 |
| 苍 | 右手握拳后掌心向前张开，手腕左右倾、回正、再握拳 | 跟随左右移动，回正停住，握拳收招 |
| 无量空处 | 右手自然侧掌，食指中指交叉或并拢。稳定约 0.30 秒再保持 1.50 秒 | 领域展开并冻结敌人。另试一次提前明显松印，应取消 |

3. 按 V 切换近远程，左键攻击。按 K 进入挑战。输入 `/focusreset` 回练习场，`/focusfx low` 降低闪光。正常退出整个游戏，检查取景已关，再双击一次确认可以重进。
4. 需要正式记录时，另经玩家同意使用 [课程联测](课程联测.md) 的十轮流程。非默认安装目录须在已设置 `TMLHome`、`DOTNET_ROOT` 的终端跑 `./课程联测.command`。不默认使用录制入口。

每局使用单独的 `work/FocusQA.*` 目录。终端的 `Local test only` 行给出本局位置。`gesture.log` 中的 `LOCK` 与 `CAST` 分别表示锁定和发出指令，`probe.log` 的 `manualGesture`、`shots` 与技能状态用来确认游戏确实执行。`console.log` 用于排查加载。只在本机核对必要片段，不转发整份日志、会话标识或画面。

**交接时说清楚**　系统与游戏版本、入口绝对路径、三模组是否打包、`--check` 结果、真人测试通过项与未测项、下一步。未真人测试时写“环境已就绪，待玩家验收”。识别器以单人数据训练。换人后若经常误判，先记录每招尝试数、锁定数、正确释放数、误触和超时，复核手别和光照。采样、个性化训练另行征得同意，不擅改阈值或替换课程模型。

## 4. 常见故障，按顺序查

| 现象 | 先查什么 |
| --- | --- |
| 资源不匹配 | `shasum -a 256 "/实际路径/游戏演示资源.zip"` 应为 `fe1102fe346415c54efe496ced20deb376d9fd0e557d4a965c0ffc6b6a915592`。名称相同不代表内容相同，原文件有差异时使用新目录 |
| 找不到 SDK、架构错误或打包失败 | 查 `global.json`、`file "$TMLHome/dotnet/dotnet"`、`./tools/focus info` 和 Steam 实际库。保持游戏自带运行时与 SDK 分离。仅主模组打包成功仍不够 |
| 双击失效，终端能开 | 不依赖终端临时变量，确认双击的是生成的入口。检查文件权限、项目有无搬家及 macOS 的明确提示。勿绕过系统安全策略 |
| 有预览，G 没反应 | 确认游戏有焦点、未打开聊天，取景窗还在，日志显示 `model=svm` 和 `source=live`。检查 `lsof -nP -iTCP:47654 -sTCP:LISTEN`。只用本机回环，不开外网端口，不强杀未知进程 |
| 动作左右颠倒、延迟或锁定后未放出 | 检查预览仅镜像一次、实际左右手、掌面和指尖入镜。超过 180 毫秒的旧帧会被丢弃。区分无 LOCK、无 CAST、已 CAST 但游戏未执行三种情况 |
| 缺素材或无内置相机 | 仍可演示离线分类实验。不能把回放当现场施法。没有已授权的游戏资源时不分发残缺版本 |

回退时退出游戏，确认取景结束，只移除本次生成的入口即可停用。若需清理，先确认该项目副本为本次独立安装，保留用户文件和需要的日志。不要动 Steam、个人世界或系统 Python。

## 5. Windows 移植清单 · 当前 Mac 任务收尾后再做

**第一目标为 Windows 11 x64、Python 3.13、单人模式。** [tModLoader](https://store.steampowered.com/app/1281930/tModLoader/) 与 [MediaPipe](https://ai.google.dev/edge/mediapipe/solutions/setup_python) 均支持 Windows。在 Mac 上按 `win_amd64 / cp313` 解析，本版 25 项 Python 依赖均有兼容 wheel。这个检查不覆盖 Windows DLL 加载、摄像头、窗口焦点或游戏实测。

1. 保留课程定稿和 Mac 基线，另开移植分支。先在 Windows 跑特征表复现及纯逻辑测试。复用 SVM、`gesture_lab/joint.py`、`ai_backend/gesture_link.py`、`FOCUS/2` 回环协议和 C# 战斗逻辑。初版无需重训。
2. 替换 [Mac 相机实现](ai_backend/camera.py) 及 `mac_camera.m`。用 [Media Foundation](https://learn.microsoft.com/en-us/windows/win32/medfound/audio-video-capture-in-media-foundation) 等实现设备选择、权限失败提示、最新帧和单调时钟。保留未镜像 BGR 输入、一次镜像、旧帧丢弃、待机只预览、G 后才推理。小窗置顶但不抢键鼠焦点。
3. 替换 [启动流程](tools/focus) 和 [游戏子进程](tests/check_gestures.py) 中的 Bash、`steam_osx`、macOS 动态库路径和 `./dotnet/dotnet` 假设。用 Windows 启动入口定位 Steam 库、`.venv\Scripts\python.exe` 与实际游戏运行时。保留独立存档、禁用创意工坊加载和退出清理。检查中文字体、DPI、带空格的用户名及显示器缩放。
4. 在真实 Windows 机器冷启动，覆盖无相机、权限拒绝、设备占用、切出游戏、失联、重启、四招与取消、挑战和个人存档隔离。再找未装开发环境的目标机器按指南重装一次。通过之前不标注 Windows 可玩。
