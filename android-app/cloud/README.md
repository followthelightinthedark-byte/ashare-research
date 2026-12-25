# AlphaLens 手机独立版：云端后端部署

目标：**用户只需要手机和互联网，不需要电脑常开**。后端运行在托管云上，手机 App 通过 HTTPS/WSS 连接。

## 方案 A：Render Blueprint（最简单）

仓库根目录已提供 [render.yaml](../../render.yaml) 与 [Dockerfile](Dockerfile)。

1. 登录 Render → New → Blueprint；
2. 选择 GitHub 仓库 `ashare-research`；
3. Render 读取 `render.yaml`，创建 `alphalens-personal` Web Service；
4. 在环境变量中填写 `ALPHALENS_API_TOKEN`（自定义一个长随机字符串）；
5. 部署完成后复制服务地址，例如 `https://alphalens-personal.onrender.com`；
6. 手机 App：我的 → 后端服务器地址填该地址；访问令牌填同一个 `ALPHALENS_API_TOKEN`；保存并返回首页。

> Render 免费实例空闲会休眠，首次唤醒有冷启动延迟；个人学习够用，追求稳定可升级付费实例。

## 方案 B：Railway

1. Railway → New Project → Deploy from GitHub；
2. 选择仓库，设置 Dockerfile Path 为 `android-app/cloud/Dockerfile`；
3. 环境变量：`ALPHALENS_API_TOKEN=...`，`PROVIDER=mock`（或 `quant`/`eastmoney`）；
4. 生成公网域名，填入 App。

## 方案 C：Fly.io / 云服务器

```bash
# 在仓库根目录
fly launch --dockerfile android-app/cloud/Dockerfile --name alphalens-personal
fly secrets set ALPHALENS_API_TOKEN=your-long-token
fly deploy
```

需要持久化自选/提醒时挂载 volume，并设置 `STATE_DB=/data/state.sqlite3`。

## 环境变量

| 变量 | 说明 |
|---|---|
| `PORT` | 云平台注入的监听端口，默认 8000 |
| `PROVIDER` | `mock`（演示，推荐首次部署）/ `quant`（历史日线+Ridge/动量）/ `eastmoney`（公开快照） |
| `ALPHALENS_API_TOKEN` | 个人访问令牌；设置后所有 `/v1/*`（除 `/v1/health`）都要求 `Authorization: Bearer <token>` |
| `STATE_DB` | SQLite 路径；免费实例临时磁盘重启会丢失，持久化需挂载 volume |

## 安全与边界

- 云端必须设置 `ALPHALENS_API_TOKEN`，不要把无鉴权后端暴露公网；
- 个人学习使用，不接实盘、不上架、不对外提供荐股/投资顾问服务；
- 公开行情接口无 SLA；`quant` 需要云端能访问历史行情接口；生产/稳定使用需授权数据源；
- FCM 推送可选：不配置时仍可用 App 前台 WebSocket + WorkManager 轮询。

## 验证

```bash
curl https://<your-service>.onrender.com/v1/health
curl -H "Authorization: Bearer <token>" https://<your-service>.onrender.com/v1/rankings?limit=3
```
