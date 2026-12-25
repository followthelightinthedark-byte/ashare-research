# AlphaLens 下一步落地：Mock 后端 + Android Compose 工程骨架

> **最终个人产品口径（已实现）**：纯单机 Android，不接自建云端/电脑；手机联网直连公开行情，本地 Room/多因子/在线学习/预测偏差复盘/静态模型更新。
> 最新单机版 APK：`android-app/android/artifacts/app-debug.apk`（CI `#51831498607` 构建成功）。
> 早期 Mock 后端、WebSocket 后端、Render/云部署仅保留为研究/参考代码，不再是 App 运行依赖。

本文件记录设计稿之后的实际落地内容，避免与设计阶段 README 混淆。

## 已完成

### 1. 本地 Mock 后端（可运行、已测试）

- 路径：[backend/](backend/README.md)
- 零第三方依赖：Python 标准库 `ThreadingHTTPServer`；
- 已实现：`/v1/health`、`/v1/auth/device`、`/v1/market/overview`、`/v1/stocks/search`、`/v1/stocks/{code}/snapshot|bars|prediction`、`/v1/rankings`、`/v1/models/status`、`/v1/watchlist`、`/v1/alerts`、`/v1/stream/ticket`、`/v1/stream/sse`、`/v1/stream`（WebSocket）；
- 数据：`MockMarketProvider`（MOCK_DEMO，含 6 只示例股票、模型中心、自选/提醒内存状态、SSE 每 3 秒推送；盘中价格跳动会轻量修正分数/预期收益，模拟实时预测更新）；
- 实时适配：`LiveEastMoneyProvider`（`--provider eastmoney`）用东方财富公开快照/指数覆盖 Mock 行情；网络失败自动保留旧数据并标记 `stale`；
- 真实特征推理：`quant_provider.py`（`--provider quant`）用历史日线构建 `ashare` 特征，训练 Ridge + 动量（可选 LightGBM）并生成预测；内置小规模 walk-forward 验证并写入 `runtime.validation`；历史不足/网络失败自动回退演示分数；
- 状态持久化：`state_store.py` 用 SQLite 保存自选/提醒/通知 outbox/推送 token；`--state-db` 启用，重启后恢复；
- GitHub 推送：仓库已创建并推送至 https://github.com/followthelightinthedark-byte/ashare-research ；
- CI 构建：GitHub Actions `AlphaLens CI #51823255658` 成功（backend-tests + android-build）；artifact 已下载为 `android-app/android/artifacts/app-debug.apk`；
- Android 单元测试：`AlertRulesTest` + `ModelsTest`（纯 JVM，不依赖设备）；CI 的 `android-build` 先跑 `testDebugUnitTest` 再 `assembleDebug`；
- APK 校验：CI 额外运行 `aapt dump badging` 与 `apksigner verify --print-certs`，产物 `apk-info.txt` 作为 artifact `alphalens-apk-info` 上传；
- UI 自动化：独立手动 workflow `android-emulator.yml`（API 34 模拟器，`workflow_dispatch`）运行 `connectedDebugAndroidTest`；主 CI 不依赖模拟器，避免启动超时阻塞 APK 交付；
- 个人使用模式：`ServerConfig` + “我的”页服务器地址设置，手机无需重新打包即可填写电脑局域网后端地址；`start_personal.ps1` 自动打印手机应填地址并启动 `0.0.0.0:8000`；
- 仅手机+联网模式：新增 `PHONE_ONLY_DESIGN.md`、`cloud/Dockerfile`、`render.yaml`、`cloud/README.md`；App 内支持服务器地址 + 访问令牌；后端支持 `ALPHALENS_API_TOKEN` Bearer 鉴权；
- 纯单机算法/偏差分析设计：`ON_DEVICE_ALGORITHM_EVALUATION.md`；参考实现 `ashare/evaluation.py`（预测 vs 实际 bias/MAE/RMSE/方向准确率/区间覆盖/分组对比），测试 `tests/test_evaluation.py`；
- 在线学习/自动更新设计：`ONLINE_LEARNING_DESIGN.md`；参考实现 `ashare/online.py` 的 `OnlineRidge`（带遗忘因子 RLS、残差截断、状态序列化），测试 `tests/test_online.py`；
- 测试：`backend/tests/` 共 22 个测试全部通过（REST/SSE/WebSocket/实时适配器/推送分发/网关载荷/模型回测产物/真实特征推理/OpenAPI 契约/状态持久化/访问令牌鉴权）。

### 2. Android Compose 工程骨架（已接 Mock 后端）

- 路径：[android/](android/README.md)
- 技术栈：Kotlin 2.x、Jetpack Compose + Material 3、OkHttp、kotlinx.serialization；
- 页面：首页、榜单、个股详情（分时折线/预测/模型投票/因子贡献/风险标签）、自选、模型中心、我的；
- 网络：`AlphaLensApi` 对齐 `docs/api_spec.yaml`；模拟器默认访问 `http://10.0.2.2:8000/`；首页默认接入 `/v1/stream` WebSocket 实时流并自动重连（`MarketStream.kt` 保留 SSE 备选）；
- 缓存：Room 数据库 `alphalens.db` 保存最近市场概览/榜单，断网展示缓存 + “缓存/可能延迟”标识；前后台切换自动暂停/恢复 WebSocket；
- 提醒：`AlertEngine` + `AlertNotifier` 在前台 tick 到来时评估价格/评分/风险提醒并发送 Android 通知（Android 13+ 请求 `POST_NOTIFICATIONS`）；
- 后台兜底：服务端 `/v1/notifications/pending` 评估提醒并写入 outbox；Android `AlertWorker` 通过 WorkManager 每 15 分钟轮询、发通知并 ack；
- 推送发送器：`push_sender.py` 提供 `WebhookPushSender`（自建/第三方推送网关）与可选 `FcmHttpV1Sender`；发送成功后标记 `pushed`，轮询不再重复返回；
- Android FCM 骨架：`AlphaLensMessagingService` + `PushRegistrar` 获取/注册 token；未配置 Firebase 时自动降级到 WorkManager 轮询；
- 联调控制台：`prototype/live.html` 已用无头 Chrome 验证，连接本地 Mock 后端后 WebSocket 显示“WS 已连接”，指数/榜单/模型/提醒实时刷新；
- 发布加固：release/main 默认禁止明文流量，debug 通过 `src/debug/res/xml/network_security_config.xml` 仅放行 `10.0.2.2/127.0.0.1/localhost`；
- 合规包：`compliance/` 已提供风险揭示书、隐私政策、数据许可清单、发布检查清单、安全评审清单（均为待法务/运营填写的模板）。
- 构建流水线：`android/BUILD.md` + `android/build.ps1` + `.github/workflows/ci.yml`（GitHub Actions 自动跑后端测试与 `gradle assembleDebug` 并上传 APK artifact）。
- 首启合规：`ConsentScreen` + `ConsentStore` 在首次启动展示风险揭示/隐私摘要，勾选同意后进入；状态保存在本地。
- 模型评估产物：`train_model.py` 在合成面板上运行真实 Ridge/动量 walk-forward，`/v1/models/backtest` 提供指标，Android 模型中心展示 IC/RankIC/年化（明确标注合成数据）；
- 模型注册：`train_model.py` 支持 `--source synthetic|eastmoney`，将模型来源/状态/指标/产物登记到 `artifacts/registry.json`，`/v1/models/status` 返回 `registry`；
- 状态：加载/错误/空态/免责声明；详情页可调用“加入自选”“设置提醒”。

> 本环境未安装 Android SDK/Gradle，未在本机构建 APK；需在 Android Studio 中同步构建。Kotlin 代码按标准 Compose 结构编写，若遇依赖版本/API 差异，以 Android Studio 的提示为准。

## 快速联调

```powershell
cd C:\Users\dark\Documents\deepseek-harness\default-workspace\ashare-research\android-app

# 1) 启动 Mock 后端
python backend/server.py --port 8000

# 2) 另开终端验证
curl.exe http://127.0.0.1:8000/v1/health
curl.exe "http://127.0.0.1:8000/v1/rankings?horizon=1d&limit=3"

# 3) Android Studio 打开 android/ 目录，启动模拟器运行 app
```

## 下一步（按优先级）

1. **在 Android Studio 构建 debug APK**：同步 Gradle、修复可能的 Compose/依赖版本问题；在模拟器验证首页/榜单/详情/自选/模型中心。
2. **离线缓存扩展**：Room 已落地市场概览/榜单缓存；下一步扩展自选/预测缓存并完善数据库迁移策略。
3. **推送增强**：前台本地通知 + 服务端 outbox + WorkManager 轮询 + 推送发送器 + Android FCM 骨架已实现；下一步配置 `google-services.json` 或国内厂商 SDK 凭据并做真机推送验证。
4. **真实数据/模型**：用授权行情/财务/新闻 provider 替换 `MockMarketProvider`/`LiveEastMoneyProvider`；接入真实特征服务与模型服务，影子运行 4 周再灰度。
5. **合规与上架**：风险揭示、隐私政策、数据许可、推送文案、证券合规评审；MVP 不接实盘交易。
