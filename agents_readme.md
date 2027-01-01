# 在另一台电脑部署 FocusProbe 0.12.1

目标是让玩家在已配置的 Apple Silicon Mac 上双击「启动手势练习场.command」进入独立天台。正式版进场自动识别手势，G 暂停或恢复。核心实验可以在完全没有游戏和摄像头时完成。公开素材由本项目生成。无需获取原作者的实验日志、相机数据或台词。

## 先确定收到的内容

| 已有材料 | 交付方式 |
|---|---|
| GitHub 源码或课程源码 ZIP | 先验离线实验，再按下文编译游戏。公开版使用几何演示角色和自生成音效 |
| 已解压的 `FocusProbe-Mac-0.12.1` 目录，内含 `Engine/manifest.json` | 保留完整目录。直接双击「环境自检.command」。通过后双击「启动游戏.command」。无需再安装库或 SDK |
| 只需评阅 AI 实验 | 双击「手势分类实验台.html」，或按 [README](README.md) 重训三模型。缺少相机和游戏不影响此项 |
| Windows 机器 | 公开版本的原生取景与启动器面向 macOS。可运行浏览器实验。Windows 实机游戏移植仍待验收，不要改后缀冒充移植 |

压缩包请先解压到可写的本地新目录。不要把项目放入 Terraria 的 ModSources、个人 Mods 或云同步存档目录。工作区内的 `work`、`.venv` 和 `.tools` 都是本地文件。已有安装与本次要装的版本不同，另建目录，保留原来的回退入口。

## 1　检查宿主

1. 原生 Apple Silicon 终端运行 `uname -m`、`sw_vers -productVersion`、`python3.13 --version`、`python3.13 -c 'import platform; print(platform.machine())'`。当前部署工具要求 macOS 15 或更新版本、arm64 的 Python 3.13。编译源码还要 `xcrun --find clang` 成功。
2. 确认这台 Mac 有内置摄像头。游戏端只做单人模式。用户需在 Steam 拥有并启动过 Terraria 和 tModLoader。正常退出游戏，保持 Steam 可用。项目实测的 tModLoader 为 2026.10.3.1。
3. 默认目录是 `$HOME/Library/Application Support/Steam/steamapps/common/tModLoader`。目录下应有 `tModLoader.dll`、`tMLMod.targets`、`dotnet/dotnet` 和 `Libraries/Native/OSX`。自定义 Steam 库通过 `--tml` 传入，预编译目录可用环境变量 `TMLHome`。不要把 tModLoader 自带的 .NET 运行时当成完整编译 SDK。
4. 检查本机回环端口 `47654`。如有旧程序正在使用，请先正常退出该项目实例。不要终止不明进程，无需打开公网访问或修改防火墙。

## 2　首次安装源码版

以下命令都从解压后的源码根目录运行。优先使用新副本。网页下载若丢失可执行权限，执行 `chmod +x tools/focus *.command`。

```sh
python3.13 -I tools/prepare_player_mac.py --install-sdk
./work/启动手势练习场.command --check
```

准备程序在项目内建立 Python 虚拟环境，安装锁定的二进制依赖，下载并验证 Google 手部模型，校验已训练的 SVM。它会准备项目内 SDK，用几何元素和噪声生成 46 份演示资源，打包并核对三个模组，最后建立入口。此过程不采集图像。默认首次安装需要网络。Apple Silicon 的 Python 用原生架构，匹配本机 tModLoader 的编译 SDK 为 macOS x64 8.0.428，执行它需要系统已有相应兼容支持。

已有完整 SDK 时改用下列写法，替换真实路径。仅使用一个 SDK 选项。启动文件需选尚不存在的文件名，配置脚本不会覆盖内容不同的文件。

```sh
python3.13 -I tools/prepare_player_mac.py \
  --sdk-root "/path/to/dotnet" \
  --tml "/path/to/tModLoader" \
  --launcher "$HOME/Desktop/启动手势练习场.command"
"$HOME/Desktop/启动手势练习场.command" --check
```

- 如已有同版本官方 x64 SDK 压缩包，可用 `--sdk-archive` 代替 `--install-sdk`。不要手工跳过摘要校验。自行建立的 `.venv` 须先装齐 `requirements.txt`，安装器只会向自己管理的新环境安装依赖。
- 原作者个人设备可在**新目录**的首次配置命令中加 `--assets "/path/to/游戏演示资源.zip"` 导入已授权且摘要匹配的材料。不要把它与公开素材混用。对外仓库走默认方案。无台词时仍有 25 个程序音效。
- `work/ready` 存储已打包模组。源码、tModLoader 或模组不匹配时，在原配置下重跑准备命令。安装目录移动后，使用新路径重新生成外部入口。
- 不要执行 `tools/focus install` 来配置本项目的临时场地。该命令面向个人 Mods。正式入口在新建的 `work/FocusQA.*` 下创建练习角色和世界。
- 如只是重训模型，按 [README](README.md) 使用 `requirements-core.txt`。已验证的个人 SVM 保持原文件，重训输出写入新目录。

## 3　打包一个本机副本

在配置好的源码目录内使用下列命令。包会校验已安装的库，按依赖列表拷贝所需文件，保留三个模组和模型。成品目录与同名 ZIP 同时生成。目标必须全新。非默认 Steam 库先导出 `TMLHome`。

```sh
.venv/bin/python -IB tools/package_mac.py --out "$PWD/work/FocusProbe-Mac-0.12.1"
"./work/FocusProbe-Mac-0.12.1/环境自检.command"
```

运行副本使用 Mac 本机的 Python 3.13 和 tModLoader，不依赖开发目录中的虚拟环境。与封装时不同的宿主需要重新构建。个人素材包和含台词的包只保留在授权设备，不上传仓库。不要分发本机缓存、游戏安装文件、个人角色和世界。

## 4　分开验证

**无需出镜。** 完成 `--check`，打开离线实验台。验证集应显示 29/30，历史回放为 39/40。按 README 中的命令重训并运行回归。若本机没有原始动作，部分测试会跳过。原作者完整回放所用的 `work/gesture_mixed` 不属于公开下载。不要伪造缺失样本或把脚本回放写成真人成绩。

**玩家实际操作。** 在本人准备好后启动练习场。新建世界需要时间。进入天台，点回游戏窗口。允许 macOS 的相机提示后应看到内置相机镜像和「自动结印」。本机只选内置相机，避免连接 iPhone。先一次只让一只手入镜。每招后放下手半秒。

| 动作 | 观察 |
|---|---|
| 左手侧掌竖食指后转腕指向镜头 | 赫沿鼠标准星射出 |
| 左手掌心向上捏合后张开 | 茈锁定再释放，蓄力决定大小 |
| 右拳锁定后掌心朝镜头张开 | 苍生成。左右倾腕、回正、握拳结束 |
| 右手侧掌并指或交叉 | 锁定后再保持约 1.5 秒，看到领域展开再松手 |
| G 暂停，保持原动作再恢复 | 暂停时保留预览，旧动作不补放。放下手重新起势后再试 |
| 左键、V、K、`/focusreset` | 普攻、近远程切换、挑战、返回练习场。`/focusfx low` 可减少震屏和强光 |

**故障处理。** 只有预览时，检查游戏是否前台、是否打开背包和聊天、是否按了 G。若显示「请松印」，双手离开画面半秒。没有预览时查启动终端、其他相机应用与系统相机授权。关窗后本局只用键鼠，重开请正常退出本局再启动。若因手形不同反复误判，保留原模型，记录玩家意图和实际动作，另行设计个人校准。

## 5　反馈

记录宿主版本、启动入口、通过的检查、未验证项、意图与实际结果。只有玩家确认后才区分主动取消与漏放。识别侧 `gesture.log` 的 LOCK、CAST、CANCEL、END 分别表示锁定、发出施法、撤销、结束操控。游戏侧 `probe.log` 的 `manualGesture` 中，`shots` 递增并且技能名一致，才确认游戏实际释放。`paused=True` 表示手动暂停，单看 `watching=False` 无法得出相同结论。仅回传脱敏摘要，避免共享相机画面、声音、关键点、绝对路径和账户信息。
