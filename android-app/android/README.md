# AlphaLens 单机版 Android App

纯 Android 单机、不接自建云端、不依赖电脑。手机联网直接访问公开行情接口；预测、特征、缓存、在线学习、偏差复盘全部在手机本地完成。

> 最新 debug APK：`artifacts/app-debug.apk`。GitHub Actions `AlphaLens CI` 自动跑后端/工具包测试、Android JVM 单测、构建 APK 并校验元数据/签名。

## 使用

1. 手机安装 `artifacts/app-debug.apk`（允许未知来源）；
2. 首次启动同意风险揭示/隐私摘要；
3. 手机联网后进入首页，App 自动拉取全 A 快照并在本地打分；
4. 无需填写服务器地址/token；无云端依赖。

## 已实现（单机版）

- **直连行情**：`EastMoneyDirect.kt` 直连东方财富公开快照/日 K/指数接口，分页拉全 A 快照；
- **本地多因子**：`LocalQuantEngine.kt` 计算动量/反转/估值/流动性/规模/低波，Ridge 线性组合 + 动量/价值/流动性投票，输出分数、预期收益、置信度、因子贡献、风险标签；
- **本地仓库**：`LocalRepository.kt` 负责全市场刷新、榜单、个股预测、自选、提醒、本地预测快照与到期评估；
- **Room**：`CacheDatabase.kt` 保存市场概览/榜单缓存、本地预测快照/实际结果、在线模型状态；
- **在线学习**：`OnlineRidge.kt` 带遗忘因子 RLS；到期后 `evaluatePending` 用预测时保存的特征 + 实际收益更新线性模型；
- **预测偏差复盘**：“我的”页展示已到期样本数、平均偏差、MAE、方向准确率；`LocalPredictionEntity` 保存预测/实际/偏差；
- **模型自动更新**：`ModelUpdater.kt` + `ModelUpdateWorker.kt` 每 24h 从公开 GitHub raw `android-app/models/manifest.json` 检查权重，SHA-256 校验后热更新；失败保持旧模型；
- **本地提醒**：`AlertEngine.kt` + `AlertNotifier.kt`；前台 15 秒轮询，后台 `AlertWorker` 15 分钟刷新/评估；无云端推送；
- **首启合规**：`ConsentScreen.kt` + `ConsentStore.kt`；
- **页面**：首页、榜单、个股详情、自选、模型中心、我的（含预测复盘/模型更新）。

## 目录（核心）

```text
app/src/main/java/com/alphalens/app/
├─ MainActivity.kt
├─ data/
│  ├─ EastMoneyDirect.kt      # 直连公开行情
│  ├─ LocalQuantEngine.kt     # 本地多因子评分
│  ├─ LocalRepository.kt      # 本地仓库/预测/复盘/自选/提醒
│  ├─ OnlineRidge.kt          # 手机本地 RLS 在线学习
│  ├─ ModelUpdater.kt         # 静态 manifest 更新/哈希校验
│  ├─ ModelUpdateWorker.kt    # 24h 更新
│  ├─ CacheDatabase.kt        # Room v2（缓存/预测/在线模型）
│  ├─ AlertEngine.kt / AlertNotifier.kt / AlertWorker.kt
│  └─ Models.kt
└─ ui/AlphaLensApp.kt + ConsentScreen.kt
```

## 说明与边界

- 公开行情接口无 SLA，可能出现限流/字段变化；失败时回退 Room 缓存并显示 stale；
- 当前为手机本地多因子/线性在线学习模型，不是生产级 GBDT/深度学习；后续可导出 ONNX/TFLite 小模型；
- 模型更新只下载声明式 JSON 权重（当前），不下载可执行代码；
- 旧的后端/云端/WebSocket 代码保留为研究参考，不再是 App 运行依赖；
- 个人学习研究，不构成投资建议，不接实盘；
- 构建指南见 [BUILD.md](BUILD.md)。

## 构建与测试

CI：`.github/workflows/ci.yml`。本地 Android Studio 打开本目录即可；JVM 单测 `AlertRulesTest`、`ModelsTest`；另有手动 `android-emulator.yml`。
