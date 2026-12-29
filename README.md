# FocusProbe · 手势识别与实时战斗交互

如何把摄像头里的短暂动作变成游戏里的一次可靠操作？本项目从同一位玩家的手部关键点提取 24 维特征，训练五类起手分类器。按 **G** 开启识别，分类器与时序规则共同确认起手，后续动作决定蓄力、释放、控制或取消。所有推理都在本机运行。

**换电脑玩**　请把 [新电脑部署指南](agents_readme.md) 交给那台电脑上的 Agent。先核对授权资源，再准备可双击的 Mac 练习场。

**最快体验**　下载并解压仓库，在浏览器中打开 [手势分类实验台.html](手势分类实验台.html)。点「定位误判」，在下方选择一项特征并拖动滑杆，观察模型投票怎样改变。再切换到历史测试回放。浏览器实际计算 10 个一对一 RBF 判别函数，原标签只参与评分。此页可离线运行，无需相机、Python 或游戏。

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

[特征表](course/data/onsets-v1.json) 含 157 个动作窗口，每个动作取一个稳定首窗。A、B、C 分别来自日常距离、手稍远和调暗台灯，每批 30 项各保留 29 个训练样本。2 项缺少稳定窗，1 项形态存疑。V 是 30 项新时段验证。H 是 40 项已有测试，部署方案确定后只回放一次用于分析。类别为茈、赫、苍、无量空处与其他可见手势。空画面由前置条件拒绝。校准动作不进入模型。

在 H 的首窗上，SVM 分对 39/40。已知测试上的时序回放为 23/24 按时释放，不应释放的 16 项未误放，与纯规则结果相同。单次速发的锁定晚约 600 ms。以上数据来自同一个人，不支持推断其他玩家的准确率。重训与部署版在 157 个窗口上的预测一致仅用于检查复现。原始关键点未上传，因此按帧的时序结果在仓库中提供[汇总](evidence/results.json)，可独立重训的是三个起手分类器。

## 二、阅读代码与验证

| 问题 | 文件 |
|---|---|
| 特征、三类模型与训练 | [特征函数](gesture_lab/onset_model.py) · [分批复现](course/reproduce.py) · [权重](models/onset-v1/svm.joblib) |
| 关键点到锁定 | [个人模型](ai_backend/personal_model.py) · [时序判定](gesture_lab/joint.py) · [冻结清单](course/algorithm-v1.json) |
| 实时预览与输出 | [相机](ai_backend/camera.py) · [手部检测](ai_backend/vision.py) · [事件通道](ai_backend/gesture_link.py) · [课程面板](course/panel.py) |
| 游戏接收与战斗 | [消息读取](FocusProbe/PracticeBridge.cs) · [主线程结算](FocusProbe/PracticeTrial.cs) · [战斗规则](FocusProbe/StrikeRules.cs) · [Boss](RoofDuel/) |
| 可靠性与复核 | [部署测试](tests/test_personal_model.py) · [事件核对](course/audit.py) · [核对用例](tests/test_course_audit.py) |

完整 Python 依赖包含本机相机预览和测试所需的图像库。以下测试不启动摄像头。缺少本机原始训练录制时，依赖这些文件的测试会按条件跳过。

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m unittest discover -s tests -t .
```

独立 C# 逻辑测试需要 .NET 8 SDK，版本参见 [global.json](global.json)。命令在 macOS 的 Bash 中运行。若来自网页上传的文件没有可执行位，可先执行 `chmod +x tools/focus *.command`。

```sh
./tools/focus purple-check
./tools/focus melee-check
./tools/focus duel-check
```

## 三、在项目 Mac 上联动游戏

游戏部分以 macOS 单机为目标。需已安装并启动过的正版 Terraria、tModLoader 2026.10.3.1、Steam、Xcode 命令行工具、.NET SDK 8.0.428、上述完整 Python 环境及本机演示资源。优先使用 `.tools/dotnet/dotnet`，也可使用 PATH 中的 dotnet。Steam 库不在默认位置时，将环境变量 `TMLHome` 指向含 `tMLMod.targets` 的安装目录。

1. 将作者本地的 `游戏演示资源.zip` 解压并按目录合并到项目根目录，保留 `FocusProbe/Assets/` 和各模组图集。此包仅在本机演示，仓库不附动画配音、图像或游戏文件。前两节可以独立运行。
2. 从 Google 官方获取 [Hand Landmarker 模型](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task)，放到 `models/hand_landmarker.task`。运行 `.venv/bin/python tools/check_env.py` 校验模型、空白帧与运行环境。
3. 退出其他 tModLoader 窗口。双击 [课程联测.command](课程联测.command) 可按顺序完成十题。若要自由演示，双击 [课程拍摄.command](课程拍摄.command) 可打开带有真实预测和状态提示的练习场，另开离线实验台。该入口不录音、不录像。首次需要系统相机访问许可。内置相机仅用于取景，按 G 才启动识别。预览镜像，左右按实际手别。联测生成独立工作目录，不覆盖个人世界。详见[十轮联测](课程联测.md)。
4. 左手竖食指再转腕发赫，捏合再张手发茈。右手握拳再张掌控制苍，交叉或并拢双指持续结印展开领域。左键攻击，V 切换近远程，K 进入挑战。需要降低闪光时输入 `/focusfx low`。退出整个游戏后自动核对各轮事件。
5. 使用 `FOCUS_ONSET=rule ./tools/focus gesture-range` 启动纯规则对照。普通练习默认 SVM。课程版禁止静默退回规则。

## 四、Mac 真人联测

同一人完成两次十题。第二次在取景面板中增加分步提示，包括苍的回正反馈与领域的保持倒计时。[提示模块](course/cues.py) 只读取状态。[八项测试](tests/test_course_cues.py) 核对了实际锁定类别显示、计时、控向和自由演示时的行为。分类器、时序规则和评分条件保持不变。

| 核对内容 | 初次联测 | 分步提示彩排 |
| --- | ---: | ---: |
| 目标类别成功释放 | 5/7 | 7/7 |
| 三个抑制请求中意外释放 | 0/3 | 0/3 |
| 游戏状态与识别消息相符 | 10/10 | 10/10 |
| 满足完整动作条件且游戏确认 | 4/10 | 8/10 |

[查看两轮逐项摘要和耗时](evidence/live-mac.json)。分类正确、按时完成和游戏实际执行分开统计。彩排空手题有 5 帧检出手。速发茈蓄力 766 毫秒，超过 620 毫秒的分界，游戏放出了满蓄茈。两题保留为未满足完整条件。两次均只取前十个请求，后续自由试招和挑战另计。重复练习与提示变化同时发生，无法据此单独归因或推断其他玩家的表现。

## 五、实验边界和材料

- 仅通过 `127.0.0.1:47654` 传递本轮编号、状态、技能、时间和操控值。按键、瞄准与伤害结算归游戏处理。开局提示不进入分类器。相机图像不入库、不上传。
- [固定版本](course/algorithm-v1.json) 同时记录 5 份本机实验文件的摘要。完整时序复核依赖作者本机保留的关键点和这些记录。[特征导出](course/prepare_features.py)、[开发回放](course/compare.py) 和 [历史回放](course/retrospective.py) 只在有上述材料时运行。
- [第三方来源与许可](SOURCES.md) 包含依赖、资源边界和 AI 辅助说明。此为单人课程项目。派生特征和模型仅供课程评阅，请勿公开或转发。
