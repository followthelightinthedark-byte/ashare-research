# AlphaLens MVP 本地后端（Mock）

零第三方依赖的 Python HTTP 服务，实现 Android 客户端所需的 MVP 接口，用于打通“Android/原型 ↔ API ↔ 后端”链路。

> 当前为 **MOCK_DEMO** 数据：股票价格、预测、模型指标、新闻均为示例，不是实时行情，不构成投资建议。生产版必须替换为授权行情/财务/新闻数据与真实模型服务。

## 运行

```powershell
cd C:\Users\dark\Documents\deepseek-harness\default-workspace\ashare-research\android-app
python backend/server.py --port 8000
```

默认演示模式把市场状态设为 `trading`，每次请求会做小幅价格跳动，方便 Android 联调；使用真实北京时间判断市场状态：

```powershell
python backend/server.py --port 8000 --real-clock
```

使用东方财富公开实时快照适配器（网络不可用时自动保留 Mock 数据并标记 `stale`）：

```powershell
python backend/server.py --port 8000 --provider eastmoney
```

> `--provider eastmoney` 仅用于内部 MVP 联调：公开网页接口无 SLA、无转售授权；预测分数仍为演示集成逻辑，只随实时快照涨跌幅做轻量修正。生产环境必须替换为授权数据源与真实模型服务。

使用真实特征 + Ridge/动量（可选 LightGBM）演示推理提供器：

```powershell
python backend/server.py --port 8000 --provider quant
```

`quant` 会用 `fetch_daily` 拉取样本股票历史日线，构建 `ashare` 特征与前瞻标签，训练 Ridge（有 LightGBM 时叠加），并用真实特征生成分数/预期收益/因子贡献；训练时会做小规模 walk-forward 验证，结果写入 `/v1/models/status` 的 `runtime.validation`；历史不足或网络失败自动退回演示分数。仍为演示，不是生产模型。

### 可选：服务端推送发送器

outbox 支持直接转发到推送网关或 FCM HTTP v1；发送成功后通知标记 `pushed`，Android 轮询不再重复取到。

```powershell
# 自建/第三方推送网关（推荐：网关内部再路由 FCM/华为/小米/OPPO/vivo/个推）
python backend/server.py --port 8000 --push-gateway http://127.0.0.1:9000/send --push-token YOUR_GATEWAY_TOKEN

# 或直接 FCM HTTP v1（需要 google-auth + requests 与 service account JSON）
python backend/server.py --port 8000 --fcm-service-account service-account.json --fcm-project-id YOUR_PROJECT_ID
```

未配置发送器时，`/v1/notifications/pending` 直接返回 outbox，由 Android `AlertWorker` 每 15 分钟轮询兜底。

持久化设备状态（自选/提醒/通知 outbox/推送 token，SQLite）：

```powershell
python backend/server.py --port 8000 --state-db backend/artifacts/state.sqlite3
```

Android 模拟器访问宿主机用 `http://10.0.2.2:8000/`；真机请把 `android/app/build.gradle.kts` 里的 `API_BASE_URL` 改为宿主机局域网 IP，并确保防火墙允许 8000 端口。

## 已实现接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/v1/health` | 健康检查 |
| POST | `/v1/auth/device` | 设备/游客 token（演示） |
| GET | `/v1/market/overview` | 指数、市场状态、regime、模型摘要 |
| GET | `/v1/stocks/search?q=` | 股票搜索 |
| GET | `/v1/stocks/{code}/snapshot` | 行情快照（含涨跌停价） |
| GET | `/v1/stocks/{code}/bars?interval=1m&limit=60` | 分时/K 线（演示插值） |
| GET | `/v1/stocks/{code}/prediction?horizon=1d` | 预测、模型投票、因子贡献、风险标签 |
| GET | `/v1/rankings?horizon=1d&limit=50&board=all&minConfidence=0` | 榜单/筛选 |
| GET | `/v1/models/status` | 模型中心状态 |
| GET | `/v1/models/backtest` | 读取 `backend/artifacts/model_metrics.json` 的 walk-forward 评估产物 |
| GET/POST | `/v1/watchlist` | 自选（内存演示） |
| DELETE | `/v1/watchlist/{code}` | 移除自选 |
| GET/POST | `/v1/alerts` | 提醒（内存演示） |
| DELETE | `/v1/alerts/{alertId}` | 删除提醒 |
| POST | `/v1/push/register` | 注册设备推送 token/provider（演示） |
| GET | `/v1/notifications/pending` | 评估提醒并返回待发送通知 outbox |
| POST | `/v1/notifications/ack` | 客户端确认通知已处理，避免重复推送 |
| POST | `/v1/stream/ticket` | 返回短期票据、wsUrl 与 sseUrl |
| GET | `/v1/stream/sse` | SSE 推送：每 3 秒 `event: tick` |
| GET | `/v1/stream` | WebSocket 推送（Upgrade: websocket），每 3 秒一帧文本 JSON；标准库最小实现，仅服务端推送 |

## 快速验证

```powershell
$py = 'C:\Users\dark\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
& $py -m unittest discover -s backend\tests -v

# 另开终端启动后：
curl.exe http://127.0.0.1:8000/v1/health
curl.exe "http://127.0.0.1:8000/v1/rankings?horizon=1d&limit=3"
curl.exe "http://127.0.0.1:8000/v1/stocks/600519/prediction?horizon=1d"
curl.exe -N "http://127.0.0.1:8000/v1/stream/sse"
```

WebSocket 可用任意 WS 客户端连接 `ws://127.0.0.1:8000/v1/stream`；Android 端默认使用 `MarketSocket.kt`。

## 结构

- `server.py`：标准库 `ThreadingHTTPServer` 路由、CORS、JSON、SSE；
- `market_data.py`：`MockMarketProvider`（线程安全、价格 tick、预测/榜单/模型/自选/提醒）；
- `live_provider.py`：`LiveEastMoneyProvider`（实时快照/指数覆盖 Mock，网络失败降级并标记 stale）；
- `quant_provider.py`：`QuantMarketProvider`（真实特征 + Ridge/动量推理；历史不足自动回退）；
- `push_sender.py`：`WebhookPushSender`、`FcmHttpV1Sender`、`PushDispatcher`（outbox -> 推送网关/FCM）；
- `state_store.py`：SQLite 设备状态持久化（可选 `--state-db`）；
- `train_model.py`：在合成面板上运行真实 Ridge/动量 walk-forward，生成 `artifacts/model_metrics.json`；
- `train_model.py --source eastmoney --codes ...`：在公开历史日线上运行 walk-forward，生成指标与 `artifacts/registry.json` 模型注册表；
- `model_service.py`：读取回测产物，供 `/v1/models/status` 与 `/v1/models/backtest` 使用；
- `tests/test_api.py`：10 个接口测试（健康、行情、预测、榜单筛选、自选、提醒、SSE 首事件、WebSocket 握手/首帧、通知 outbox、模型回测产物）；
- `tests/test_live_provider.py`：2 个实时适配器测试（实时覆盖、网络失败降级）。
- `tests/test_push.py`：3 个推送分发测试（成功标记 pushed、失败保留给轮询、Webhook 网关载荷）。
- `tests/test_quant_provider.py`：3 个真实特征推理测试（运行时训练、预测、榜单排序）。
- `tests/test_openapi_contract.py`：2 个契约测试（实现路径与 OpenAPI 文档一致、关键 schema 存在）。
- `tests/test_state_store.py`：1 个持久化测试（跨 provider 恢复自选/提醒/推送 token/outbox）。

## 训练/评估

```powershell
# 合成面板（无网络可跑）
python backend/train_model.py --source synthetic

# 公开历史日线（仅内部研究；网络/代码需可用）
python backend/train_model.py --source eastmoney --codes 600519,300750,688981,601318,000001 --lookback-days 1200
```

评估产物写入 `backend/artifacts/model_metrics.json`，并把每个模型的来源、状态、指标与产物路径登记到 `backend/artifacts/registry.json`；`/v1/models/status` 的 `registry` 字段与 `/v1/models/backtest` 可读取。

## 替换为真实数据/模型的接入点

1. 新建 `provider.py` 实现与 `MockMarketProvider` 相同的方法（`overview`、`snapshot`、`prediction`、`rankings`、`models` 等）；
2. `server.py` 里把 `PROVIDER` 指向真实实现；
3. 行情/新闻/财务必须使用有授权、有 SLA 的数据源；预测由真实特征服务 + 模型服务生成；
4. 生产网关把 SSE 换成 WebSocket，并加鉴权、限流、审计。
