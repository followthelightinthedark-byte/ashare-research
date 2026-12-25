# AlphaLens Android MVP（Jetpack Compose 工程骨架）

本目录是 Android 客户端工程骨架：Kotlin + Jetpack Compose + Material 3 + OkHttp + kotlinx.serialization。它通过 `docs/api_spec.yaml` 对应的 REST API 读取本地 Mock 后端数据，展示首页、榜单、详情、自选、模型中心。

> 本机未安装 Android SDK/Gradle，但 GitHub Actions 已成功构建 debug APK：`artifacts/app-debug.apk`（artifact `alphalens-debug-apk`）。也可在 Android Studio 中打开本目录同步构建。后端已在本机通过 22 个测试。

## 运行

1. 启动 Mock 后端：

```powershell
cd C:\Users\dark\Documents\deepseek-harness\default-workspace\ashare-research\android-app
python backend/server.py --port 8000
```

2. Android Studio 打开 `android-app/android/`，等待 Gradle Sync。
3. 启动 Android 模拟器（API 26+），Run `app`。
4. 模拟器通过 `http://10.0.2.2:8000/` 访问宿主机后端；真机改 `app/build.gradle.kts` 的 `API_BASE_URL` 为宿主机局域网 IP。

完整构建方式（Android Studio / 命令行 / GitHub Actions）见 [BUILD.md](BUILD.md)。

## 已实现页面/能力

- **首页**：指数横向卡片、模型状态条、Top 信号列表、错误/加载/免责声明状态；默认接入 `/v1/stream` WebSocket 实时流（`MarketSocket.kt`，失败 3 秒退避重连；`MarketStream.kt` 保留 SSE 备选），并用 Room 缓存最近一次市场概览/榜单，断网时展示缓存 + “缓存/可能延迟”标识；前后台切换时自动暂停/恢复实时流。
- **榜单**：1D/5D/20D 切换，调用 `/v1/rankings`。
- **详情**：调用 `/snapshot`、`/bars`、`/prediction`；展示分时折线、预测分数、预期区间、置信度、模型投票、因子贡献、风险标签；可“加入自选”“设置提醒”。
- **自选**：调用 `/v1/watchlist`，展示快照与预测摘要，支持刷新。
- **模型中心**：调用 `/v1/models/status`，展示模型状态/权重/IC/延迟；并展示 `/v1/models/backtest` 的合成数据 walk-forward 指标（Ridge/动量）。
- **我的**：静态合规/设置页。
- **我的 → 后端服务器地址**：可填写电脑局域网地址（如 `http://192.168.1.100:8000`）并保存，返回首页后 WebSocket 使用新地址；无需重新打包。
- **首启合规**：`ConsentScreen.kt` + `ConsentStore.kt` 首次启动展示风险揭示/隐私摘要，勾选同意后进入并本地记录。
- **本地提醒**：`AlertEngine.kt` 在 WebSocket tick 到来时评估价格/评分/风险提醒，`AlertNotifier.kt` 发送 Android 通知；`POST_NOTIFICATIONS` 权限在 Android 13+ 启动时请求。`AlertWorker.kt` 用 WorkManager 每 15 分钟轮询服务端 outbox 作为后台兜底；秒级离线推送仍需 FCM/国内厂商通道。
- **服务端推送**：后端已提供 `--push-gateway` / `--fcm-service-account` 发送器；Android 端 `AlphaLensMessagingService.kt` + `PushRegistrar.kt` 已接入 FCM 依赖与 token 注册，未配置 `google-services.json`/Google 服务时自动降级到 WorkManager 轮询。

## 目录

```text
app/src/main/java/com/alphalens/app/
├─ MainActivity.kt
├─ data/
│  ├─ Models.kt          # @Serializable 数据模型，对齐 API
│  ├─ AlphaLensApi.kt    # OkHttp + kotlinx.serialization 网络层
│  ├─ MarketSocket.kt    # WebSocket 实时流（默认）
│  ├─ MarketStream.kt    # SSE 备选
│  ├─ CacheDatabase.kt   # Room 数据库/DAO
│  ├─ LocalCache.kt      # 缓存读写封装
│  ├─ AlertEngine.kt     # 本地提醒评估
│  ├─ AlertNotifier.kt   # Android 通知渠道/发送
│  ├─ AlertWorker.kt     # WorkManager 后台轮询 outbox
│  ├─ AlphaLensMessagingService.kt # FCM 入口（可选）
│  └─ PushRegistrar.kt   # 设备 ID / push token 注册
└─ ui/
   ├─ AlphaLensApp.kt    # Compose 页面与状态
   └─ theme/Theme.kt     # 深色 Material 3 主题
```

## 说明

- 网络层当前用 OkHttp 直接调用，方法签名与 Retrofit 版本可一一对应；生产版建议加拦截器、token 刷新、证书固定、WebSocket/SSE 重连与离线缓存。
- 离线缓存为 Room 数据库 `alphalens.db`（`CacheDatabase.kt` + `LocalCache.kt`）；首次无缓存且后端未启动时展示错误卡片与启动提示。
- 真正启用 FCM：在 Firebase Console 创建 Android 应用 `com.alphalens.app`，下载 `google-services.json` 放到 `app/`，并在 Gradle 中加入 `com.google.gms.google-services` 插件；国内设备建议改用华为/小米/OPPO/vivo/个推 SDK 并复用 `PushRegistrar` 与 `AlertNotifier`。
- release/main 默认禁止明文流量；debug 通过 `src/debug/res/xml/network_security_config.xml` 仅放行 `10.0.2.2/127.0.0.1/localhost` 访问本地 Mock 服务；生产 release 必须 HTTPS/WSS。
- 所有数据为 MOCK_DEMO；不提供个性化投资建议、不承诺收益、不执行实盘交易。
- 合规模板见 `../compliance/`（风险揭示、隐私政策、数据许可、发布与安全清单）。
- JVM 单元测试：`app/src/test/.../AlertRulesTest.kt`、`ModelsTest.kt`；CI 执行 `gradle testDebugUnitTest assembleDebug`。
- 在线学习与模型自动更新设计见 `../ONLINE_LEARNING_DESIGN.md`。
