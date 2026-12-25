# AlphaLens 系统架构设计

## 1. 总体架构

```text
┌──────────────────────────── Android App ────────────────────────────┐
│ Jetpack Compose UI  │  ViewModel / StateFlow  │  Repository          │
│ Vico 图表           │  Hilt DI                │  Room / DataStore    │
│ WebSocket / SSE     │  Retrofit / OkHttp      │  WorkManager / Push  │
└───────────────┬───────────────────────────────┬─────────────────────┘
                │ HTTPS / WSS                   │ FCM / 厂商推送
                ▼                               ▼
┌────────────────────────── API Gateway / BFF ─────────────────────────┐
│ 鉴权、限流、灰度、协议转换、WebSocket 网关、请求追踪                   │
└───────┬───────────────────┬──────────────────┬───────────────────────┘
        │                   │                  │
        ▼                   ▼                  ▼
┌──────────────┐   ┌────────────────┐   ┌─────────────────────────────┐
│ Quote Service│   │ Feature Service│   │ Signal / Prediction Service  │
│ 行情快照/分时│   │ 在线特征/离线  │   │ 模型编排、集成、解释、风控     │
└──────┬───────┘   └───────┬────────┘   └──────────────┬──────────────┘
       │                   │                           │
       ▼                   ▼                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│ Kafka / Redpanda：md.snapshot、md.bars.1m、md.bars.5m、features、    │
│ predictions、alerts、audit                                           │
└───────┬───────────────────┬──────────────────┬──────────────────────┘
        ▼                   ▼                  ▼
┌──────────────┐   ┌────────────────┐   ┌─────────────────────────────┐
│ Redis        │   │ ClickHouse     │   │ Model Serving               │
│ 热行情/特征  │   │ 行情/预测/特征 │   │ ONNX Runtime / Triton       │
│ 信号缓存     │   │ 历史分析       │   │ GBDT / 线性 / 深度 / Kronos │
└──────────────┘   └────────────────┘   └──────────────┬──────────────┘
                                                       │
┌──────────────────────────────────────────────────────▼──────────────┐
│ PostgreSQL：用户、自选、提醒、模型注册元数据、审计；S3/MinIO：模型/报告 │
│ MLflow：实验/模型版本；Prometheus/Grafana/OpenTelemetry：监控追踪      │
└─────────────────────────────────────────────────────────────────────┘
        ▲
        │ 行情商 / 新闻 / PIT 财务 / 事件
┌───────┴─────────────────────────────────────────────────────────────┐
│ Licensed Market Data：Level-1/Level-2、分钟线、公告新闻、PIT 财务      │
└─────────────────────────────────────────────────────────────────────┘
```

核心思想：**Android 端只消费服务端的“行情快照 + 预测结果 + 解释 + 风险标签”**；所有重计算、模型版本、数据许可与一致性都在服务端完成。

## 2. Android 客户端架构

### 2.1 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 语言 | Kotlin 2.x | Coroutines + Flow |
| UI | Jetpack Compose + Material 3 | 单 Activity、Composable 页面；深色优先 |
| 架构 | MVVM + UDF/MVI | `UiState` 单向数据流；`StateFlow` |
| DI | Hilt | 模块化、测试可替换 |
| 网络 | Retrofit + OkHttp + Kotlinx Serialization | REST + WebSocket；连接复用 |
| 本地存储 | Room + DataStore + EncryptedSharedPreferences | 自选、提醒、缓存、token |
| 图表 | Vico（Compose）或 MPAndroidChart | 分时/K 线/IC 曲线；按需引入 |
| 后台 | WorkManager | 盘前刷新、缓存清理、非实时同步 |
| 推送 | FCM + 国内厂商通道（华为/小米/OPPO/vivo，或个推/UniPush） | 国内设备到达率 |
| 监控 | Crashlytics 或 Bugly + 自建埋点 | 崩溃、ANR、关键链路 |
| 构建 | Gradle KTS、Version Catalog、Baseline Profile | 启动/滚动性能 |

版本基线：`minSdk 26`（Android 8.0，覆盖绝大多数在网设备）、`targetSdk/compileSdk 35`、Kotlin 2.x、Compose BOM 与 Material 3。

### 2.2 模块划分

```text
:app
:core:model          纯 Kotlin 数据模型（Stock、Prediction、ModelStatus…）
:core:network        Retrofit API、WebSocket、拦截器、证书固定、错误映射
:core:database       Room DAO、实体、迁移；离线缓存
:core:datastore      DataStore、加密 token、用户偏好
:core:designsystem   颜色/字体/组件/图表封装；红涨绿跌
:core:common         时间、金额/百分比格式化、涨跌停/交易时段工具
:feature:home        首页
:feature:rank        榜单/筛选/搜索
:feature:detail      个股详情、预测解释、新闻
:feature:watchlist   自选/分组/提醒
:feature:model       模型中心、版本说明
:feature:profile     我的/设置/合规
```

### 2.3 数据流

```text
Compose Screen
  ↑ UiState (StateFlow)
ViewModel
  ↑ Flow
Repository
  ├─ RemoteDataSource（Retrofit / WebSocket）
  ├─ LocalDataSource（Room / DataStore）
  └─ RealtimeCoordinator（连接、重连、去重、背压、stale 标记）
```

关键实现：

- **离线优先**：进入页面先展示 Room 缓存，再合并网络结果；缓存带 `asOf`/`source`/`stale`。
- **WebSocket 连接**：单连接多主题（quotes、predictions、market、alerts）；指数退避重连（1s→2s→4s→…→30s，加抖动）；App 退后台 30s 后断开，回前台恢复。
- **背压**：行情只保留最新快照；预测只保留最新版本；UI 以 3s/30s 合并刷新，避免每 tick 重组。
- **Stale 提示**：超过阈值（行情 10s、预测 5min）在顶部显示“数据延迟/重连中”，不静默展示旧值。
- **电量**：交易时段前台才高频；非交易时段停止轮询；WorkManager 负责盘前批量刷新。
- **深链**：`alphalens://stock/600519`、`alphalens://rank?horizon=1d`，支持推送跳转。

### 2.4 关键界面实现

- 首页：`LazyColumn` + `HorizontalPager` 指数卡；Top 信号列表用稳定 key。
- 详情：分时图用 Canvas/Vico；预测卡用 `AnimatedContent` 展示分数变化；SHAP 用横向条形图。
- 榜单：`LazyColumn` + 粘性筛选栏；本地缓存 200 条；滚动分页。
- 自选：`Room` 本地先写入，后台同步；失败重试与冲突合并（以服务端 updated_at 为准）。
- 推送：只推送“事件/阈值触发”，不推送“立即买入”；通知文案必须含“研究信号，不构成投资建议”。

### 2.5 安全与隐私

- 全站 HTTPS/WSS；正式包启用证书固定（备份 pin，支持轮换）。
- Token 放 `EncryptedSharedPreferences`/DataStore；不写日志；设备绑定与刷新 token 轮换。
- 证书固定失败/模拟器/root 仅做风险提示（不强制封禁，避免误伤）。
- 埋点不采集通讯录/位置/相册；手机号加密存储；提供注销、导出、删除。
- 截屏保护仅用于可选“隐私模式”，默认不启用，避免影响分享。

## 3. 后端服务划分

| 服务 | 职责 | 关键点 |
|---|---|---|
| API Gateway/BFF | 鉴权、限流、聚合、协议转换、WebSocket 网关 | 按用户/设备限流；BFF 聚合首页数据，减少 App 请求数 |
| Auth/User | 登录、设备、token、偏好、自选/提醒 | 手机号/一键登录；最小化数据 |
| Quote Service | 行情接入、快照、分时/K 线、指数、市场状态 | 多源热备；延迟/缺口检测；停牌/复牌状态 |
| Feature Service | 离线批量特征、在线增量特征、特征版本 | 离线/在线一致性校验；特征 TTL；防泄漏 |
| Model Serving | 模型加载、批量/单股推理、版本路由 | ONNX/Triton；CPU/GPU 池；超时/熔断 |
| Signal Service | 多模型集成、置信度、风险闸门、解释聚合 | 动态权重；模型分歧；降级策略 |
| Alert Service | 规则/阈值/事件检测、去重、推送 | 规则引擎；用户级限流；通知文案合规 |
| Model Monitor | 实时 IC、延迟、覆盖率、漂移、告警 | 影子/灰度；自动降级/回滚 |
| Backtest Service | 离线回测、归因、报告 | 与生产同标签/成本口径；防止研究/生产不一致 |
| Data Governance | 主数据、PIT、质量门禁、许可元数据 | 数据源/版本/哈希可审计 |

## 4. 实时数据链路

### 4.1 数据源

- **生产环境**：持牌/授权 Level-1 或 Level-2 行情、分钟线、公告新闻、PIT 财务；与数据商签订展示/转发许可。
- **原型环境**：可用 AkShare/东财快照做内部验证，但不得对公网 App 转发；原型界面明确“示例/延迟数据”。
- **基本面/事件**：Tushare/RQData/CSMAR/巨潮；按公告日/发布时间入库，保留版本。

### 4.2 流式链路

```text
行情商 → 接入网关（协议适配/去重/校验）
   → Kafka md.snapshot / md.bars.1m / md.bars.5m / md.orderbook
   → Flink/Bytewax/Async Python 作业
       ├─ 实时行情快照 → Redis（hash: quote:{code}）+ ClickHouse
       ├─ 1m/5m bar 聚合 → Redis + ClickHouse
       └─ 增量特征 → Redis（hash: feat:{code}:{version}）
   → 推理调度器（每 30s/1m/5m）
       ├─ Tier0 全市场：Ridge + LightGBM（CPU，批量）
       ├─ Tier1 Top300：CatBoost/TCN（CPU/GPU）
       └─ Tier2 Top50/自选：TRA/Kronos（GPU/按需）
   → Signal Service：集成/置信度/风险闸门/解释
       → Redis 最新信号 + Kafka predictions
   → WebSocket Gateway → Android App
       → Alert Service（规则/事件）→ 推送
```

### 4.3 刷新节奏

| 内容 | 盘前 | 连续竞价 | 午休 | 盘后 |
|---|---|---|---|---|
| 行情快照 | 08:30 快照 | 3s | 停止/低频 | 15:30 收盘快照 |
| 1 分钟 K | — | 每 1m | — | 盘后补全 |
| 全市场预测 | 08:30 批量 | 30s | 暂停 | 15:30 复盘版 |
| 重点池预测 | 08:30 | 10–30s | 暂停 | 按需 |
| 风险/事件 | 盘前 | 实时 | 公告驱动 | 盘后 |
| 模型监控 | 盘前 | 1m 聚合 | 低频 | 日终报告 |

### 4.4 时延预算（目标）

| 环节 | P50 | P95 |
|---|---:|---:|
| 行情商 → 接入 | 100ms | 500ms |
| Kafka → 特征 | 30ms | 100ms |
| 特征 → 推理（Tier0） | 20ms | 80ms |
| 集成/风控/解释 | 10ms | 40ms |
| 网关 → App 网络 | 100ms | 300ms |
| **端到端（不含行情商自身）** | **< 500ms** | **< 1.5s** |

> 若使用 Kronos/TRA 等重模型，不承诺 30s 内全市场重算；采用分层推理/缓存/按需计算，并在 UI 标注“模型版本/计算时间”。

## 5. 数据存储

| 存储 | 数据 | TTL/保留 |
|---|---|---|
| Redis | 最新行情、最新预测、在线特征、会话/限流 | 行情 1–5 分钟；预测 1 天；特征按版本 |
| ClickHouse | 行情历史、分钟线、预测历史、特征快照、模型指标 | 热 1 年，冷归档 |
| PostgreSQL | 用户、设备、自选、提醒、模型注册元数据、审计 | 长期；PII 加密 |
| S3/MinIO | 模型文件、回测报告、训练数据快照、日志归档 | 按合规策略 |
| Kafka | 实时流、事件总线 | 3–7 天，按 topic |
| MLflow | 实验、模型版本、指标、artifact | 长期 |

分区建议：ClickHouse 按 `trade_date` 月分区 + `code` 排序键；预测表按 `prediction_date`/`model_id` 分区；特征表按 `feature_version` 隔离。

## 6. 可靠性与降级

| 故障 | 检测 | 降级 |
|---|---|---|
| 行情断流 | 心跳/最新时间戳 > 5s | App 顶部“行情延迟”；预测标记“基于旧数据”；暂停提醒 |
| 模型超时/错误 | 推理 P95 > SLA、错误率 > 1% | 跳过该模型，权重重新归一；必要时只用 Ridge 基线 |
| 模型漂移 | 实时 RankIC < 阈值、PSI > 阈值 | 降级为 Shadow/观察；人工复核；自动回滚上一版本 |
| 预测/行情不一致 | 时间戳/版本校验失败 | 丢弃预测，展示“暂无最新预测” |
| 网关/网络 | 连接失败/超时 | 指数退避重连；展示缓存 + stale 标识 |
| 推送失败 | 回执/到达率 | 站内消息兜底；多厂商通道 |

原则：**宁可显示“暂无/延迟”，也不展示伪实时数据。**

## 7. 可观测性

- Metrics：行情延迟、消息积压、推理延迟/错误率、预测覆盖率、WebSocket 连接数、推送到达率、端到端时延。
- Logs：结构化 JSON，trace_id/request_id/user_id（脱敏）；敏感字段不落日志。
- Traces：OpenTelemetry，覆盖“行情→特征→推理→推送→App 展示”。
- 模型监控：滚动 IC/RankIC、分组收益、特征 PSI、预测分布、模型分歧度、置信度校准。
- 告警：PagerDuty/飞书/钉钉；按严重级别。

## 8. 部署与 CI/CD

- 容器化：Docker + Kubernetes（或单机 Docker Compose 用于 MVP）。
- 环境：dev/staging/prod；数据源 mock/回放（录制真实行情用于回归）。
- 模型发布：MLflow 注册 → Shadow（只记录不展示）→ Canary（5% 用户/股票）→ 全量；自动回滚。
- Android 发布：Gradle 多 flavor（dev/staging/prod）、内部测试/灰度/应用商店；Play 内测或国内应用市场。
- 测试：
  - 单元：标签/特征/集成权重/风险闸门/格式化；
  - 契约：OpenAPI/Pact；WebSocket 消息 schema；
  - 回放：用录制行情回放，验证预测/延迟/降级；
  - UI：Compose 测试 + 截图测试；真机弱网/后台/推送。

## 9. 安全与合规

- 数据许可：行情/新闻/财务数据合同、展示范围、缓存/转发限制；保留数据来源元数据。
- 用户合规：风险揭示、适当性提示、无收益承诺、无个性化买卖指令；推送文案审核。
- 隐私：PIPL/个保法；最小化、加密、删除/导出、第三方 SDK 清单。
- 审计：模型版本、预测历史、推送内容、数据源版本可追溯。
- 交易边界：MVP 不接实盘；后续券商合作需持牌与法律评审。
