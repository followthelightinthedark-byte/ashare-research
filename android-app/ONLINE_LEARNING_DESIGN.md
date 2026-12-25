# AlphaLens 单机版：在线策略研究、手机在线学习与联网自动更新算法

> 约束：不接自建云端/服务器、不依赖电脑；手机联网只用于**直接访问公开数据接口**与**从公开 HTTPS 地址下载模型/策略包**。

## 1. 三个闭环

```text
① 数据闭环：手机联网 → 公开行情/历史数据 → Room 本地缓存
② 学习闭环：到期实际收益 + 预测时特征 → 手机本地在线学习（仅线性/轻量模型）→ 预测复盘/偏差下降
③ 更新闭环：联网检查 manifest → 下载新模型/策略包 → 校验 SHA-256/签名 → 灰度和回滚
```

手机上所有预测、特征、实际结果、模型权重都保存在本地；不上传用户数据。

## 2. “在线研究策略”在手机端如何实现

新增 **策略实验室** 页面（本地研究，不执行远程代码）：

- 策略模板：
  - 线性多因子（Ridge/ElasticNet）
  - 动量/反转
  - 低波动/高股息/价值
  - LightGBM/GBDT 导出模型
  - 多模型集成
- 可调参数：因子开关/权重、预测周期（1D/5D/20D）、回看窗口、再平衡周期、成本假设、风险闸门；
- 本地回测：walk-forward + purge/embargo；显示 RankIC/ICIR、Top-K 扣费收益、换手、回撤、MAE/方向准确率；
- 策略对比：同一数据/同一折上比较基线与候选；
- 策略保存为本地 JSON 配置（声明式因子/权重，不下载可执行脚本）。

> 远程只下发“模型权重/树结构/ONNX/策略配置”，**不下发可执行代码**，避免远程代码执行风险。

## 3. 手机在线学习

### 3.1 哪些模型可在线更新

| 模型 | 在线更新方式 | 说明 |
|---|---|---|
| Ridge/ElasticNet/线性因子 | RLS/SGD 增量更新 | 参考实现 `ashare/online.py` 的 `OnlineRidge`：带遗忘因子、误差截断、L2 |
| 逻辑回归/方向概率 | SGD + 校准表 | 需保存预测时概率与到期标签 |
| 小型 MLP | 仅微调最后一层 | 冻结主干，低学习率 |
| LightGBM/XGBoost/CatBoost | 不做在线增量 | 离线重训后通过联网更新包整包替换 |
| LSTM/GRU/TCN | 可选微调最后几层 | 仅重点池，控制耗电与过拟合 |
| Transformer/Kronos/GNN/LLM | 手机端不训练 | 离线研究/蒸馏；或只下载压缩小模型 |

### 3.2 在线学习流程

1. 预测时保存**完整特征向量**到 `PredictionSnapshot.features_json`（不能等到到期后再补算，避免未来函数）；
2. 到期后 `EvaluationWorker` 计算 `actual_ret`（T+1 开盘到 T+1+h 开盘）与基准收益；
3. 写入 `PredictionOutcome`（bias/abs_error/direction/interval_covered）；
4. 对线性模型调用 `OnlineRidge.update(x_snapshot, y_actual)`：
   - 特征先按训练集均值/标准差标准化，再裁剪到 [-3,3]；
   - 残差裁剪 `error_clip=0.2`；
   - 遗忘因子 `0.98–0.995`（非平稳适应）；
   - L2 `alpha` 防止权重漂移；
5. 更新后模型快照存本地；记录 `n_updates`、更新时间、版本；
6. 护栏：
   - 每天最多更新有限次数；
   - 滚动 60 日实测 IC/MAE 若明显差于离线基线，自动回滚到基线权重；
   - 新模型仅在“预测复盘”显示为 `online_vN`，可一键回滚；
   - 不做无标签自训练，不让模型用自己的预测当标签。

### 3.3 参考实现

`ashare/online.py` 提供 `OnlineRidge`：

- RLS 递推、可选截距；
- `forgetting_factor`、`error_clip`、`alpha`；
- `predict_one/predict/update/fit_stream/state_dict/from_state`；
- 测试 `tests/test_online.py` 验证线性关系收敛、状态序列化、极端标签截断。

## 4. 联网自动更新算法

### 4.1 更新源（不接自建云端）

使用**公开静态 HTTPS 源**，推荐 GitHub Releases：

```text
https://github.com/<owner>/<repo>/releases/latest/download/manifest.json
```

或任意静态文件服务器；无需运行后端服务。

### 4.2 manifest 示例

```json
{
  "schema_version": 1,
  "app_min_version": "0.2.0",
  "generated_at": "2026-12-26T00:00:00Z",
  "signature": "BASE64_ED25519_SIGNATURE",
  "strategies": [
    {
      "id": "ridge_core",
      "version": "20261226",
      "type": "linear",
      "format": "json",
      "url": "https://github.com/.../releases/download/model-20261226/ridge_core.json",
      "sha256": "hex-sha256",
      "features": ["ret_20", "vol_20", "turnover_20", "..."],
      "metrics": {"rank_ic": 0.041, "icir": 0.42},
      "min_train_rows": 500
    }
  ]
}
```

### 4.3 更新流程

1. 触发：App 启动、每 24 小时 WorkManager（`NetworkType.CONNECTED`，可设置仅 Wi-Fi）、用户手动“检查更新”；
2. 下载 manifest（HTTPS），校验 schema/app_min_version；
3. 用 App 内置公钥验证 manifest 的 Ed25519 签名（防篡改）；
4. 下载模型/策略文件，计算 SHA-256 与 manifest 比对；
5. 校验模型 schema/特征列表/版本，拒绝未知字段/未知格式；
6. 写入 App 私有目录 `filesDir/models/<id>/<version>/`，原子替换 `current.json`；
7. 保留上一版，支持一键回滚；
8. 更新后仅影响后续预测；历史预测版本不改写；
9. 失败自动保持旧版，不阻塞 App。

### 4.4 自动更新边界

- 只下载声明式数据文件（JSON/ONNX/TFLite）；不下载 APK、dex、so、脚本；
- 不上传设备信息、预测历史、自选股；
- 不在后台长时间运行重训练；WorkManager 只做下载/校验/小模型更新；
- 手机无网络/流量受限时跳过，下次再试。

## 5. 模型/策略版本管理

Room/本地文件记录：

- `model_id / version / type / format / sha256 / source_url / downloaded_at`
- `feature_schema_version / app_min_version / offline_metrics`
- `status: active / standby / rolled_back`
- `online_updates / last_online_update / live_ic / live_mae`

模型中心显示：

- 当前生效版本、离线指标、在线更新次数；
- “检查更新”按钮、上次检查时间、更新日志；
- “回滚到上一版”按钮；
- 合成数据/公开数据/演示模型标识，避免误当实盘证据。

## 6. 安全与准确性护栏

- **禁止未来函数**：保存预测时特征，到期后只追加标签；
- **标签定义**：1D/5D/20D 的实际收益与预测收益口径一致；涨跌停/停牌/新股按可交易性处理；
- **在线学习只做增量微调**，不替代离线 walk-forward 评估；
- **模型更新需签名/哈希**；无签名或校验失败一律拒绝；
- **可回滚**：在线学习与下载更新都保留上一稳定版本；
- **不承诺准确性提升**：以样本外指标和预测复盘为准；若 IC/MAE 恶化则自动降级到基线 Ridge。

## 7. 页面与交互

新增/调整：

- **策略实验室**：模板选择、因子权重、回测指标、保存策略；
- **模型中心**：检查更新、版本/哈希/指标、更新日志、回滚；
- **预测复盘**：偏差/MAE/方向准确率/RankIC、分组、单股历史；
- **我的**：自动更新开关（仅 Wi-Fi / 任意网络 / 关闭）、更新频率、缓存管理；
- 移除服务器地址/云端 token 入口（单机版不需要）。

## 8. 验收标准

1. 手机联网时可手动/自动检查更新；下载失败/校验失败保持旧模型；
2. 签名/SHA-256 校验通过后才启用新模型；可回滚；
3. `OnlineRidge` 收到到期样本后能本地更新，记录 `n_updates`，预测偏差可在“预测复盘”观察；
4. 在线更新后若滚动指标劣化，可回滚到基线；
5. 全程无自建云端、无用户数据上传；
6. 策略实验室可在本地回测并显示 IC/MAE/方向准确率/偏差。
