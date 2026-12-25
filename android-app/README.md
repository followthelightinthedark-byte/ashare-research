# AlphaLens：Android 多模型 A 股实时预测终端（设计稿）

本目录是基于上一阶段《A 股全市场数据与预测算法调研》的产品与技术设计，不是已上架的 APK。设计目标：在 Android 上提供 **实时行情 + 多模型预测 + 可解释信号 + 风险监测 + 自选/提醒**，并把“可靠”落到数据、模型、系统、合规四个层面。

## 交付物

| 文件 | 内容 |
|---|---|
| [prototype/index.html](prototype/index.html) | 可直接用浏览器打开的交互原型：首页、榜单、个股详情、模型中心、我的 |
| [docs/PRD.md](docs/PRD.md) | 产品需求文档：定位、用户、功能清单、页面规格、非功能需求、验收指标、版本计划 |
| [docs/architecture.md](docs/architecture.md) | 系统架构：Android 分层、后端服务、实时链路、存储、时延预算、安全、可观测性 |
| [docs/algorithm_design.md](docs/algorithm_design.md) | 算法设计：预测目标、模型矩阵、动态集成、可靠性门禁、训练/推理、漂移监控、防泄漏 |
| [docs/api_spec.yaml](docs/api_spec.yaml) | OpenAPI 3.0 接口契约：行情、预测、榜单、自选、提醒、模型状态、WebSocket 票据 |
| [docs/schema.sql](docs/schema.sql) | 核心数据库 DDL：证券主数据、行情、预测、模型版本、用户自选/提醒、审计 |
| [docs/ui_wireframes.md](docs/ui_wireframes.md) | 页面线框与交互说明（与交互原型对应） |

## 快速预览

直接用浏览器打开：

```text
ashare-research/android-app/prototype/index.html
```

原型完全离线、无外部依赖；所有行情/预测数字均为**示例数据**，仅用于展示交互与信息层级，不代表真实行情或收益。

原型预览（由无头 Chrome 渲染）：

| 首页 | 个股详情 | 模型中心 |
|---|---|---|
| ![首页](prototype/screenshot-home.png) | ![个股详情](prototype/screenshot-detail.png) | ![模型中心](prototype/screenshot-model.png) |

也支持 URL hash 直达页面：`index.html#rank`、`index.html#detail/600519`、`index.html#model`、`index.html#watch`、`index.html#profile`。

## 一句话产品定义

**AlphaLens 不是“荐股软件”，而是把多模型横截面预测、可解释因子、实时行情和风险闸门放在同一块 Android 屏幕上的研究终端。**

核心原则：

1. **实时不等于实时赚钱**：行情 3 秒刷新、预测 30 秒刷新，但 A 股 T+1、涨跌停、停牌、做空受限必须进入标签与回测。
2. **多模型不是堆模型**：每个模型必须通过 walk-forward、4 周影子运行、实时 IC/延迟/覆盖率门禁，才有资格进入集成。
3. **默认展示不确定性**：每个预测都有置信度、模型分歧、风险标签、数据时间戳；低置信时明确降级为“观察”。
4. **移动端只做展示与交互**：重计算全部在服务端，Android 端不跑大模型，保证一致性、安全与续航。
5. **先研究工具，后交易能力**：MVP 不含实盘自动下单；后续若接入券商，需合规与持牌合作方评审。

## 与上一阶段工具包的关系

- 复用 `ashare-research/ashare` 的特征、标签、walk-forward 与成本回测思路；
- 生产版把 CSV.gz 替换为 Kafka/Redis/ClickHouse/Parquet 数据层；
- 把 Ridge/LightGBM 基线升级为服务端多模型集成，并引入 TRA/HIST/Kronos 等挑战者；
- 移动端通过 WebSocket/HTTP 读取服务端信号，不在本地重新计算因子。

## 从设计到可安装 APK 的下一步

1. Android Studio 新建 Compose 项目，按 `docs/architecture.md` 的 `:core:*` / `:feature:*` 拆模块；把 `prototype/index.html` 的页面状态、卡片层级和颜色 token 迁移到 Compose。
2. 按 `docs/api_spec.yaml` 生成 Retrofit/Kotlinx Serialization 接口；先用 MockWebServer 或本地 FastAPI mock 打通首页、榜单、详情、模型中心。
3. 服务端 MVP 先实现 `/v1/market/overview`、`/v1/rankings`、`/v1/stocks/{code}/prediction`、`/v1/models/status`、`/v1/stream/ticket`；用 `ashare` 工具包离线生成示例预测，跑通端到端。
4. 接入有授权的实时行情/新闻/财务数据商，替换 mock；模型先影子运行 4 周，再灰度。
5. 完成隐私政策、风险揭示、推送文案、数据许可与证券合规评审后，再考虑内测/上架；MVP 不接实盘交易。
