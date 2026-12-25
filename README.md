# A 股全市场数据与预测算法研究工具箱

本目录是「调研所有 A 股数据，并搜集相关预测算法」的落地交付物，包含三层：

> **最终个人产品（单机 Android，不接云端）**：手机联网直连公开行情 + 本地多因子/在线学习 + 预测偏差复盘 + 静态模型自动更新。  
> 最新 APK：`android-app/android/artifacts/app-debug.apk`；CI `#51831498607` 构建成功。  
> 单机设计：[ON_DEVICE_ALGORITHM_EVALUATION.md](android-app/ON_DEVICE_ALGORITHM_EVALUATION.md)、[ONLINE_LEARNING_DESIGN.md](android-app/ONLINE_LEARNING_DESIGN.md)。早期云端/PC 文档仅作历史参考。

> GitHub：[followthelightinthedark-byte/ashare-research](https://github.com/followthelightinthedark-byte/ashare-research)  
> CI：`AlphaLens CI #51823255658` 已成功；debug APK 位于 `android-app/android/artifacts/app-debug.apk`。

1. **调研报告与目录表**：`report/` 与 `research/`，覆盖 A 股市场结构、全量数据域、数据源对比、预测算法/论文/开源仓库、评估与防泄漏。
2. **可运行采集与回测代码**：`ashare/`，零第三方依赖（仅 numpy/pandas）即可运行 demo、Ridge、动量基线；可选安装 AkShare/BaoStock/Tushare/LightGBM 等扩展。
3. **合成数据验证结果**：`outputs/demo_report.md`，证明采集字段归一 → 特征 → 标签 → walk-forward → IC/组合回测 → 报告全链路可运行。

> 说明：本机 Python 直连东方财富的 HTTPS 在沙箱内超时，因此 `data/` 没有预置全市场真实日线；但全市场股票数量、指数快照和接口结构已通过外部抓取核实（见主报告）。在可访问行情接口的网络环境运行下面的采集命令即可落地真实数据。

## 0. 交付物索引

- [主调研报告](report/A股数据与预测算法调研报告.md)（市场结构、全量数据地图、数据源、算法、基准、评估、路线图）
- [数据源深度调研](research/data_sources.md) / [数据源对比表](research/data_sources.csv)（31 个来源）
- [字段族目录](research/data_catalog_fields.csv)（88 个字段族）
- [算法全景报告](research/algorithms.md) / [算法目录](research/algorithms.csv)（68 条）
- [开源仓库目录](research/github_repos.csv)（35 条）/ [论文目录](research/papers.csv)（35 条）
- [Excel 汇总目录](deliverables/A股数据与预测算法目录.xlsx)（6 个工作表，便于筛选/浏览）
- [2026-12-25 市场快照](research/market_snapshot_2026-12-25.json) / [板块数量](research/board_counts.csv)
- [合成数据验证报告](outputs/demo_report.md)
- [AlphaLens Android 多模型实时预测终端设计稿](android-app/README.md)（PRD、架构、算法、API、数据库与可交互原型）
- [AlphaLens 下一步落地：Mock 后端 + Compose 工程骨架](android-app/IMPLEMENTATION.md)
- [AlphaLens Live 本地联调控制台](android-app/prototype/live.html)（启动 Mock 后端后浏览器打开，REST + WebSocket 实时刷新）
- [AlphaLens 合规与发布清单](android-app/compliance/release_checklist.md)（风险揭示、隐私政策、数据许可、安全评审）
- [AlphaLens 个人手机学习使用指南](android-app/PERSONAL_USE.md)（不上架、不接实盘；局域网后端 + debug APK）
- [AlphaLens Personal 仅手机+联网产品设计](android-app/PHONE_ONLY_DESIGN.md)（云端轻后端、无需电脑常开）
- [AlphaLens 单机版算法与预测偏差分析设计](android-app/ON_DEVICE_ALGORITHM_EVALUATION.md)（不接云端；本地多算法 + 预测/实际偏差复盘）
- [AlphaLens 在线学习与自动更新设计](android-app/ONLINE_LEARNING_DESIGN.md)（策略实验室、手机 RLS 在线学习、manifest/签名模型更新）
- [AlphaLens 云部署说明](android-app/cloud/README.md)（Render / Railway / Fly.io）

## 1. 快速开始

环境：Python 3.10+，已安装 numpy、pandas。

```powershell
cd ashare-research
python -m unittest discover -s tests -v      # 11 个测试
python -m ashare demo --n-stocks 240 --n-days 520 --models zero,momentum,ridge --k 30
```

生成：

- `outputs/demo_report.md` / `demo_metrics.json` / `demo_summary.csv`
- `outputs/demo_predictions_*.csv.gz`、`demo_folds_*.csv`
- `outputs/demo_features.csv.gz`（合成面板，仅用于验证）

## 2. 真实全市场采集

```powershell
# ① 证券主数据/全A快照（沪深京，约 5939 只，2026-12-25 核实）
python -m ashare universe --counts

# ② 先小批量试跑 100 只
python -m ashare download --start 20160101 --adjust qfq --limit 100

# ③ 全量下载（约 5939 只；0.25s/只约 25 分钟，可断点续传）
python -m ashare download --start 20160101 --adjust qfq --min-interval 0.25

# ④ 质量检查（重复日期、OHLC 不一致、零成交、极端涨跌幅等）
python -m ashare validate --sample 100

# ⑤ 由 raw/daily 构建特征面板（只使用可静态推断的板块，不回填当前 ST/市值/估值）
python -m ashare panel

# ⑥ walk-forward 基线（也可 --model momentum / zero / lightgbm）
python -m ashare train --model ridge --horizon 1 --train-window 252 --test-window 21 --k 50 --cost-bps 10
```

全流程脚本：

```powershell
python scripts/collect_all.py --data-dir data --start 20160101 --adjust qfq
```

### 数据采集注意事项

- **复权**：`qfq`（前复权）历史价格会随新分红/送转变化，每次更新应全量重抓该股；`hfq`（后复权）更适合做长期收益特征且可增量追加；`none` 为不复权。工具对 `qfq` 自动全量重抓，对 `hfq/none` 按最后日期增量。
- **退市股**：`fetch_universe` 只返回当前上市股票，存在幸存者偏差。长期回测必须另行补齐历史退市证券主数据与退市前行情。
- **PIT**：本工具的实时快照字段（PE/PB/市值/ST）不能回填历史；`build_live_panel` 默认不回填。历史财务、ST、指数成分、分红送转需接入 Tushare/RQData/CSMAR 等 PIT 数据。
- **接口稳定性**：东方财富网页接口无 SLA，可能改字段/限流；生产环境应使用有许可与 SLA 的数据商，并保留多源校验（`quality.compare_sources`）。
- **合规**：公开网页数据不等于可自由再分发；对外提供数据服务前需核对数据源条款与交易所/版权方许可。

## 3. 代码结构

| 文件 | 作用 |
|---|---|
| `ashare/eastmoney.py` | 东方财富公开接口：全A快照、板块计数、指数快照、个股日线；代码到 `secid` 映射（含北交所 920） |
| `ashare/sources.py` | 可选适配器：AkShare、BaoStock、Tushare（安装对应包后使用） |
| `ashare/storage.py` | raw/curated 分层、按年分区 CSV.gz、原子写入、manifest |
| `ashare/quality.py` | 日线/主数据质量检查、多源差异比较 |
| `ashare/features.py` | 30 个量价/流动性/波动/涨跌停基础特征 + 4 个估值/市值特征（可用时）+ 横截面排名 + 市场 beta |
| `ashare/labels.py` | T+1 相容的 open-to-open 前瞻收益、purged walk-forward 切分 |
| `ashare/models.py` | Zero、Momentum、Ridge（零依赖）；LightGBM/XGBoost/CatBoost/HistGB（可选） |
| `ashare/metrics.py` | IC/RankIC/ICIR、分层收益、Top-K 多空、换手与交易成本、基准 |
| `ashare/backtest.py` | 滚动训练/预测/评估 |
| `ashare/pipeline.py` | 采集、面板、校验、合成 demo、报告 |
| `ashare/synthetic.py` | 带已知动量/价值/质量效应的合成面板，仅用于验证代码 |
| `ashare/cli.py` | 命令行入口 |

## 4. 标签与回测口径

核心标签：

```text
fwd_ret_h(t) = open(t+1+h) / open(t+1) - 1
```

即 t 日收盘后产生信号，t+1 日开盘买入，持有 h 个交易日后在 open(t+1+h) 卖出；规避“当日买入当日卖出”的 T+1 违规，也比“用收盘价预测收盘价”更接近可执行口径。

防泄漏：

- 特征只使用 t 日及之前的数据；`tests/test_core.py` 用“篡改未来价格后历史特征不变”验证。
- 横截面排名只在同一交易日内部计算。
- walk-forward 训练集与测试集之间按 `embargo >= horizon` 做 purge，训练标签不触碰测试期价格。
- 模型标准化/缺失填补统计量只来自训练折。
- 成本按换手计：单边 `cost_bps`，多空计两条腿；首期建仓计换手 1。

## 5. 合成 demo 结果（不是真实市场证据）

`outputs/demo_report.md`（240 只 × 520 日，Top-30，单边 10bps）：

| 模型 | 平均 IC | RankIC | ICIR | 年化 | Sharpe | 最大回撤 |
|---|---:|---:|---:|---:|---:|---:|
| zero | — | — | — | 11.32% | 0.69 | -26.92% |
| momentum | 0.0489 | 0.0468 | 0.744 | 43.22% | 2.26 | -15.72% |
| ridge | 0.0446 | 0.0417 | 0.648 | 37.23% | 1.99 | -19.59% |

合成数据内置了动量/价值/质量效应，因此正 IC 只说明流水线能识别已知信号，不代表真实 A 股可复制。真实市场研究请以主报告中的 Qlib 基准与学术证据为参照，并重新做样本外验证。

## 6. 可选扩展

```powershell
pip install akshare baostock tushare lightgbm xgboost catboost scikit-learn pyarrow matplotlib
```

- 更丰富的数据：AkShare（财务、资金流、股东、研报、新闻）、BaoStock（日线/分钟/财务）、Tushare Pro（积分权限）、RQData/JQData（PIT/一致预期/北向）。
- 更强的模型：`python -m ashare train --model lightgbm`；或接入 Qlib、Kronos、TFT、FinRL 等（见主报告）。
- 生产存储：把 CSV.gz 分区替换为 Parquet/DuckDB/ClickHouse；全市场 10 年日线约 1,500 万行，CSV 可跑但建议列式存储。
- 研究扩展：行业/市值中性化、Barra 风险模型、PIT 财务、退市股、次日涨跌停不可成交、冲击成本/容量、组合优化。

## 7. 主要参考

- [AKShare 股票数据文档](https://akshare.akfamily.xyz/data/stock/stock.html)
- [Tushare Pro 数据接口](https://tushare.pro/document/2)
- [RQData Python API（含 PIT 财务、一致预期、北向、ST 状态等）](https://www.ricequant.com/doc/rqdata/python/)
- [Microsoft Qlib](https://github.com/microsoft/qlib) 与 [基准表](https://github.com/microsoft/qlib/blob/main/examples/benchmarks/README.md)
- [Kronos](https://github.com/shiyu-coder/Kronos) / [arXiv:2508.02739](https://arxiv.org/abs/2508.02739)
- [Leippold, Wang & Zhou (2022), Machine learning in the Chinese stock market](https://doi.org/10.1016/j.jfineco.2021.08.017)

完整引用、数据源对比、算法谱系与 12 周路线图见 `report/`。
