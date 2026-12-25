# AlphaLens Personal：仅手机 + 联网的个人研究产品设计

> **重要更新**：本文件描述的是早期“手机 + 云端轻后端”方案；最终需求已改为**不接入云端**，实际实现为纯单机 Android（手机直连公开行情 + 本地计算/Room/在线学习/静态模型更新）。请以 `ON_DEVICE_ALGORITHM_EVALUATION.md`、`ONLINE_LEARNING_DESIGN.md` 与 Android 源码为准，本文件仅作历史设计参考。

> 目标用户：只有一台 Android 手机、联网、用于个人学习研究的用户。  
> 前提：不需要电脑常开，不上架应用商店，不接实盘交易。

## 1. 产品定位

**一部手机即可使用的 A 股多模型研究终端**：手机通过互联网连接托管在云端的轻量后端，实时查看行情/预测/因子解释/风险标签/自选提醒；离线时看 Room 缓存。

不再要求用户：

- 在电脑上运行 `backend/server.py`；
- 让手机与电脑处于同一 Wi-Fi；
- 配置局域网 IP / Windows 防火墙。

用户只需要：

1. 安装 APK；
2. 首次启动同意风险揭示/隐私摘要；
3. 在“我的”填写云端服务地址与个人访问令牌（或使用预配置构建）；
4. 之后在任意 Wi-Fi/蜂窝网络下直接使用。

## 2. 架构选择

### 方案 A（推荐）：手机 + 托管云端轻后端

```text
Android App（Kotlin/Compose）
  │ HTTPS REST + WSS WebSocket
  ▼
托管云后端（Docker：Render / Railway / Fly.io / Cloud Run）
  ├─ /v1/market/overview、/v1/rankings、/v1/stocks/{code}/prediction
  ├─ /v1/stream（WebSocket）/v1/stream/sse
  ├─ 自选/提醒/通知 outbox/推送发送器
  ├─ 模型推理（Ridge/动量/可选 LightGBM）
  └─ SQLite/Postgres/Redis（按部署规模）
  │
  ▼
行情/历史日线/公开或授权数据源
```

优点：

- 重计算、数据源、密钥全部在云端，手机只做展示；
- 手机无需与电脑同一网络，蜂窝网络可用；
- 复用现有 Android/后端代码，只需把 `API_BASE_URL` 换成 `https://...` 并在 App 内保存服务器地址/token；
- 支持 WebSocket 实时刷新、通知 outbox、模型中心、Room 缓存。

代价：

- 需要一个云服务账号（Render 免费档可起步，Railway/Fly 约几美元/月）；
- 免费实例可能休眠/冷启动；稳定使用需付费实例；
- 云端访问公开行情接口可能受 IP/频率限制，稳定使用需授权数据源。

### 方案 B：纯手机端直连数据源 + 端侧推理

- App 直接请求公开行情 API，使用 ONNX/TFLite 在手机跑 Ridge/小 GBDT；
- 无云端费用、无服务器；但 API 密钥/接口易被封、PIT 财务/新闻/一致预期难获取、模型能力受限、后台任务耗电；
- 适合“只看行情/简单因子”的极简版，不建议作为多模型实时预测主方案。

**结论：采用方案 A。**

## 3. 手机端信息架构

底部 5 个 Tab：

| Tab | 内容 |
|---|---|
| 首页 | 指数快照、市场状态、模型状态、Top 信号、自选摘要；WebSocket 实时更新 |
| 榜单 | 1D/5D/20D 预测排名、板块筛选、置信度 |
| 自选 | 自选股、提醒、模拟组合（P1） |
| 模型 | 模型状态、权重、IC、回测卡片、版本 |
| 我的 | 云端地址/令牌、刷新频率、风险偏好、隐私/合规、通知 |

核心页面：

- **首启合规页**：风险揭示 + 隐私摘要 + 勾选同意；
- **个股详情**：分时/K 线、综合分数、预期区间、置信度、模型投票、因子贡献、风险标签；
- **提醒**：价格/评分/风险事件；前台 WebSocket 即时通知 + WorkManager 轮询 outbox；
- **离线**：Room 保存最近市场概览/榜单；断网显示缓存 + “缓存/可能延迟”。

## 4. 手机端联网体验

### 首次配置

1. 安装 APK；
2. 同意合规摘要；
3. 进入“我的”：
   - 后端服务器地址：`https://<service>.onrender.com`（或 Railway/Fly 域名）；
   - 访问令牌：云端 `ALPHALENS_API_TOKEN`；
   - 保存并返回首页。

### 日常使用

- 任意 Wi-Fi / 4G/5G 下打开 App；
- 首页自动 REST 拉取 + WebSocket 连接；
- 交易时段 3s 行情/30s 预测刷新（当前为演示/后端轮询节奏）；
- 后台由 WorkManager 每 15 分钟轮询通知 outbox（可选 FCM/国内推送加速）；
- 无网络时自动读 Room 缓存并标识 stale。

### 可选：预配置构建

如果只给自己使用，可在 GitHub Actions 里把云端地址和 token 注入 `BuildConfig`（token 不进公开仓库，放 GitHub Secrets），安装后无需手填。但个人学习推荐 App 内配置，换服务器无需重新打包。

## 5. 云端部署与成本

| 平台 | 成本 | 特点 |
|---|---|---|
| Render Free | 0 | 最简单，空闲休眠、冷启动；适合学习 |
| Render Starter / Railway | 约 $5–7/月 | 稳定、不休眠、可挂持久磁盘 |
| Fly.io | 按用量，低至几美元/月 | 可挂 volume，适合长期个人使用 |
| Cloud Run | 按请求计费 | 可缩到 0，WebSocket 需确认配置 |

推荐起步：**Render Blueprint（免费）**；确认好用后升级付费或迁 Fly.io。

## 6. 数据与模型（个人学习版）

- 默认 `PROVIDER=mock`：演示数据，零外部依赖，先跑通手机全链路；
- `PROVIDER=eastmoney`：云端拉公开快照，受公开接口稳定性影响；
- `PROVIDER=quant`：云端拉历史日线，运行 Ridge/动量（可选 LightGBM）；历史不足自动回退；
- 云端必须设置 `ALPHALENS_API_TOKEN`，App 内填写同一令牌；
- 个人学习版不承诺收益；不接实盘；不向第三方提供投资建议。

## 7. 安全与隐私

- 云端使用 HTTPS/WSS（平台自动证书）；App release 禁止明文；
- `ALPHALENS_API_TOKEN` 只存云端环境变量与手机本地配置，不进公开仓库；
- 后端除 `/v1/health` 外全部要求 Bearer token；
- SQLite/内存只保存个人自选、提醒、outbox；不收集通讯录/位置/相册；
- 个人使用不要公开分享后端域名与 token。

## 8. 验收标准

1. 手机仅通过互联网（关闭 Wi-Fi 用蜂窝）可打开 App 并加载首页；
2. “我的”保存云端 URL + token 后，首页显示 WS 已连接；
3. 榜单/详情/模型中心/自选/提醒均可用；
4. 云端重启后（配置持久化时）自选/提醒可恢复；
5. 无网络时展示 Room 缓存 + stale 标识；
6. 全流程无需电脑端参与（除首次云端部署/更新）。

## 9. 与当前交付的对应

- Android 已支持 App 内配置服务器地址与访问令牌（`ServerConfig` + “我的”页）；
- 后端已支持 `ALPHALENS_API_TOKEN` 鉴权（`/v1/health` 免鉴权）；
- 云部署文件：`android-app/cloud/Dockerfile`、`render.yaml`、`android-app/cloud/README.md`；
- 下一步：把仓库部署到 Render/Railway，获取 HTTPS 域名，填入手机 App 即可脱离电脑。
