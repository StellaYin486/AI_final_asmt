# 材料来源与复现实验边界

## 数据和模型

- 作者在同一台 Mac 上自行完成全部动作。五批依次为 30、30、30、30、40 个动作，另有各批校准。按批次保留边界，未将相邻视频帧拆到不同集合。原相机画面未纳入数据集，逐帧关键点与游戏日志留在本机。仓库仅包含重新编号的组别、动作编号、任务类别和 24 项数值特征。作者公开这些派生特征和训练后的个人模型，用于课程评阅与实验复核。未取得额外授权的材料不随仓库分发。
- [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) 负责提供手别和 21 个手部关键点。[Python 使用说明](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python) · [框架许可 Apache 2.0](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE) · [Google 手部跟踪模型卡](https://storage.googleapis.com/mediapipe-assets/Model%20Card%20Hand%20Tracking%20%28Lite_Full%29%20with%20Fairness%20Oct%202021.pdf)。模型卡列明 Apache 2.0。任务权重另从官方获取，项目未重训该部分，也未把任务包放入代码库。
- 自训练部分采用 [scikit-learn](https://github.com/scikit-learn/scikit-learn/blob/main/COPYING) 提供的逻辑回归、[RBF SVC](https://scikit-learn.org/stable/modules/generated/sklearn.svm.SVC.html) 和随机森林，采用 BSD-3-Clause 许可的实现。模型产物仅使用作者的训练动作。五个类别包含一个拒识类。

## 软件与游戏

- [NumPy](https://numpy.org/doc/stable/license.html)、[SciPy](https://github.com/scipy/scipy/blob/main/LICENSE.txt)、[joblib](https://github.com/joblib/joblib/blob/main/LICENSE.txt) 主要采用 BSD 系列许可。OpenCV 主项目采用 [Apache 2.0](https://opencv.org/license/)，Pillow 采用 [MIT-CMU](https://pillow.readthedocs.io/en/stable/about.html#license)。具体版本见依赖表，各包内附第三方组件的许可另行适用。
- 游戏宿主为 [Terraria](https://terraria.org/) 的授权本地副本。[tModLoader](https://github.com/tModLoader/tModLoader) 框架采用 [MIT 许可](https://github.com/tModLoader/tModLoader/blob/stable/LICENSE)。游戏客户端、安装目录、玩家信息、世界和预编译模组均不在本仓库。
- 战斗内容参考《咒术回战》的角色与动作。演示用图像、台词和视听材料留在本机。模组使用者需自行具备相应资源使用权限，仓库没有对相关作品作再授权。音效、台词均与手势分类、判定和评估无关。核心实验和离线网页不依赖这些素材。

- 公开游戏演示由 [demo_skin.py](tools/demo_skin.py) 在安装时按尺寸计算像素图、渐变及噪声脉冲。字体仅在本机按路径调用，不分发系统字体文件。未包含本机演示图集、角色台词、游戏文件或任何第三方音乐。公开版采用独立的几何演示外观。
- 启动后仅在本机传递手势事件。游戏、Steam 和 tModLoader 自身的网络行为由相应宿主控制。离线分类实验不连接这些宿主。

## AI 使用与人工核对

项目由一名学生独立承担。作者设计手势、战斗交互和体验标准，采集动作并进行多轮真人操作，指出手掌方向、镜像、释放失败、并指容错与特效节奏等问题。使用 ChatGPT / Codex 协助资料查找、程序实现、实验脚本、回放分析、自动测试与说明整理。DeepSeek Harness 参与早期视觉试制，生成式图像工具辅助本机美术。关键点投影的初筛由 Codex 辅助，作者未逐帧核准每一个训练窗。报告区分真人采集、历史回放与脚本驱动的游戏验证。
