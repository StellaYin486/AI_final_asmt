# FocusProbe · 从手势识别到游戏战斗

**0.12.1　Mac 正式版**　用摄像头识别四种单手动作，在 Terraria 的 tModLoader 单人练习场施放技能。进入天台后自动寻找起手式，**G 暂停或恢复识别**。在本机运行 MediaPipe 和自训练的五分类 SVM，游戏时无需 Agent 或 API 密钥。

| 你想做什么 | 从这里开始 |
|---|---|
| 立即试模型 | [下载代码 ZIP](https://github.com/StellaYin486/AI_final_asmt/archive/refs/heads/main.zip)，解压后双击 [手势分类实验台.html](手势分类实验台.html)。无需联网、Python、游戏或摄像头 |
| 复核作业 | [实验与实机摘要](REPORT.md) · [三模型数据](evidence/results.json) · [自动结印补测](evidence/auto-mac.json) |
| 体验游戏 | 见下方 Mac 安装步骤，或让另一台机器上的 Agent 阅读 [agents_readme.md](agents_readme.md) |
| 查看素材来源和使用范围 | [数据、素材与 AI 使用说明](SOURCES.md) |

实验台中点击「定位误判」，更改一个特征，观察十个一对一判别函数怎样投票。原始标签只参与评分。切换验证集和历史测试，可以分别检查 30 个和 40 个样本。GitHub 在线预览只显示源码，请下载后用浏览器打开 HTML。

## 一、从特征表重训

在仓库根目录执行。已在 Apple Silicon、Python 3.13.16 测试，依赖精确版本见 [requirements-core.txt](requirements-core.txt)。首次安装依赖需要网络。后续训练、评估与网页生成均可离线进行。

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-core.txt
.venv/bin/python -B -m course.reproduce --out work/run-01
.venv/bin/python -B -m course.offline work/experiment.html
```

`work/run-01` 必须是新目录。只想查看指标可去掉 `--out work/run-01`。输出包括三份新训练的模型与 `metrics.json`。重训不会覆盖部署文件。输入表和部署模型都先做 SHA-256 校验。请勿加载未知来源的 joblib 文件。

| 模型 | 训练批次轮换留出 | 新时段验证 | 验证宏平均 F1 | 特征与预测中位耗时 |
|---|---:|---:|---:|---:|
| 逻辑回归 | 87/87 | 28/30 | 0.931 | 0.231 ms |
| RBF 支持向量机 | 85/87 | 29/30 | 0.966 | 0.235 ms |
| 随机森林 | 84/87 | 29/30 | 0.966 | 3.164 ms |

三个模型共用样本、分组与特征，每折仅用训练批次拟合标准化。耗时为本机对 30 窗口重复 3 次的测量，不含画面采集、关键点检测和游戏渲染。分类器在本项目中有否决权，单独一个预测不能触发技能。选择 SVM 是因为它在新时段取得与随机森林相同的首窗成绩，计算开销接近逻辑回归。

[特征表](course/data/onsets-v1.json) 含 157 个动作窗口，每个动作取一个稳定首窗。A、B、C 分别来自日常距离、手稍远和调暗台灯，每批 30 项各保留 29 个训练样本。2 项缺少稳定窗，1 项形态存疑。V 是 30 项新时段验证。H 是 40 项已有测试，首次固定方案回放用于分析，之后也用于兼容性复核。类别为茈、赫、苍、无量空处与其他可见手势。空画面由前置条件拒绝。校准动作不进入模型。

在 H 的首窗上，SVM 分对 39/40。已知测试上的时序回放为 23/24 按时释放，不应释放的 16 项未误放，与纯规则结果相同。单次速发的锁定晚约 600 ms。以上数据来自同一个人，不支持推断其他玩家的准确率。重训与部署版在 157 个窗口上的预测一致仅用于检查复现。原始关键点未上传，因此按帧的时序结果在仓库中提供[汇总](evidence/results.json)，可独立重训的是三个起手分类器。


## 二、在 Apple Silicon Mac 上玩

需要 macOS 15 或更新版本、原生 Python 3.13、Xcode 命令行工具、已登录的 Steam、已安装并启动过的 Terraria 和 tModLoader。实际验证的组合为 Python 3.13.16、.NET SDK 8.0.428、tModLoader 2026.10.3.1。请退出其他 tModLoader 窗口。建议在**全新解压目录**内执行。若已为上一节创建精简环境，请另解压一份游戏目录，或先在该环境安装 `requirements.txt`。

```sh
python3.13 -I tools/prepare_player_mac.py --install-sdk
./work/启动手势练习场.command --check
```

首次准备需联网获取固定版本的 Python 依赖、Google 手部模型和项目内 .NET SDK，校验后在本地生成几何演示素材，编译并缓存三个模组。配置不打开摄像头。已有适配的 SDK 可用 `--sdk-root` 指定其所在目录。Steam 库不在默认位置时，可在准备命令中加 `--tml "/实际路径/tModLoader"`。从此使用生成的启动入口，它会保留这两个路径。

**双击 `work/启动手势练习场.command`**。首次进入要生成独立世界。点击游戏窗口让它位于前台，系统询问相机权限时由本人决定。预览镜像显示，按实际左右手操作。公开版生成夜景、几何机甲与非音乐音效。作者演示用的美术和角色配音留在本机。两套外观共用手势识别、技能、伤害和游戏控制代码。

| 技能 | 起手 | 锁定后 |
|---|---|---|
| 赫 | 左手侧掌，竖食指 | 转腕指向镜头。沿鼠标方向射出 |
| 茈 | 左手掌心向上，捏合 | 原地张开五指。提前释放为小球，等紫核稳定后为满蓄 |
| 苍 | 右手握拳 | 掌心朝镜头张开。左右倾腕控制移动，回正停驻，再握拳或放下手收招 |
| 无量空处 | 右手自然侧掌，食指和中指交叉或并拢 | 锁定后再保持约 1.5 秒，看到领域展开再松手 |

- **接下一招**　只让一只手入镜。施放、取消或恢复后，放下手半秒再做新动作。张开五指保持一小段时间也可松印。G 暂停后停止推理，保留取景。关掉取景窗会释放摄像头，键鼠可继续使用。
- **战斗**　鼠标瞄准，左键普攻，V 切换近远程，K 开始天台挑战。聊天栏输入 `/focusreset` 返回起点，`/focusfx low` 减弱闪光与震屏。
- **直接入口**　默认安装路径下，[自动结印](自动结印.command) 和 [实时手势练习场](实时手势练习场.command) 都是正式版。[天台挑战](宿傩挑战.command) 直接挑战。[课程拍摄](课程拍摄.command) 另开离线实验台，自己拍摄，不录音录像。
- **按键对照**　[按键版练习场](按键版练习场.command) 保留每次按 G 请求一招的操作方式。历史十题仍由 [课程联测](课程联测.md) 单独执行。它的成绩和自动结印专项测试分开统计。

## 三、识别与控制链路

摄像头 → MediaPipe 每手 21 点 → 短时窗口的 24 项特征 → SVM 与几何候选共同确认 → 时序规则 → 本机 TCP → C# 主线程结算。起手一旦锁定，后续帧只更新当前技能。空画面会降低检测频率。切出窗口、背包或暂停会撤销当前请求。恢复后要先松印，过期消息不能补放。

| 环节 | 主要文件 |
|---|---|
| 采样、预览与省电 | [相机](ai_backend/camera.py) · [关键点检测](ai_backend/vision.py) · [松印与采样](ai_backend/always.py) |
| 训练和决策 | [特征和分类器](gesture_lab/onset_model.py) · [分批复现](course/reproduce.py) · [个人 SVM](ai_backend/personal_model.py) · [时序规则](gesture_lab/joint.py) |
| 客户端连接和战斗 | [Python 事件](ai_backend/gesture_link.py) · [C# 监听](FocusProbe/AutoCast.cs) · [技能状态](FocusProbe/PracticeTrial.cs) · [伤害](FocusProbe/StrikeRules.cs) · [挑战](RoofDuel/) |
| 安装与测试 | [本机配置](tools/prepare_player_mac.py) · [公开演示素材生成](tools/demo_skin.py) · [自动结印测试](tests/test_auto.py) · [苍的跟踪回归](tests/test_blue_watch.py) |
| 可复核结果 | [训练特征](course/data/onsets-v1.json) · [权重](models/onset-v1/svm.joblib) · [按键版两轮](evidence/live-mac.json) · [自动结印](evidence/auto-mac.json) |

## 四、怎样看实测数据

**自动结印。** 首轮真人自由操作放出了四种技能，另一次苍锁定后漏放。之后仅在右拳已经锁定、尚未释放时将短暂跟踪间隔上限从约 100 ms 调到 180 ms。再次看到手时需重新核对手别、位置、掌幅和稳定张掌。补测意图为施放、取消、施放，游戏累计施放次数依次为 1、1、2。两次完整 G 暂停恢复没有额外施放。旧动作回放中的 96/100 正确施放与 60/60 正确抑制来自同一人，包含训练动作和人工空手间隔。

**历史按键版。** 同一人完成两次十题。第二次在取景面板中增加分步提示，包括苍的回正反馈与领域的保持倒计时。[提示模块](course/cues.py) 只读取状态。[八项测试](tests/test_course_cues.py) 核对了实际锁定类别显示、计时、控向和自由演示时的行为。分类器、时序规则和评分条件保持不变。

| 核对内容 | 初次联测 | 分步提示彩排 |
| --- | ---: | ---: |
| 目标类别成功释放 | 5/7 | 7/7 |
| 三个抑制请求中意外释放 | 0/3 | 0/3 |
| 游戏状态与识别消息相符 | 10/10 | 10/10 |
| 满足完整动作条件且游戏确认 | 4/10 | 8/10 |

[查看两轮逐项摘要和耗时](evidence/live-mac.json)。分类正确、按时完成和游戏实际执行分开统计。彩排空手题有 5 帧检出手。速发茈蓄力 766 毫秒，超过 620 毫秒的分界，游戏放出了满蓄茈。两题保留为未满足完整条件。两次均只取前十个请求，后续自由试招和挑战另计。重复练习与提示变化同时发生，无法据此单独归因或推断其他玩家的表现。


## 五、验证和复用

以下检查不会开启相机。完整版 Python 依赖见 [requirements.txt](requirements.txt)。C# 测试要求 .NET 8 SDK。以下命令分别验证 Python、协议和技能、近战连段、挑战逻辑。

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m unittest discover -s tests -t .
./tools/focus purple-check
./tools/focus melee-check
./tools/focus duel-check
```

- Python 测试会按条件跳过原始动作、本机图片或专用环境依赖项。`course.reproduce` 使用随仓库提供的派生特征，能够在没有私人记录的情况下训练三种模型。
- [历史固定清单](course/algorithm-v1.json) 对应 [旧版提交](https://github.com/StellaYin486/AI_final_asmt/tree/115155f9e75278d089d466b4d89870ae3762f408)。[旧时序复核](course/retrospective.py) 只适用于当时的代码及原始记录。正式版关键文件摘要另见 [自动版证据](evidence/auto-mac.json)。
- 连接仅绑定 `127.0.0.1:47654`。自动版按场次记录状态、判定和计数，保存在 `work/FocusQA.*/`。相机图像、逐帧关键点和声音均不写入自动版日志。打开背包、切出游戏和按 G 都不会把之前的结印带到下一次请求。
- 只用可信来源的模型和依赖。不要把运行目录、游戏素材、本机压缩包和日志推送到公开仓库。部署与本机打包说明见 [agents_readme.md](agents_readme.md)。Windows 真机尚未验收。
