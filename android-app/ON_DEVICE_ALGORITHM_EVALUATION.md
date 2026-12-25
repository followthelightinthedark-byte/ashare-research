# AlphaLens 单机版：算法利用与“预测 vs 实际偏差分析”设计

> 前提：纯 Android 单机、不接云端、不依赖电脑；手机联网只用于直接访问公开行情/资讯接口。

## 1. “提升准确性”的定义

不承诺“猜得准”或收益；准确性以**严格样本外**指标衡量：

- 横截面排序：RankIC、ICIR、Top-K 实际/预测偏差；
- 方向：方向准确率、Brier/校准曲线；
- 数值：MAE、RMSE、平均偏差（bias）、区间覆盖率；
- 组合：扣费后 Top-K 收益、换手、回撤、容量；
- 稳定性：分市场状态/板块/市值/置信度的表现、漂移。

## 2. 已知算法在手机端的利用矩阵

| 算法/模型 | 手机端可行性 | 建议实现 | 角色 |
|---|---|---|---|
| 随机游走/历史均值/动量/反转 | 高 | Kotlin 规则/因子 | 基线，必须保留 |
| Ridge/Lasso/ElasticNet/PLS | 高 | 离线训练，导出 JSON 系数，Kotlin 点积 | 稳定锚点，默认常驻 |
| Fama-French/Barra 风格因子 | 高 | 因子暴露 + 线性组合 | 风险归因/中性化 |
| Random Forest/ExtraTrees | 中高 | 离线训练，导出树结构 JSON 或 ONNX | 小规模集成 |
| LightGBM/XGBoost/CatBoost | 中高 | 离线训练，导出树 JSON/ONNX Runtime Android；控制树数量/深度 | 主力非线性模型（重点池/榜单） |
| MLP | 中 | 导出 ONNX/TFLite 量化模型 | 非线性补充 |
| LSTM/GRU/TCN | 中 | 小窗口（20–60 日）量化 TFLite/ONNX；仅自选/Top 池 | 时序补充，非全市场 |
| Transformer/TFT/PatchTST/Informer | 低中 | 离线训练 + 蒸馏/量化，ONNX；按需 | 进阶挑战者，非默认 |
| GNN/GAT/HIST/MASTER/TRA | 低 | 离线训练，蒸馏成 MLP/GBDT 或预计算图嵌入 | 研究增强，不直接上手机 |
| Kronos/Chronos/TimesFM/TimeGPT | 低 | 云端离线训练/蒸馏/量化小模型；或仅保留研究 | 不在手机直接运行大模型 |
| FinBERT/LLM/FinGPT | 低 | 可选小尺寸量化文本模型；优先用规则/关键词情绪 | 新闻情绪，非核心 |
| 强化学习（PPO/SAC 等） | 低 | 离线训练为策略规则/小网络；不做在线学习 | 组合/执行研究，非必须 |
| 集成/Stacking/DoubleEnsemble | 高 | 离线确定权重/元模型，手机端只做推理 | 默认集成层 |

**手机端默认组合**：Ridge/线性因子（常驻）+ 动量/反转 + LightGBM（导出树/ONNX，重点池）+ 可选 TCN/MLP；Kronos/Transformer/GNN/LLM 仅作为离线研究或蒸馏来源，不在手机硬跑大模型。

## 3. 提升准确性的工程方法

1. **目标对齐**：横截面 rank / 超额收益 / 方向概率分开训练，不把价格水平当标签。
2. **严格时间切分**：walk-forward + purge/embargo；特征/标准化/因子选择只用训练折。
3. **PIT 与中性化**：财务按公告日；行业/市值中性化；涨跌停/停牌/新股可交易过滤。
4. **多模型差异化**：线性/树/序列模型误差相关性低才有集成价值；拒绝高度同质模型。
5. **动态权重**：按过去 60 日 ICIR 加权，权重上下限 5%–40%；模型分歧大时降置信。
6. **概率校准**：方向概率用 Platt/Isotonic（离线拟合，手机端查表）；展示“高/中/低”而非精确胜率。
7. **风险闸门**：ST、停牌、新股、低流动性、次日一字涨跌停、模型分歧、事件风险。
8. **漂移监控**：滚动 IC、特征 PSI、预测分布、偏差 bias；连续失效则降级到 Ridge 基线。
9. **模型版本**：模型文件、特征版本、训练区间、评估指标写入 manifest；App 内展示。
10. **离线训练、手机推理**：训练与选参在 Python `ashare` 工具包完成；手机只加载小型导出模型。

## 4. “预测 vs 实际偏差对比分析”功能

### 4.1 数据记录（Room）

每次生成预测时保存 `PredictionSnapshot`：

- `id / code / horizon(1D/5D/20D) / signal_time`
- `score(0–100) / confidence / confidence_label`
- `pred_ret / pred_low / pred_high`
- `model_version / feature_version / model_votes / risk_flags`
- `entry_price_rule(open/close) / status(pending/matured/evaluated)`

到期后补写 `PredictionOutcome`：

- `actual_ret / benchmark_ret / excess_actual`
- `entry_price / exit_price / actual_entry_date / actual_exit_date`
- `bias = actual_ret - pred_ret`
- `abs_error / sq_error`
- `direction_correct`
- `interval_covered`
- `actual_rank_pct`（当期实际收益分位）

### 4.2 指标

**单条预测**

```text
bias = 实际收益 - 预测收益
abs_error = |bias|
direction_correct = sign(预测) == sign(实际)
interval_covered = pred_low ≤ 实际 ≤ pred_high
```

**汇总**

- 平均偏差 `mean_bias`、MAE、RMSE
- 方向准确率
- 区间覆盖率（校准）
- 预测分数 vs 实际收益的 IC / RankIC / ICIR
- Top-K 平均预测、Top-K 平均实际、Top-K bias、Top-K 方向准确率
- 按日期曲线：每日 bias、MAE、RankIC、Top-K 实际收益

**分组对比**

- 按模型版本/模型投票
- 按 1D/5D/20D
- 按分数分桶（Q1–Q5）
- 按置信度（高/中/低）
- 按板块/市值/行业
- 按市场状态（上涨/下跌/震荡/高波动）
- 按事件/风险标签

### 4.3 手机端页面“预测复盘”

- 顶部卡片：已到期样本数、平均偏差、MAE、方向准确率、RankIC、区间覆盖率；
- 折线图：近 20/60 日偏差/MAE/RankIC；
- 分组表：模型、周期、置信度、板块；
- 单股详情：历史预测记录（时间、分数、预测区间、实际收益、偏差、是否命中）；
- 未到期预测显示“待验证”，不参与统计；
- 明确标注：历史偏差不保证未来，样本少时置信度低。

### 4.4 手机端本地计算

- 收盘后（15:30）由 WorkManager 运行 `EvaluationWorker`；
- 读取 Room 中 `status=pending` 且到期的预测；
- 用本地日 K/快照计算 `actual_ret`、`benchmark_ret`，写入 `PredictionOutcome`；
- 更新 `EvaluationSummary`（按日/模型/周期缓存）；
- 不接云端、不上传预测记录。

## 5. 离线训练/导出管线（Python 参考实现）

1. `ashare` 工具包训练/验证 Ridge、LightGBM、动量等；
2. 用 `ashare.evaluation.evaluate_deviation` 计算预测 vs 实际偏差；
3. 导出 `assets/models/ridge_v1.json`（系数/均值/标准差/特征名/版本/指标）；
4. LightGBM 导出树 JSON 或 ONNX；手机端用 Kotlin JSON 树遍历/ONNX Runtime；
5. 把模型 manifest 与离线指标写入 App assets；
6. 升级模型 = 发布新 APK（个人使用无需云端）。

## 6. 验收标准

- 手机端能显示“预测复盘”页，含已到期样本的偏差/MAE/方向准确率/RankIC/区间覆盖；
- 未到期样本不进入统计；
- 单股详情能看到历史预测 vs 实际；
- 模型中心显示模型版本、导出格式、离线 walk-forward 指标；
- 不接入云端，所有预测/实际记录保留在手机本地；
- 算法仅作为研究输出，明确不构成投资建议。
