# 「所有 A 股」数据源调研

- 调研日期：2026-12-25（北京时间）
- 范围：沪深京全部 A 股（含退市/暂停上市历史证券），目标是为「全 A 数据底座 + 因子/回测/研究」选型。
- 核实方式：本轮 `web_search` 不可用，全部改用 `web_fetch` 直接抓取官方文档与公开接口；能抓到的写「已核实」，抓不到或只有二手公开资料的写「按公开资料/未核实」，并在第 6 节逐条记录。
- 配套文件：[data_sources.csv](./data_sources.csv)（31 个数据源对比）、[data_catalog_fields.csv](./data_catalog_fields.csv)（88 个字段族目录）。

> 规模基线（已核实）：2026-12-25 直接请求东方财富 `push2.eastmoney.com/api/qt/clist/get`，`fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048`，返回 `data.total=5939`。按项目组同日核实的板块拆分：沪主板 1847、科创板 624、深主板 1642、创业板 1457、北交所 369，合计 1847+624+1642+1457+369 = 5939，与总数一致。后文所有容量估算均以 5939 只、年约 242 个交易日为基数。

---

## 0. 结论速览

1. **零预算可落地的最小闭环**：`Tushare Pro（注册+资料=120 积分，daily 每分钟 50 次）+ BaoStock（免费，含前/后复权、tradestatus、isST、季频财务）+ AkShare（东财/新浪/腾讯/同花顺/巨潮/交易所的聚合封装）`，再以交易所官网与巨潮公告做事件和 PIT 校验。
2. **Tushare Pro 的分水岭在 2000 积分**：120 积分只有未复权 `daily`、`new_share` 等少数接口；`daily_basic`（PE/PB/市值/换手）、`income/balancesheet/cashflow/fina_indicator`、`adj_factor/pro_bar`、`moneyflow`、`margin`、`top_list`、`index_weight`、`disclosure_date` 等几乎全部要 2000 积分起。积分是权限门槛、一年有效、不消耗，按官方权限中心获取。
3. **复权价不是原始事实**：前复权价格会随每次分红送转整体重算，不能把供应商前复权价当作不可变主数据。规范做法是落「未复权 OHLCV + 每个交易日的复权因子」，回测时按 as-of 现场推导前/后复权；Qlib 的 `.bin` 数据就是「首日归一为 1 的复权价 + `$factor`」。
4. **PIT 是全 A 数据最难的 20%**：财务三表、财务指标、业绩预告/快报、分红预案、指数成分、股本变动、ST 名称、行业分类都必须按「当时可见」版本取数；仅用 `end_date` 或当前 `stock_basic` 会同时引入前视偏差和幸存者偏差。Tushare 的 `ann_date/f_ann_date`、`disclosure_date.actual_date`、`namechange`、`index_weight` 月度快照是低成本 PIT 的起点，但重述数据仍需自建公告日快照。
5. **免费直连只适合做补充与交叉校验**：东方财富 `push2/push2his`、腾讯 `qt.gtimg.cn` 本轮实测可用（含北交所 `bj920001`），但都是无 SLA、无授权转售许可的公开页面接口，存在字段变动、IP 限流、编码（GBK）与口径差异；生产级全 A 底座建议「官方/持牌源为主，直连为备」。

---

## 1. 数据分层（十个数据域）

### 1.1 分层总表

| # | 数据域 | 典型表 | 粒度 / 主键 | 更新频率 | 关键字段（示例） | 主要来源 |
|---|---|---|---|---|---|---|
| 1 | 证券主数据 | `security_master`、`security_name_history`、`trading_calendar` | 证券 × 生效区间；日历 × 日期 | 日 / 事件驱动 | ts_code、symbol、exchange、board、list_status、list_date、delist_date、name、is_ST、total_share、float_share、sw_l1、lot_size | Tushare `stock_basic`/`namechange`/`trade_cal`、AkShare、交易所官网、Baostock `query_stock_basic` |
| 2 | 行情 / 复权 | `equity_daily_bar`、`equity_adj_factor`、`equity_minute_bar`、`equity_tick` | 证券 × 交易日（× 分钟/秒） | 日线盘后；分钟/Tick 实时或盘后 | open/high/low/close/pre_close/pct_chg/vol/amount、adj_factor、turn、tradestatus | Tushare `daily`/`adj_factor`/`stk_mins`、BaoStock `query_history_k_data_plus`、东财 `push2his`、QMT `xtdata` |
| 3 | 财务三表与 PIT | `income_statement`、`balance_sheet`、`cashflow_statement`、`fina_indicator`、`disclosure_date`、`forecast`、`express`、`fina_audit`、`fina_mainbz` | 证券 × 报告期 × 报表类型 × 公告版本 | 随公告实时；盘后批量 | ann_date、f_ann_date、end_date、report_type、total_revenue、n_income_attr_p、total_assets、total_liab、n_cashflow_act、roe、netprofit_yoy | Tushare（2000 积分起）、AkShare 东财/新浪财务接口、BaoStock 季频财务、巨潮公告原文 |
| 4 | 估值 / 每日指标 | `daily_basic` | 证券 × 交易日 | 交易日 15:00–17:00 | pe、pe_ttm、pb、ps_ttm、dv_ratio、dv_ttm、turnover_rate、turnover_rate_f、volume_ratio、total_share、float_share、free_share、total_mv、circ_mv、limit_status | Tushare `daily_basic`、东财 `push2` 快照字段、Baostock `peTTM/pbMRQ/psTTM/pcfNcfTTM` |
| 5 | 资金流 | `moneyflow`、`moneyflow_dc`、`moneyflow_ths`、`hsgt_flow`、`hsgt_hold`、`hsgt_top10`、`margin`、`margin_detail`、`block_trade`、`top_list` | 证券 × 交易日；市场 × 交易日 | 盘后 19:00 至次日 09:00 | buy_elg_amt/sell_elg_amt/net_mf_amount、rzye/rzmre/rzche/rqye、hold_ratio、net_buy、premium | Tushare `moneyflow`/`margin`/`margin_detail`/`hk_hold`/`top_list`/`block_trade`、AkShare 东财资金流/两融/龙虎榜/大宗 |
| 6 | 两融 / 北向 | 同上（`margin*`、`hk_hold`、`hsgt_top10`、`moneyflow_hsgt`） | 证券 × 交易日 | 两融 T+1 09:00；北向持股 T+1 08:00 | rzye、rzmre、rzche、rqye、rqyl、rqmcl、rzrqye；shareholding、holding_ratio、holding_value | Tushare、AkShare `stock_margin_*`/`stock_hsgt_*`、交易所两融专栏 |
| 7 | 股东 / 事件 | `top10_holders`、`top10_floatholders`、`holder_number`、`holder_trade`、`pledge_stat`、`share_float`、`repurchase`、`dividend`、`share_change`、`suspension`、`abnormal`、`risk_warning` | 证券 × 报告期/公告日/事件日 | 不定期，盘后 | holder_name、hold_amount、hold_ratio、change_vol、pledged_amount、float_date、ex_date、cash_div、stk_div、suspend_type | Tushare、AkShare、巨潮公告、交易所官网 |
| 8 | 分析师 / 新闻舆情 | `analyst_forecast`、`research_report`、`news_sentiment`、`interaction_qa` | 证券 × 发布日 × 机构/作者 | 实时/日 | eps_forecast、np_forecast、rating、org_name、analyst、title、pub_time、sentiment_score | Tushare 盈利预测/券商研报/新闻、AkShare `stock_profit_forecast_em`/`stock_research_report_em`/`stock_news_em`、互动易/上证 e 互动 |
| 9 | 宏观 / 行业 | `macro_cn`、`macro_global`、`sw_industry`、`em_industry`、`concept_member`、`index_constituent`、`index_daily` | 指标 × 期数；指数 × 成分 × 生效日 | 月/季/年；行业与成分调整不定期 | gdp、cpi、ppi、pmi、m2、lpr、shibor；sw_l1/l2/l3、in_date/out_date、weight、close | Tushare 宏观/指数/申万、AkShare、国家统计局、人民银行、中证指数、申万 |
| 10 | 另类数据 | `esg_rating`、`patent`、`supply_chain`、`fund_holding`、`factor_library`、`chip_distribution` | 证券 × 日期/报告期 | 不定期 | rating、score、patent_id、customer_ratio、hold_ratio、momentum、volatility、chip_winner_rate | Wind/iFinD/Choice、CSMAR/CNRDS、Qlib Alpha158/360、Tushare 筹码/因子库、RQData 因子 |

### 1.2 各域要点

**① 证券主数据（Security Master）**
- 统一主键建议 `security_id = exchange + '.' + code`（如 `600000.SH`、`000001.SZ`、`920001.BJ`），同时保留供应商代码（Tushare `600000.SH`、BaoStock `sh.600000`、QMT `600000.SH`、东财 `secid=1.600000`、Wind `600000.SH`）。
- 必备属性：交易所、板块（沪主板/科创板/深主板/创业板/北交所）、上市日、退市日、上市状态（L/D/P）、曾用名与 ST 区间、总股本/流通股本/自由流通股本、每手股数、涨跌幅规则、所属行业（申万/中信/东财/巨潮）。
- 北交所新旧代码：自 **2025-10-09** 起北交所全部股票统一使用 **920** 号段，原 43、83、87 开头代码停用（来源：[AkShare 股票数据文档](https://akshare.akfamily.xyz/data/stock/stock.html)）；Tushare 提供「北交所新旧代码对照」（doc_id=375），主数据必须做旧码→新码映射。

**② 行情 / 复权**
- 日线：未复权 OHLCV + `pre_close` + `pct_chg` + 成交量/额 + 复权因子；A 股成交量单位常见「手」（Tushare `vol` 为手、`amount` 为千元；东财 `push2his` 成交量单位为手、成交额为元；BaoStock `volume` 为股、`amount` 为元——跨源必须统一，见第 4 节）。
- 分钟线：1/5/15/30/60 分钟；科创板/创业板有盘后固定价格交易（15:05–15:30），Tushare `daily` 自 2026-07-06 起提供 `ah_vol/ah_amount`（盘后成交量/额），常规 `vol/amount` 不含盘后。
- Tick：Level-1 快照（3 秒切片）与逐笔成交；全 A 全量 Tick 是 TB 级，个人通常只落日线 + 少量分钟/Tick 研究样本。

**③ 财务三表与 PIT**
- 三表：利润表（`income`）、资产负债表（`balancesheet`）、现金流量表（`cashflow`）；派生指标：`fina_indicator`（ROE、毛利率、净利率、资产负债率、周转率、同比增速、单季指标）、`fina_audit`（审计意见）、`fina_mainbz`（主营构成）。
- 预告/快报早于正式财报：`forecast`（业绩预告）、`express`（业绩快报）是重要的「早于报表」的 PIT 信息。
- 披露时间表：`disclosure_date`（预约披露日 `pre_date`、实际披露日 `actual_date`、修改日 `modify_date`）；三表内 `ann_date`（公告日期）与 `f_ann_date`（实际公告日期）用于 as-of。
- 报告期节奏：一季报 4 月 30 日前、半年报 8 月 31 日前、三季报 10 月 31 日前、年报次年 4 月 30 日前；业绩预告/快报时点更早且不强制全量。

**④ 估值 / 每日指标**
- 日频：PE（静态/ttm）、PB、PS（静态/ttm）、股息率（`dv_ratio`、`dv_ttm`）、换手率（`turnover_rate`、`turnover_rate_f`）、量比、总/流通/自由流通股本、总/流通市值、涨跌停状态 `limit_status`（0 平盘、1 上涨非涨停、2 涨停非一字、3 一字涨停、4 下跌非跌停、5 跌停非一字、6 一字跌停）。
- 注意 Tushare `daily_basic.pe` 为「总市值/净利润，亏损为空」，`pb` 为「总市值/(净资产-其他权益工具)」，`dv_ratio` 为「除息日发生在去年期间的派现」口径（见 [Tushare 每日指标](https://tushare.pro/document/2?doc_id=32)）。

**⑤ 资金流**
- 个股资金流按成交单大小分档：小单/中单/大单/超大单的买入量、买入额、卖出量、卖出额、净额；Tushare `moneyflow`（2000 积分，交易日 19 点更新），以及 `moneyflow_dc`（东财口径）、`moneyflow_ths`（同花顺口径）——不同供应商算法不同，不可混用。
- 板块/大盘资金流（`moneyflow_ind_dc`、`moneyflow_mkt_dc` 等）只作参考。

**⑥ 两融 / 北向**
- 两融：市场汇总 `margin`（2010 年起，每日 9 点更新）、个股明细 `margin_detail`（2010 年起）、标的名单 `margin_secs`（盘前）。字段：融资余额 `rzye`、融资买入额 `rzmre`、融资偿还额 `rzche`、融券余额 `rqye`、融券余量 `rqyl`、融券卖出量 `rqmcl`、融资融券余额 `rzrqye`。
- 北向：`hk_hold`（沪深股通持股明细，2000 积分起，下一交易日 8 点）、`hsgt_top10`（十大成交股）、`moneyflow_hsgt`（沪深港通资金流向）。**披露口径近年多次变化**：2024-05-13 起北向实时成交额改为盘后披露，2024-08-19 起每日净买入等数据进一步收紧为按季度披露（按公开报道，未逐条核实交易所原文），做北向因子必须核对数据截止日与口径断点。

**⑦ 股东 / 事件**
- 股东：十大股东、十大流通股东、股东户数、股东增减持、管理层薪酬与持股、股权质押（统计/明细）、限售解禁、回购、增发、大宗交易、龙虎榜、异常波动、停复牌、ST/退市名称变更、分红送转、股本变动。
- 高频事件：分红预案/实施（`div_proc`）、业绩预告、重大合同、诉讼、问询函、监管处罚——后三类多需从巨潮公告或交易所问询函栏目抓取。

**⑧ 分析师 / 新闻舆情**
- 卖方：盈利预测（EPS/净利润/PE 预测、评级、机构、分析师、预测年度）、研报全文/摘要、评级调整、目标价、一致预期。
- 新闻舆情：个股新闻、快讯、公告摘要、互动易问答、社交媒体；需做去重、实体对齐（公司简称→证券代码）、时间戳到秒、情感打分。舆情因子回测要特别小心「发布时间 vs 入库时间」和「新闻被改写/删除」。

**⑨ 宏观 / 行业**
- 宏观：GDP、CPI、PPI、PMI、M2、社融、LPR、Shibor、汇率、国债收益率；发布频率低但修订多（GDP 初值/终值、社融修订），需保留发布日与修订版本。
- 行业：申万 2021 版一/二/三级（含历史成分进出日期 `in_date/out_date`）、中信、东财行业与概念板块、同花顺概念（成分变动快、PIT 弱）；指数成分与权重（中证/国证系列，半年调整）。

**⑩ 另类数据**
- ESG 评级、专利、供应链、招投标、招聘、卫星/物流、电商销量、基金持仓（公募季报）、筹码分布（东财/同花顺估算）、因子库（Qlib Alpha158/Alpha360、Tushare 因子库、RQData 因子）、文本情绪。
- 特点：贵、样本短、覆盖不均、口径黑箱；建议只做小比例卫星仓位研究，必须做覆盖率与存活偏差审计。

---

## 2. 数据源逐项对比

### 2.1 总览

| 数据源 | 类型 | 费用/门槛 | 覆盖与历史 | 复权/财务 PIT | 稳定性/限流 | 许可注意 |
|---|---|---|---|---|---|---|
| AkShare | 开源 Python 聚合 | 免费（MIT） | 全 A 行情、财务、股东、资金、宏观、另类；历史随上游 | 提供前/后复权参数；PIT 弱，需自建 | 无 SLA，依赖上游改版；建议低并发 | MIT 代码许可 ≠ 上游数据许可；不可转售 |
| Tushare Pro | 持牌数据平台 API | 积分制：120 起；核心 2000 起 | 全 A 日/周/月/分钟、财务、两融、资金、指数、宏观 | 日线未复权+`adj_factor`；三表带 `ann_date/f_ann_date`；无历史版本快照 | 积分越高频次越高；5000 分 500 次/分 | 账号 token 不得共享；数据不得转售 |
| BaoStock | 免费证券数据 SDK | 免费 | 全 A 日/分钟、复权、财务季频、行业、指数 | `adjustflag` 1/2/3；`pubDate` 可做 PIT | 自有服务器，稳定但更新较慢 | BSD；免费用于研究 |
| 东财 `push2/push2his` | 公开行情 HTTP | 免费 | 全 A 实时快照、日/分钟 K、复权 | `fqt=0/1/2`；无 PIT | 无 SLA、IP 限流、字段可能变 | 仅研究；不得批量转售/商用 |
| 东财 `datacenter-web` | 数据中心 HTTP | 免费 | 龙虎榜、大宗、两融、股东、质押、研报等 | 弱 | 无 SLA；有分页上限 | 同上 |
| 东方财富 Choice | 商业终端+量化 API | 付费 | 全市场全品种 | 支持较完整（以合同为准） | 商业 SLA | 终端/API 许可，禁止再分发 |
| 新浪行情 | 公开 HTTP | 免费 | 实时、日线、分钟 | 支持复权参数（按公开资料） | 需 Referer，GBK，易限流 | 仅研究 |
| 腾讯行情 | 公开 HTTP | 免费 | 实时快照（实测含北交所）、日/分钟 K（按公开资料） | 复权 K 线（按公开资料） | GBK，无 SLA | 仅研究 |
| 同花顺（免费公开） | 网页/客户端/问财 | 免费 | 行情、概念、资金流、人气榜 | 弱 | 反爬较强 | 仅研究 |
| 同花顺 iFinD | 商业终端+API | 付费 | 全市场、宏观、行业、另类 | 支持较完整 | 商业 SLA | 许可限制再分发 |
| JoinQuant / JQData | 量化平台+数据 API | 付费/试用 | A 股全品类、因子、指数成分 | 财务按公告日；指数成分可按日查 | 平台稳定 | 仅平台内/授权使用 |
| 米筐 RQData | 量化数据 API | 付费/试用 | A 股/港股/期货/期权/因子 | 提供 PIT 财务接口 | 商业 SLA | 禁止转售 |
| Wind | 商业终端+API | 付费（按终端） | 全市场全品种、EDB、企业库 | 支持较完整 | 商业 SLA | 按终端授权，严格禁止再分发 |
| CSMAR | 学术数据库 | 机构订阅 | 股票、财务、治理、并购、分析师等专题 | 提供公告日/重述版本（按库） | 校内 IP/API | 学术许可 |
| CNRDS | 学术数据库 | 机构订阅 | 财务、治理、ESG、文本、专利、供应链 | 视专题 | 校内 IP/API | 学术许可 |
| QMT / miniQMT（XtQuant） | 券商交易终端+Python | 开户达标后免费 | 沪深 A 股 2005 年至今行情、财务、基本面；分钟/Tick | 财务/公告字段以券商下发为准；复权参数 | 依赖 MiniQMT 在线；券商差异 | 仅绑定账户自用 |
| PTrade | 券商量化终端 | 开户达标后免费 | 行情、财务、回测、交易 | 以券商版本为准 | 券商差异大 | 仅绑定账户自用 |
| 上交所官网 | 官方披露 | 免费 | 沪市行情、成交、两融、公告、停复牌 | 公告级 PIT | 反爬、无批量 SLA | 官方版权，注明来源 |
| 深交所官网 | 官方披露 | 免费 | 深市行情、市场总貌、两融、公告、产品目录 | 公告级 PIT | 反爬、接口可能变 | 官方版权 |
| 北交所官网 | 官方披露 | 免费 | 北交所行情、公告、上市审核 | 公告级 PIT | 反爬 | 官方版权 |
| 巨潮资讯网 | 官方指定披露 | 免费（数据平台付费） | 沪深京公告全文、F10、互动易 | `announcementTime` 精确到日 | 免费查询有分页限制 | 公告原文版权 |
| 中证指数公司 | 官方指数机构 | 免费 | 指数行情、成分、权重、调整公告 | 历史调整公告可重建 PIT | 文件下载为主 | 官方版权 |
| 申万宏源研究所 | 官方行业分类 | 免费/授权 | 申万一/二/三级行业与历史成分 | 含 `in_date/out_date` | 以官方发布为准 | 官方版权 |
| Qlib | 开源研究框架+数据脚本 | 免费（MIT） | 官方 cn_data 日线/1min 研究快照、Alpha158/360 | 复权价归一；PIT Provider 框架 | 静态数据包可能不再更新 | MIT |
| Kronos | 开源 K 线基础模型 | 免费（MIT） | 非数据源；微调示例用 Qlib A 股数据 | 不提供 | — | MIT；模型权重在 Hugging Face |
| RESSET 锐思 | 学术数据库 | 机构订阅 | 股票、财务、宏观、专题 | 视库 | 校内 IP | 学术许可 |
| 国家统计局 | 官方宏观 | 免费 | GDP/CPI/PPI/PMI 等 | 发布日+修订 | 反爬 | 官方版权 |
| 中国人民银行 | 官方宏观金融 | 免费 | M2、社融、LPR、利率、汇率 | 发布日 | 反爬 | 官方版权 |
| 互动易 / 上证 e 互动 | 官方互动平台 | 免费 | 投资者问答 | 发帖时间 | 反爬 | 官方版权 |
| 交易所授权 Level-1/L2 | 持牌行情 | 付费 | 实时/逐笔/委托队列 | 不适用 | 高可用 | 交易所行情许可，严格限制再分发 |

> 详细 13 列对比（含 `key_interfaces`、`strengths`、`limitations`、`url`、`verified`）见 [data_sources.csv](./data_sources.csv)。

### 2.2 逐项详评

#### A. 开源聚合与免费 SDK

**AkShare（已核实，文档版本 1.20.94，最后更新 2026-12-25）**
- 访问方式：`pip install akshare`，Python 函数即接口；也可用 AKTools 暴露 HTTP（[文档](https://akshare.akfamily.xyz/data/stock/stock.html)）。
- 费用：免费，MIT 代码许可；无积分、无 token。
- 覆盖：股票行情（A/B/H/美股）、财务与主营、股东与机构、发行上市分红、估值、资金与交易、板块热度、研报预测资讯、ESG；另有期货、债券、期权、基金、指数、宏观、另类、日历。A 股相关函数示例：
  - 行情：`stock_zh_a_spot_em`、`stock_zh_a_hist`（东财，`adjust="qfq"/"hfq"/""`）、`stock_zh_a_hist_min_em`、`stock_zh_a_daily`（新浪）、`stock_zh_a_hist_tx`（腾讯）、`stock_zh_a_tick_tx_js`（分笔）。
  - 主数据：`stock_info_a_code_name`、`stock_info_sh_name_code`、`stock_info_sz_name_code`、`stock_info_bj_name_code`、`stock_individual_info_em`、`stock_zh_a_st_em`、`stock_zh_a_new_em`、`stock_zh_a_stop_em`（两网及退市）。
  - 财务：`stock_financial_abstract`、`stock_financial_analysis_indicator`、`stock_financial_report_sina`、`stock_balance_sheet_by_report_em`、`stock_profit_sheet_by_report_em`、`stock_cash_flow_sheet_by_report_em`、`stock_yjbb_em`、`stock_yjyg_em`、`stock_yjkb_em`、`stock_zygc_em`。
  - 资金/两融：`stock_individual_fund_flow`、`stock_market_fund_flow`、`stock_sector_fund_flow_rank`、`stock_margin_sse`、`stock_margin_szse`、`stock_margin_detail_sse`、`stock_margin_detail_szse`、`stock_lhb_detail_em`、`stock_dzjy_mrmx`、`stock_hsgt_fund_flow_summary_em`、`stock_hsgt_hold_stock_em`、`stock_hsgt_top10`。
  - 股东/事件：`stock_gdfx_top_10_em`、`stock_gdfx_free_top_10_em`、`stock_zh_a_gdhs`、`stock_hold_management_detail_em`、`stock_restricted_release_queue_em`、`stock_gpzy_pledge_ratio_em`、`stock_tfp_em`、`stock_dividend_cninfo`、`stock_share_change_cninfo`、`stock_zh_a_disclosure_report_cninfo`。
  - 指数/行业：`stock_zh_index_daily_em`、`index_stock_cons_csindex`、`stock_board_industry_name_em`、`stock_board_concept_name_em`、`stock_board_industry_cons_em`、`stock_research_report_em`、`stock_profit_forecast_em`、`stock_news_em`、`tool_trade_date_hist_sina`。
  - 说明：以上函数名来自 AkShare 公开文档目录与长期公开资料，本轮只逐页核实了目录与总览，个别函数签名/可用性以安装版本为准（`ak.search()` 可检索）。
- 历史长度：随上游而异；东财日线可回溯至 1990 年代，分钟线通常较短（如 1 分钟近 5 个交易日、5/15/30/60 分钟更长），实时快照仅当日。
- 更新频率：实时/日频，跟随上游页面更新。
- 复权/PIT：`adjust` 参数提供前/后复权；财务接口多数按报告期展示，PIT 需自己结合公告日；`isST`/停牌状态可从东财/新浪接口取。
- 稳定性/限流：无 SLA；上游页面改版会导致函数失效（文档有 1.20.0 迁移说明）；批量抓取易被东财/新浪限流，建议 1–3 并发、加缓存、失败重试与版本锁定。
- 许可：代码 MIT；抓取到的数据版权归上游，不得转售或大规模再分发。

**Tushare Pro（已核实权限表、daily、daily_basic、积分规则）**
- 访问方式：`pip install tushare`；`pro = ts.pro_api(token)`；也支持 HTTP（`http://api.tushare.pro`，POST `api_name`、`token`、`params`、`fields`）。[权限总表](https://tushare.pro/document/2?doc_id=108)、[平台积分](https://tushare.pro/document/1?doc_id=13)。
- 费用/积分（官方页面原文整理）：
  - 注册新用户 100 分 + 完善真实资料 20 分 = 120 分；推荐有效用户 50 分/人；贡献代码/文章/答疑可加分；也可通过权限中心付费获取积分或单独权限；积分一年有效、不消耗不扣减；付费不支持退款。
  - 120 分：`daily`（未复权日线，全部历史，交易日 15–17 点入库，停牌不提供数据，**每分钟 50 次**）、`new_share`、`shibor_lpr`、`libor`、`hibor` 等。
  - 2000 分：`weekly`、`monthly`、`pro_bar`（复权行情，全部历史）、`daily_basic`、`income`、`balancesheet`、`cashflow`、`forecast`、`express`、`dividend`、`fina_indicator`、`fina_audit`、`fina_mainbz`、`disclosure_date`、`top_list`、`top_inst`、`pledge_detail`、`pledge_stat`、`margin`、`margin_detail`、`repurchase`、`block_trade`、`stk_holdernumber`、`moneyflow`、`stk_holdertrade`、`stk_limit`、`hk_hold`、`index_daily`、`index_weight`、`index_classify`、`index_member_all` 等。
  - 3000 分：`share_float`（限售解禁）。
  - 4000 分：`index_dailybasic`（大盘指数每日指标）。
  - 5000 分：`fund_portfolio`、`fund_adj` 等；基础 5000 分每分钟 500 次、单次 6000 条（`daily` 说明：一次请求约等于一只股票 23 年历史）。
  - 高频/分钟/实时分钟、筹码分布、集合竞价、THS/DC 资金流等特色接口需更高积分或单独权限（官方权限页按项标注，本轮未逐项核实）。
- 历史长度：`daily` 全部历史；`margin`/`margin_detail` 2010 年起；`top_list`/`top_inst` 2005 年起；`pledge_detail` 2004 年起；`pledge_stat` 2014 年起；`repurchase` 2011 年起；`shibor` 2006 年起；`lpr` 2013 年起。其余接口在各自文档页标注。
- 更新频率（官方）：`daily` 交易日 15–17 点；`daily_basic` 15–17 点；`weekly` 周五 15–17 点；`monthly` 每月；`income/balancesheet/cashflow/fina_indicator` 实时更新；`top_list/top_inst` 每日 20 点；`pledge_*` 21 点；`margin/margin_detail` 每日 9 点；`repurchase` 定时；`block_trade` 21 点；`moneyflow`/`stk_holdertrade` 19 点；`stk_limit` 9 点；`hk_hold` 下一交易日 8 点；`new_share` 19 点。
- 复权/PIT：`daily` 未复权；`adj_factor` 复权因子（按公开资料 2000 分档）；`pro_bar` 支持 `adj='qfq'/'hfq'/'none'`，但官方说明复权行情「每月更新」，不适合当日内复权主数据。财务表带 `ann_date`/`f_ann_date`/`report_type`/`update_flag`，`disclosure_date` 有 `pre_date`/`actual_date`/`modify_date`；但接口返回的是**当前最新版本**，历史重述值可能覆盖，严格 PIT 需按公告日自行快照。
- 稳定性/限流：商业 API，稳定性较好；频次随积分提升；单次返回条数上限 6000（`daily_basic` 等），全市场按 `trade_date` 循环；`daily` 官方建议按日期循环而非按股票循环。
- 许可：账号 token 仅限本人；数据不得转售、不得公开分发；商用需按平台条款。

**BaoStock（PyPI 页面已核实：0.9.4，2026-09-21 发布，BSD）**
- 访问方式：`pip install baostock`；`bs.login()` → `rs = bs.query_history_k_data_plus(...)` → `rs.next()/get_row_data()` → `bs.logout()`；匿名登录即可用。
- 费用：完全免费，BSD License（[PyPI](https://pypi.org/project/baostock/)）。
- 覆盖：A 股（沪深）日/分钟 K 线、复权因子、分红、季频财务（盈利/营运/成长/偿债/现金流/杜邦）、业绩快报/预告、行业分类、指数、交易日历、证券基本资料。官方定位「免费的中国股票市场数据」。
- 历史长度（按公开资料，官网本轮为 JS 渲染未抓到，未核实）：日线约 1990-12-19 起；5/15/30/60 分钟约 1999-07-26 起；季频财务约 2007 年起（部分指标更早）。
- 字段（PyPI 示例已核实）：`date,code,open,high,low,close,preclose,volume,amount,adjustflag,turn,tradestatus,pctChg,peTTM,pbMRQ,psTTM,pcfNcfTTM,isST`；`adjustflag` 3 不复权、2 前复权、1 后复权；`frequency="d/w/m/5/15/30/60"`。
- 更新频率：日线收盘后（通常当日 17:00–19:00 后可用，具体以官网为准）；财务季频。
- PIT：K 线自带 `tradestatus`、`isST`、`peTTM` 等当日状态，适合做历史状态；财务查询返回 `pubDate`（公告日）与 `statDate`（报告期），可按 `pubDate` 做 PIT（按公开资料）。
- 稳定性/限流：自有数据服务器，单次请求返回上限较大；社区反馈高峰/季报期较慢；不适合高频实时。
- 许可：BSD；数据仅限研究使用。

**东方财富 `push2` / `push2his` 直连（本轮实测已核实）**
- 实时列表：`https://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048&fields=f12,f14,f2,...`；`fs` 覆盖深主板、创业板、沪主板、科创板、北交所；本轮 `pz=1` 返回 `data.total=5939`，`diff[0]={"f2":263.5,"f12":"688815","f14":"N羲禾"}`。常用字段：`f12` 代码、`f14` 名称、`f2` 最新价、`f3` 涨跌幅、`f4` 涨跌额、`f5` 成交量、`f6` 成交额、`f7` 振幅、`f8` 换手率、`f9` 市盈率动态、`f10` 量比、`f15` 最高、`f16` 最低、`f17` 今开、`f18` 昨收、`f20` 总市值、`f21` 流通市值、`f23` 市净率、`f24` 60 日涨跌幅、`f25` 年初至今、`f115` 市盈率 TTM、`f100` 行业、`f102` 地区、`f103` 概念。
- 历史 K 线：`https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=1.600000&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=19900101&end=20500101&lmt=1000000`。本轮实测 `secid=1.600000`、`klt=101`、`fqt=1`、`beg=20261220` 返回 5 根日 K，`dktotal=6457`；`klines` 每行依次为 `日期,开盘,收盘,最高,最低,成交量(手),成交额(元),振幅,涨跌幅,涨跌额,换手率`。`klt`：1/5/15/30/60 分钟、101 日、102 周、103 月；`fqt`：0 不复权、1 前复权、2 后复权；`secid` 前缀 1=沪市、0=深市/北交所（北交所具体前缀以实测为准）。
- 费用：免费公开接口，无需 token。
- 历史长度：日 K 可至 1990 年代（`dktotal` 为累计交易日数）；分钟 K 受 `lmt` 与上游限制，通常仅近期。
- 更新频率：实时（交易时段）/盘后。
- 复权/PIT：`fqt` 直接返回前/后复权价；无财务 PIT，无历史版本。
- 稳定性/限流：无 SLA、无文档承诺；`push2` 有 `svr` 节点轮换；高频/多线程易被限流或返回空；字段含义可能调整；`fltt=2` 时价格已除权/格式化。
- 许可：公开网页接口，仅研究用途，不得商业转售或大规模爬取。

**东方财富数据中心 `datacenter-web.eastmoney.com`（按公开资料，本轮未逐接口核实）**
- 访问方式：`https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_...&columns=ALL&filter=...&pageNumber=1&pageSize=500&sortColumns=...&sortTypes=-1`；AkShare 的龙虎榜、大宗交易、融资融券、股东户数、质押、解禁、研报等函数多数封装自此。
- 费用：免费。
- 覆盖：龙虎榜、大宗交易、两融、股东户数、十大股东、质押、解禁、分红、研报、机构调研、北向持股等。
- PIT：弱，多为当前最新数据；公告类可按日期过滤。
- 稳定性：无 SLA，`reportName` 与 `filter` 字段偶有变更；分页上限约 500 条/页（按公开资料）。
- 许可：同东财公开接口。

**新浪财经行情（按公开资料；本轮 `hq.sinajs.cn` 返回不支持的内容类型，未核实字段）**
- 访问方式：`https://hq.sinajs.cn/list=sh600000,sz000001`，必须带 `Referer: https://finance.sina.com.cn`，返回 GBK 文本；历史日线 `https://finance.sina.com.cn/realstock/company/sh600000/hisdata/klc_kl.js` 或通过 AkShare `stock_zh_a_daily`；分钟 `stock_zh_a_minute`。
- 费用：免费。
- 覆盖：沪深 A 股实时快照、日线、分钟线；北交所支持情况按公开资料较弱。
- 复权/PIT：AkShare 新浪日线支持 `adjust="qfq"/"hfq"`；无 PIT。
- 稳定性：无 SLA，Referer 校验、IP 限流、编码坑；适合备用。
- 许可：仅研究。

**腾讯行情 `qt.gtimg.cn`（本轮实测已核实）**
- 访问方式：`https://qt.gtimg.cn/q=sh600000,sz000001,bj920001`，返回 GBK 编码的 `v_sh600000="1~浦发银行~600000~10.90~10.81~10.83~..."` 以 `~` 分隔的约 80+ 字段。本轮实测三只均返回，北交所 `bj920001`（纬达光电）最新价 8.70、涨跌幅 -3.44%，说明该端点已覆盖 920 号段。
- 历史 K 线（按公开资料）：`https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh600000,day,,,640,qfq`（`qfq/hfq/` 空为不复权）；分钟 `param=sh600000,m5,,,320,qfq`。本轮未核实该端点。
- 费用：免费。
- 稳定性：无 SLA；单次批量代码数有限（约 60 只，按公开资料）；字段位置需按官方/社区解析表核对。
- 许可：仅研究。

**同花顺免费公开数据（按公开资料）**
- 访问方式：网页/客户端/问财（`iwencai.com`）、同花顺数据中心（`data.10jqka.com.cn`）、AkShare 的 `stock_board_concept_name_ths`、`stock_fund_flow_individual`、`stock_comment_em` 等（部分实际走东财）。
- 费用：免费。
- 覆盖：行情、概念/行业板块、资金流、人气榜、涨跌停、千股千评、盈利预测。
- PIT：弱；概念板块成分变动快且历史成分难还原。
- 稳定性：反爬强（`hexin-v` 等参数），接口变更频繁。
- 许可：仅研究。

#### B. 商业终端与量化数据 API

**同花顺 iFinD（官网本轮仅取到标题，按公开资料）**
- 访问方式：iFinD 金融数据终端 + Excel 插件 + Python/Matlab/C++ API（`iFinD API`，需账号授权）；数据接口文档随终端。
- 费用：付费订阅，按模块/账号数报价（未公开，按公开资料）。
- 覆盖：全 A 股、港股、基金、债券、期货、期权、宏观、行业、另类；财务数据、一致预期、公司治理、ESG、产业链。
- 历史：长历史（日线可至 1990 年代，具体以合同为准）。
- 复权/PIT：支持前/后复权、复权因子；财务数据按公告日，支持 PIT 查询（以官方文档为准）。
- 稳定性：商业 SLA；API 有并发/流量限制。
- 许可：终端/API 许可，禁止再分发。

**东方财富 Choice（官网本轮仅取到标题，按公开资料）**
- 访问方式：Choice 金融终端 + Excel + 量化接口 `EMQuantAPI`（Python/MATLAB/C++ 等），需账号。
- 费用：付费订阅（按公开资料）。
- 覆盖：全市场行情、财务、估值、资金流、研报、宏观、债券、基金；与东财数据同源。
- PIT：支持较好（以合同与文档为准）。
- 稳定性：商业 SLA。
- 许可：按终端/API 授权，禁止转售。

**Wind（官网已核实产品线，价格与 API 细节按公开资料）**
- 访问方式：Wind 金融终端（WFT）+ Wind Python API（`WindPy`：`w.start()`、`w.wsd()`、`w.wss()`、`w.wset()`、`w.edb()`）+ Excel 插件；另有 EDB 经济数据库、企业库、ESG。
- 费用：付费，按终端/模块报价（公开资料：单个终端年费数万元人民币量级，具体未核实）。
- 覆盖：A 股/港股/全球、债券、基金、期货、期权、宏观、行业、公司治理、ESG、一致预期、另类。
- 历史：长历史、质量高；财务数据支持按报告期/公告日查询（PIT 以文档为准）。
- 稳定性：商业 SLA；API 有每日流量限额（按合同）。
- 许可：严格按终端授权，禁止将数据再分发或用于对外产品。

**JoinQuant / JQData（官网帮助页本轮为空，按公开资料）**
- 访问方式：聚宽策略平台在线研究/回测/模拟；JQData 通过 `jqdatasdk`：`auth(user, pwd)`、`get_price`、`get_fundamentals`、`get_all_securities`、`get_index_stocks`、`get_extras`、`get_money_flow`、`get_billboard_list`、`finance.run_query`、`get_trade_days`。
- 费用：平台基础策略研究可免费使用；JQData 提供试用，正式按账号/流量付费（价格未核实）。
- 覆盖：A 股、指数、基金、期货；财务、估值、资金流、龙虎榜、指数成分与权重、行业分类、因子。
- 历史：股票日线约 2005 年起（按公开资料，未核实）；分钟数据较短。
- PIT：`get_fundamentals(query, date=...)` 按指定日期可见数据返回；`get_index_stocks(index_symbol, date=...)` 支持历史成分；财务按公告日。
- 稳定性：平台较稳定；JQData 有流量配额。
- 许可：仅平台/授权账号使用，禁止转售。

**米筐 RQData（官网重定向/404，按公开资料）**
- 访问方式：`pip install rqdatac`；`rqdatac.init(username, password)`；`get_price`、`get_fundamentals`、`get_instruments`、`get_index_weights`、`get_factor`、`get_pit_financials`、`get_trading_calendars`、`get_industry`。
- 费用：付费（个人版/机构版/试用，价格未核实）。
- 覆盖：A 股、港股、期货、期权、基金、指数、因子；财务 PIT、一致预期。
- 历史：A 股日线约 2005 年起（按公开资料，未核实）；提供 Tick/分钟（按版本）。
- PIT：`get_pit_financials` 明确按公告日返回历史可见财务；指数权重可按日期取。
- 稳定性：商业 SLA；API 有配额。
- 许可：禁止转售/再分发。

#### C. 学术数据库

**CSMAR（官网本轮仅取到标题，按公开资料）**
- 访问方式：机构订阅，校内 IP/账号登录 `data.csmar.com`；提供 CSMAR Python API（`csmarapi`）与批量下载。
- 费用：高校/机构订阅（价格未公开）。
- 覆盖：股票市场交易、财务报表、财务指标、公司治理、并购重组、分析师预测、机构投资者、股权分置、停复牌、涨跌停、IPO、分红、ESG 等专题库。
- 历史：多数库自 1990 年代/2000 年代起。
- PIT：财务报表库通常含公告日期与重述版本；研究时需按公告日筛选。
- 稳定性：学术平台，批量下载有限额。
- 许可：学术研究许可，不得商用/再分发。

**CNRDS（官网登录页已核实存在，按公开资料）**
- 访问方式：`www.cnrds.com`，高校机构订阅，IP/账号登录；数据以 Excel/Stata 导出为主。
- 费用：机构订阅。
- 覆盖：上市公司财务、股价、公司治理、ESG、文本分析（年报/研报）、专利、供应链、基金、债券等。
- PIT：视专题；文本类有发布日期。
- 许可：学术许可。

**RESSET 锐思（按公开资料）**
- 访问方式：机构订阅，`www.resset.com`；数据库检索/导出。
- 覆盖：股票、财务、宏观、基金、债券、衍生品、专题。
- 许可：学术许可。

#### D. 券商交易终端（QMT / miniQMT / PTrade）

**QMT / miniQMT（迅投知识库已核实）**
- 访问方式：通过券商开通 QMT/miniQMT 权限；XtQuant 是基于 MiniQMT 的 Python 库（64 位 Python 3.6–3.12）；运行前必须先启动 MiniQMT 客户端（[快速开始](https://dict.thinktrader.net/nativeApi/start_now.html)）。
- 模块：`XtQuant.XtData`（行情）与 `XtQuant.Xttrade`（交易）。行情：历史和实时 K 线、分笔/Tick、财务数据、合约基础信息、板块与行业分类；交易：报单、撤单、查询资产/委托/成交/持仓、资金与持仓主推。
- 常用接口（按公开资料）：`xtdata.download_history_data`、`xtdata.get_market_data_ex`、`xtdata.get_full_tick`、`xtdata.subscribe_quote`、`xtdata.get_financial_data`、`xtdata.get_stock_list_in_sector`、`xtdata.get_instrument_detail`、`xtdata.get_trading_dates`、`xtdata.get_divid_factors`；交易：`xttrader.XtQuantTrader`、`order_stock`、`cancel_order_stock`、`query_stock_asset`、`query_stock_positions`、`query_stock_orders`、`query_stock_trades`。
- 费用：开户并满足券商门槛后免费（门槛各券商不同）。
- 覆盖/历史：知识库称股票数据「2005 年至今沪深 A 股全面的行情、财务、基本面等数据」；分钟/Tick 历史长度以券商下发为准；北交所支持情况因券商版本而异。
- 复权/PIT：`get_market_data_ex` 支持 `dividend_type="none"/"front"/"back"/"front_ratio"/"back_ratio"`；财务数据按公告日返回（按公开资料）；无完整历史版本快照。
- 稳定性：依赖本地 MiniQMT 在线与券商服务器；盘后下载历史数据需等待；不同券商权限/品种不同。
- 许可：仅绑定账户自用，不得转售。

**PTrade（按公开资料；官网 `ptrade.cn` 本轮连接超时）**
- 访问方式：券商提供的 PTrade 量化交易终端，Python 策略，客户端/服务器端运行；开通需券商权限。
- 常用接口（按公开资料）：`initialize`、`handle_data`、`before_trading_start`、`after_trading_end`、`run_daily`、`get_history`、`get_history_fundamental`、`get_snapshot`、`get_trade_days`、`get_all_trades_days`、`get_stock_info`、`get_stock_name`、`get_index_stocks`、`get_fundamentals`、`order`、`order_target`、`get_positions`、`get_open_orders`。
- 费用：开户达标后免费；覆盖与数据深度以券商版本为准；回测/交易一体；许可仅自用。

#### E. 官方数据源

**上交所官网（已核实站点存在，栏目路径以实际页面为准）**
- 访问方式：`www.sse.com.cn`；数据栏目含股票数据、债券、基金、融资融券、行情、公告、停复牌、新股；后台查询接口 `query.sse.com.cn`（需 Referer/UA，按公开资料）。
- 费用：免费。
- 覆盖：沪市主板+科创板证券列表、每日成交概况、融资融券、公告、停复牌、IPO 审核。
- PIT：公告原文与日期是最高等级的 PIT 证据；行情为官方口径。
- 稳定性：反爬、无批量 API SLA；页面改版会破坏爬虫。

**深交所官网（已核实「市场总貌」页面）**
- 访问方式：`www.szse.cn/market/overview/index.html`；数据接口 `www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=...`（按公开资料）；栏目含市场总貌、股票数据（基本概况/成交/指标排名/行业统计）、名称变更、暂停终止上市、融资融券、深港通、股票列表。
- 费用：免费；覆盖深市主板+创业板；官方公告与行情。
- PIT：公告、名称变更、暂停上市日期均可作为主数据变更依据。

**北交所官网（已核实）**
- 访问方式：`www.bse.cn`；栏目含行情信息、信息披露、上市公司公告、发行上市审核、近期上市、市场总貌。
- 覆盖：北交所全部 920 号段股票；本轮首页「近期上市」均为 920xxx（如 920097 泓毅股份、920113 邦泽创科）。
- 费用：免费；PIT 以公告日期为准；反爬。

**巨潮资讯网 cninfo（已核实）**
- 访问方式：`www.cninfo.com.cn`；公告查询 `POST http://www.cninfo.com.cn/new/hisAnnouncement/query`（参数 `stock`、`tabName`、`pageSize`、`pageNum`、`column`、`category`、`plate`、`seDate`、`searchkey`、`secid`、`sortName`、`sortType`、`isHLtitle`，按公开资料）；股票列表 `http://www.cninfo.com.cn/new/data/szse_stock.json`；公告 PDF `static.cninfo.com.cn/finalpage/...`；另有 `webapi.cninfo.com.cn` 数据平台（付费 API）。
- 费用：公告检索免费；数据平台付费。
- 覆盖：深交所指定信息披露平台（深证信运营），覆盖深市/沪市/北交所公告、F10、互动易、融资融券、大宗交易、限售解禁、股东数据。
- PIT：`announcementTime` 精确到日（部分到时分），公告原文可查；是财务重述、分红、诉讼、问询函的最终证据。
- 稳定性：免费查询有分页限制（约 30 条/页，按公开资料）；需限速。

**中证指数公司（按公开资料）**
- 访问方式：`www.csindex.com.cn`；指数列表、样本股与权重下载、指数调整公告；AkShare `index_stock_cons_csindex` 封装。
- 覆盖：沪深 300、中证 500/1000/2000、中证 A500 等中证/国证系列；指数行情与估值。
- PIT：历史调整公告可重建成分变更；权重文件通常为月度/调整期快照。
- 许可：官方版权，注明来源。

**申万宏源研究所（按公开资料）**
- 访问方式：申万行业分类官网/申万宏源研究；Tushare `index_classify`（申万分类）、`index_member_all`（含 `in_date/out_date`）、`sw_daily`；AkShare 申万指数接口。
- 覆盖：申万 2021 版一/二/三级行业及历史成分；指数行情。
- PIT：`in_date/out_date` 可还原历史归属；但行业分类版本切换（2014/2021）需保留版本号。

**互动易 / 上证 e 互动（cninfo 导航已核实存在 irm.cninfo.com.cn）**
- 访问方式：`irm.cninfo.com.cn`（深市）、`sns.sseinfo.com`（沪市）；Tushare 有上证/深证 e 互动问答接口（大模型语料栏目）。
- 费用：免费；PIT：发帖/回复时间；反爬。

#### F. 研究框架与模型自带数据

**Qlib（已核实文档）**
- 访问方式：`pip install pyqlib`；数据脚本 `python scripts/get_data.py qlib_data --target_dir ~/.qlib/qlib_data/cn_data --region cn`（日线）；`--interval 1min` 下载分钟数据到 `qlib_cn_1min`；也可 `download_data --file_name csv_data_cn.zip` 下载 CSV 样本再转 `.bin`。
- 费用：开源 MIT；数据随脚本从公开源下载，无需付费。
- 覆盖：中国 A 股日线（开高低收、成交量、成交额、因子等）与 1 分钟研究数据集；内置 Alpha158、Alpha360 两类特征集（中美市场均支持）；支持表达式引擎与高频数据集示例。
- 复权：官方文档明确 `.bin` 中价格是**复权价**，且 Qlib 把每只股票**首个交易日价格归一为 1**；`$close / $factor` 可还原原始成交价。不同数据源复权结果可能不同。
- PIT：框架提供 `PITProvider` 与基于文件的 PIT 数据库设计（[PIT 文档](https://qlib.readthedocs.io/en/latest/advanced/PIT.html)）；但自带 `cn_data` 是静态研究快照，财务 PIT 字段有限。
- 稳定性：数据包下载可用性取决于托管源；官方 `cn_data` 更新不频繁（按公开经验，截止日期可能停留在 2020 年前后，本轮未核实），适合做模型/因子原型，不适合作为每日生产主源。
- 许可：MIT；数据版权随原始来源。

**Kronos（已核实 README）**
- 定位：开源金融 K 线基础模型（AAAI 2026），在 45+ 全球交易所数据上预训练；**本身不是 A 股数据源**，不随仓库分发全 A 数据。
- 模型：Kronos-mini（4.1M 参数，上下文 2048）、Kronos-small（24.7M，512）、Kronos-base（102.3M，512）开源；Kronos-large（499.2M，512）未开源；Tokenizer 有 2k/base 两个版本；权重在 Hugging Face `NeoQuasar/...`。
- 数据要求：输入 DataFrame 需含 `open/high/low/close`，`volume/amount` 可选，附历史与未来时间戳；示例文件 `data/XSHG_5min_600977.csv`（5 分钟 K 线）。
- A 股微调示例：README 的 finetune 流程用 **Qlib 准备的 A 股日线数据**（`finetune/qlib_data_preprocess.py` → `train_tokenizer.py` → `train_predictor.py` → `qlib_test.py`），输出预测后做简单 Top-K 回测。说明 Kronos 的 A 股数据应从 Qlib 或自建数据底座供给。
- 许可：MIT；论文 arXiv:2508.02739。

**学术/开源数据集补充（按公开资料）**
- Qlib 之外，常见还有：OpenBB（聚合多源的开源投研终端，A 股支持依赖插件）、TuShare 社区分享数据集、Hugging Face 上的中文金融语料（新闻/研报/公告，质量参差）。使用前必须核查许可、时间戳、幸存者偏差与是否含未来信息。
- 本轮未核实任何第三方「全 A 历史 Level-2 免费打包」类资源，不建议在核心链路使用来源不明的数据。

---

## 3. 全 A 采集架构

### 3.1 总体架构

```
             ┌────────────── 调度（Airflow / Dagster / Prefect / Windows 计划任务）──────────────┐
             │  T日 15:05 收盘快照 → 16:00 Tushare daily → 17:00 daily_basic → 19:00 资金流/龙虎榜   │
             │  T+1 08:00 hk_hold → 09:00 两融 → 盘后公告/财报 → 周末 指数权重/行业/主数据复核       │
             └──────────────────────────────────────────────────────────────────────────────────┘
  官方/持牌源                 免费直连/聚合                      研究/另类
 交易所·巨潮·Tushare   ←   BaoStock·AkShare·东财·腾讯   ←   Qlib·Kronos·研报·ESG
        │                         │                              │
        ▼                         ▼                              ▼
 ┌──────────── RAW（不可变原件：JSON/CSV/Parquet + 请求参数 + 哈希 + 抓取时间）────────────┐
 │  raw/source=.../endpoint=.../trade_date=YYYYMMDD/ingest_date=YYYYMMDD/part-*.parquet      │
 └──────────────────────────────────────────┬───────────────────────────────────────────────┘
                                            ▼ 解析、类型转换、字段映射、去重
 ┌──────────── BRONZE（原始粒度、强类型、主键唯一、保留供应商原始字段）──────────────────────┐
 └──────────────────────────────────────────┬───────────────────────────────────────────────┘
                                            ▼ 标准化证券 ID、单位、交易日历对齐、复权因子、SCD2 维表
 ┌──────────── SILVER（规范化明细：日线/复权因子/三表/PIT 版本/两融/资金流/事件）─────────────┐
 └──────────────────────────────────────────┬───────────────────────────────────────────────┘
                                            ▼ 因子、面板、复权价、PIT 对齐、宽表
 ┌──────────── GOLD（回测面板：trade_date × security_id 的收益/因子/状态/行业/指数权重）────────┐
 └──────────────────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 存储分层与目录约定

- **raw（原始层）**：保存上游返回的原始 JSON/CSV/二进制，不做任何清洗；每个对象带 `_source`、`_endpoint`、`_request_params`、`_ingest_time`、`_row_count`、`_payload_sha256`、`_schema_version`。原始层只追加不修改，用于追溯与重放。
- **bronze（贴源层）**：列式 Parquet（zstd），字段名与上游一致，仅做类型转换与分区；按 `trade_date=YYYYMMDD` 分区，同一分区可含多来源 `source=` 子目录。
- **silver（规范层）**：统一 `security_id`、统一单位（价格元、成交量股、成交额元、市值元）、统一交易日历；主键 `(security_id, trade_date)` 或 `(security_id, end_date, report_type, ann_date)`；按 `trade_date` 分区；保留 `source`、`ingest_time`、`is_latest`。
- **gold（应用层）**：面向因子/回测的宽表与面板：`gold/equity_panel/trade_date=YYYYMMDD/`（收益、复权价、市值、估值、换手、涨跌停状态、行业、指数权重、停牌标记）；`gold/factor_panel`；`gold/financial_pit`（按 `ann_date` 分区，含 `available_from`）。
- 推荐目录：

```
ashare_lake/
  raw/source=tushare/endpoint=daily/trade_date=20261225/ingest_date=20261225/part-00000.parquet
  raw/source=em_push2his/endpoint=kline_daily/secid=1.600000/trade_date=20261225/part-00000.json
  bronze/equity_daily/source=tushare/trade_date=20261225/part-00000.parquet
  silver/equity_daily_bar/trade_date=20261225/part-00000.parquet
  silver/equity_adj_factor/trade_date=20261225/part-00000.parquet
  silver/financial_income/ann_date=20261030/part-00000.parquet
  silver/security_master_scd2/valid_from=20261225/part-00000.parquet
  gold/equity_panel/trade_date=20261225/part-00000.parquet
  meta/ingest_runs/dt=20261225/run_id=.../manifest.json
  meta/quality_reports/dt=20261225/report.json
```

- 引擎：单机 ≤ 数千万行用 DuckDB 直接查 Parquet；上亿行/并发查询用 ClickHouse（`MergeTree` 按 `trade_date` 月分区、`ORDER BY (security_id, trade_date)`）或 StarRocks；对象存储 MinIO/S3；元数据与调度用 PostgreSQL + Airflow/Dagster。
- 文件大小：单分区目标 128–512 MB；小文件做 compaction（每日合并）。

### 3.3 核心表 DDL（DuckDB 示例）

```sql
-- 证券主数据 SCD2
CREATE TABLE silver.security_master_scd2 (
  security_id      VARCHAR NOT NULL,      -- 600000.SH / 000001.SZ / 920001.BJ
  ts_code          VARCHAR NOT NULL,
  symbol           VARCHAR NOT NULL,
  exchange         VARCHAR NOT NULL,      -- SSE/SZSE/BSE
  board            VARCHAR NOT NULL,      -- MAIN_SH/STAR/MAIN_SZ/CHINEXT/BSE
  name             VARCHAR,
  list_status      VARCHAR,               -- L/D/P
  list_date        DATE,
  delist_date      DATE,
  total_share      DOUBLE,                -- 股
  float_share      DOUBLE,
  free_share       DOUBLE,
  sw_l1            VARCHAR,
  sw_l2            VARCHAR,
  sw_l3            VARCHAR,
  valid_from       DATE NOT NULL,
  valid_to         DATE,                  -- NULL = 当前有效
  is_current       BOOLEAN NOT NULL,
  source           VARCHAR,
  ingest_time      TIMESTAMP,
  PRIMARY KEY (security_id, valid_from)
);

-- 日线（未复权原始价 + 原始单位）
CREATE TABLE silver.equity_daily_bar (
  security_id  VARCHAR NOT NULL,
  trade_date   DATE NOT NULL,
  open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE, pre_close DOUBLE,
  change DOUBLE, pct_chg DOUBLE,          -- %
  vol DOUBLE,                             -- 统一为股
  amount DOUBLE,                          -- 统一为元
  ah_vol DOUBLE, ah_amount DOUBLE,        -- 盘后固定价格交易（如有）
  source VARCHAR NOT NULL,
  ingest_time TIMESTAMP,
  PRIMARY KEY (security_id, trade_date, source)
);

-- 复权因子（每个交易日）
CREATE TABLE silver.equity_adj_factor (
  security_id VARCHAR NOT NULL,
  trade_date  DATE NOT NULL,
  adj_factor  DOUBLE NOT NULL,            -- 后复权因子（供应商口径）
  source VARCHAR NOT NULL,
  PRIMARY KEY (security_id, trade_date, source)
);

-- 财务 PIT（公告版本不可变，追加写）
CREATE TABLE silver.financial_income_pit (
  security_id VARCHAR NOT NULL,
  ann_date DATE NOT NULL,                 -- 实际公告日
  f_ann_date DATE,
  end_date DATE NOT NULL,
  report_type VARCHAR,                    -- 1 合并报表等
  update_flag VARCHAR,                    -- Tushare 更新标识（如 1）
  total_revenue DOUBLE, revenue DOUBLE, oper_profit DOUBLE, total_profit DOUBLE,
  n_income DOUBLE, n_income_attr_p DOUBLE, basic_eps DOUBLE, diluted_eps DOUBLE,
  available_from TIMESTAMP NOT NULL,      -- 公告日收盘后 → 下一交易日 09:15 才可用
  source VARCHAR, ingest_time TIMESTAMP,
  PRIMARY KEY (security_id, end_date, report_type, ann_date, update_flag, source)
);

-- 回测面板
CREATE TABLE gold.equity_panel (
  security_id VARCHAR, trade_date DATE,
  close_raw DOUBLE, close_qfq DOUBLE, close_hfq DOUBLE, ret_1d DOUBLE,
  adj_factor DOUBLE, total_mv DOUBLE, circ_mv DOUBLE, pe_ttm DOUBLE, pb DOUBLE,
  turnover_rate_f DOUBLE, is_suspended BOOLEAN, is_st BOOLEAN,
  limit_status INTEGER, up_limit DOUBLE, down_limit DOUBLE,
  sw_l1 VARCHAR, index_weight_hs300 DOUBLE,
  PRIMARY KEY (security_id, trade_date)
);
```

### 3.4 增量更新与调度

- **驱动**：交易日历（Tushare `trade_cal`，或交易所休市公告）决定是否开市；每个任务以 `trade_date` 为分区键，天然幂等。
- **建议时序（北京时间，按官方更新时点留 30–60 分钟缓冲）**：

| 时点 | 任务 | 接口/来源 | 备注 |
|---|---|---|---|
| T 日 15:05–15:35 | 收盘快照 | 东财 `push2` clist 全市场分页（约 59 页 ×100） | 仅作实时快照/校验；`total` 应与 5939 一致 |
| T 日 16:30 | 未复权日线 | Tushare `daily(trade_date=)`；BaoStock 备源 | 一次约 5939 行，分页/限速 |
| T 日 17:30 | 每日指标 | Tushare `daily_basic(trade_date=)` | 2000 积分；字段 `pe_ttm,pb,total_mv,circ_mv,turnover_rate_f,limit_status` 等 |
| T 日 17:30 | 复权因子 | Tushare `adj_factor(trade_date=)`；BaoStock `query_adjust_factor` | 与 `daily` 对齐；除权日因子跳变 |
| T 日 18:30 | 资金流/龙虎榜/大宗 | Tushare `moneyflow`、`top_list`、`block_trade`；AkShare 东财 | 19–21 点陆续入库，失败次日重试 |
| T 日 20:00–23:00 | 公告/财报/预告快报/分红 | 巨潮公告、Tushare `income/balancesheet/cashflow/fina_indicator/forecast/express/dividend/disclosure_date` | 按 `ann_date` 追加 PIT 版本 |
| T+1 08:30 | 北向持股 | Tushare `hk_hold(trade_date=)` | 2000 积分起 |
| T+1 09:30 | 两融 | Tushare `margin`、`margin_detail(trade_date=)` | 2010 年起 |
| 每周/每月 | 指数权重、行业成分、主数据复核 | Tushare `index_weight`（月度）、`index_member_all`、交易所列表 | 与官方公告比对 |
| 每季度 | 十大股东、基金持仓、披露表 | Tushare `top10_holders`、`top10_floatholders`、`fund_portfolio` | 报告期后集中更新 |

- **幂等与回填**：每个分区写入前先写 `_staging`，校验行数/主键/哈希后原子替换（`ALTER TABLE ... REPLACE PARTITION` 或覆盖 Parquet 文件）；失败保留旧分区。设「迟到数据窗口」：默认回溯最近 10 个交易日重拉 `daily_basic`、资金流、龙虎榜；财报/公告按 `ann_date` 重扫最近 30 天。
- **重试与降级**：主源失败 → 备源（Tushare ↔ BaoStock ↔ 东财/腾讯）→ 记录差异到 `meta/quality_reports`，不静默覆盖。限速：免费接口 1–3 并发、请求间隔 0.2–1 s、指数退避；Tushare 120 分每分钟 ≤50 次、5000 分 ≤500 次。
- **监控**：`ingest_runs` 记录 `run_id, task, trade_date, source, status, rows, started_at, finished_at, error`；告警规则：行数偏离 7 日均值 >5%、主键重复、收盘价 ≤0、复权因子回退、全市场停牌数异常。

### 3.5 复权处理规范

- **只存两样原始事实**：未复权价 `P_raw(t)` 与复权因子 `F(t)`（后复权因子，除权除息日上调）。派生价按 as-of 现场算：

```
前复权：P_qfq(t | asof=T) = P_raw(t) × F(t) / F(T)
后复权：P_hfq(t)           = P_raw(t) × F(t) / F(t0)     （t0 为首个交易日，或按供应商基准）
前复权因子：F_qfq(t | T)   = F(t) / F(T)
```

- 未复权收益率：`ret(t) = (P_raw(t) × F(t)) / (P_raw(t-1) × F(t-1)) - 1`，等价于用除权后的 `pre_close` 计算；**不要**直接用未复权 `close/close(t-1)-1`（除权日会假跌）。
- 前复权价会随最新 `F(T)` 变化而整体重算，因此：① 不把前复权价作为不可变 silver 主数据；② 回测中若用「当前前复权序列」计算价格水平类特征（如均线、布林带），需意识到历史值会随未来分红变化，严格回测应每个 rebalance 日只用当日可见的 `F(T)` 重算；③ 后复权价适合做长周期收益/动量，但价格量纲不真实，不适合做「股价低于 N 元」类过滤。
- 不同来源复权口径不同（Tushare `adj_factor`、BaoStock `adjustflag`、东财 `fqt`、Qlib 首日归一）；跨源对比前先统一到「后复权收益率」再比。
- 分红送转除权除息日：`pre_close` 为除权价（Tushare `daily` 的 `pre_close` 明确是除权价，`pct_chg` 基于除权后昨收）；涨跌停价也以除权价为基准。
- 北交所 920 号段、新股上市首日无涨跌幅、科创板/创业板盘后固定价格交易等特殊情形，复权与收益计算需单独校验。

### 3.6 证券主数据 as-of

- **SCD Type 2**：每次主数据变化（名称、ST、行业、股本、上市状态）生成新版本，记录 `valid_from`/`valid_to`/`is_current`；查询某日状态用 `valid_from <= d < valid_to`。
- **名称/ST**：Tushare `namechange`（股票曾用名，含 `start_date/end_date/change_reason`）重建历史 ST 区间；`stock_basic` 的当前 `name` 不能用于历史 ST 过滤。BaoStock K 线 `isST` 可做逐日交叉校验；交易所「名称变更」「暂停/终止上市」页面为最终依据。
- **股本**：`daily_basic.total_share/float_share/free_share` 是逐日快照，可直接用于当日市值/换手；历史股本变动可用 AkShare `stock_share_change_cninfo`、Tushare 每日股本（盘前，doc_id=329）校验。
- **行业**：申万 `index_member_all` 的 `in_date/out_date` 可重建历史归属；东财行业仅有当前值，做历史行业中性化需用申万/中信历史成分或自建快照。
- **代码变更**：北交所旧码（43/83/87）→920（2025-10-09 起）；退市后代码可能被重新使用，主键必须带交易所与证券生命周期，不能只用 6 位数字。

### 3.7 退市股与暂停上市保留

- **永不物理删除**：退市股保留全部历史行情、财务、分红、股本与公告；`security_master.list_status` 区分 `L`（上市）、`D`（退市）、`P`（暂停上市）。
- **获取退市清单**：Tushare `stock_basic(list_status='D')` 与 `stock_basic(list_status='P')`、`stock_hist`（股票历史列表，doc_id=262）；AkShare `stock_zh_a_stop_em`（两网及退市）；交易所「终止上市/暂停上市」页面；退市整理期股票简称常带「退」标识。
- **回测 universe 规则**：每个调仓日 `t` 的可交易池 = 在 `t` 日已上市且未退市（`list_date <= t < delist_date`，`list_status` 按 as-of）且当日未停牌、非 ST（若策略排除）的证券；**不能**用当前 `stock_basic` 的 L 列表。
- **退市收益处理**：退市整理期价格继续计入，退市后按最后成交价或 0 处理（按策略假设），并在归因中单列「退市损失」；不能把退市股直接从历史面板剔除（否则高估收益）。
- **暂停上市/长期停牌**：保留最后价格，标记 `is_suspended=true`，收益记 0 或 NaN（按策略），禁止在停牌期交易。

### 3.8 数据量估算（以 5939 只、年 242 个交易日、36 年计）

| 数据 | 行数估算 | 压缩后容量（Parquet+zstd） | 说明 |
|---|---:|---:|---|
| 日线 OHLCV（含退市股，累计约 1500–2000 万证券·日） | 1,500 万–2,000 万行 | 1.5–3 GB | 当前 5939×242 ≈ 144 万行/年；历史年均上市家数远低于当前 |
| 复权因子 | 1,500 万–2,000 万行 | 0.4–1 GB | 与日线一一对应 |
| 每日指标 `daily_basic` | 1,500 万–2,000 万行 | 3–6 GB | 约 20 列；2000 积分起 |
| 财务三表（含重述版本） | 单表约 80–150 万行，三表 250–450 万行 | 1–2 GB | 每公司每年 4 期，叠加 report_type/重述 |
| 财务指标/预告/快报/分红/股本 | 各 50–300 万行 | 1–3 GB | 合计 |
| 资金流/龙虎榜/大宗/两融 | 1,000 万–2,000 万行 | 2–5 GB | 资金流约自 2010 年，两融 2010 年起 |
| 股东/事件 | 数百万行 | <2 GB | 十大股东每期约 10 行/公司 |
| 日线分钟（1 分钟） | 约 3.4 亿行/年；5 年约 17 亿行 | 30–60 GB（5 年） | 240 根/日 × 5939 × 242 ≈ 3.45 亿行/年 |
| 3 秒 Tick 快照 | 约 69 亿行/年 | 0.2–0.4 TB/年 | 约 4800 快照/日/股；全量 L2 逐笔可达数 TB/年 |
| 全 A 日频「主数据+日线+指标+财务+资金+事件」 | — | **约 15–30 GB** | 单机 DuckDB 可轻松承载 |

> 结论：**全 A 日频全量（含历史退市股）压缩后约 15–30 GB**，单机 DuckDB/Parquet 足够；分钟线到 5 年 50 GB 级；Tick 才需要 ClickHouse/对象存储与分布式。先落日频全量，再按研究需要补分钟/Tick。

### 3.9 数据质量校验规则（每日必跑）

```sql
-- 1) 行数与主键
SELECT trade_date, COUNT(*) AS n, COUNT(DISTINCT security_id) AS n_sec
FROM silver.equity_daily_bar WHERE trade_date = DATE '2026-12-25' GROUP BY 1;
-- 期望 n ≈ n_sec ≈ 当日有交易证券数（含北交所），与交易所/东财 total 交叉核对

-- 2) 价格合法性
SELECT COUNT(*) FROM silver.equity_daily_bar
WHERE trade_date = DATE '2026-12-25'
  AND (close <= 0 OR high < low OR high < GREATEST(open, close) OR low > LEAST(open, close));

-- 3) 涨跌停一致性（用交易所口径涨跌停价，不用 9.9% 近似）
SELECT b.security_id, b.close, l.up_limit, l.down_limit
FROM silver.equity_daily_bar b JOIN silver.equity_limit l USING (security_id, trade_date)
WHERE b.close > l.up_limit + 0.001 OR b.close < l.down_limit - 0.001;

-- 4) 复权因子单调性（后复权因子不应下降）
SELECT security_id, trade_date, adj_factor, prev_factor
FROM (SELECT *, LAG(adj_factor) OVER (PARTITION BY security_id ORDER BY trade_date) AS prev_factor
      FROM silver.equity_adj_factor)
WHERE prev_factor IS NOT NULL AND adj_factor < prev_factor - 1e-9;

-- 5) 收益率跳变（未复权原始价直接算收益会误报，应使用复权收益）
SELECT security_id, trade_date, ret_1d FROM gold.equity_panel
WHERE trade_date = DATE '2026-12-25' AND ABS(ret_1d) > 0.31;   -- 北交所上限 30%，超出需核查

-- 6) 停牌/ST 与行情一致性
SELECT COUNT(*) FROM gold.equity_panel
WHERE trade_date = DATE '2026-12-25' AND is_suspended AND close_raw IS NOT NULL
  AND vol > 0;  -- 停牌不应有成交量
```

- 交叉校验：Tushare `daily` vs BaoStock vs 东财 `push2his` 的收盘价差异应 ≤0.01 元（复权口径统一后）；成交量差异 ≤0.5%；若超阈值进入人工队列。
- 财务勾稽：`total_assets ≈ total_liab + total_hldr_eqy_exc_min_int + minority_int`；`n_income_attr_p` 与 `fina_indicator` 的净利润一致；`report_type` 只取合并报表（通常 `report_type='1'`，按供应商定义）。
- 主数据校验：每日 `stock_basic(L)` 数量 + 当日停牌数 ≈ 5939；北交所全部为 920 开头；退市股数量单调不减。

### 3.10 采集代码骨架

```python
# requirements: akshare baostock tushare pandas pyarrow duckdb
import akshare as ak, pandas as pd

# 1) 东财：全市场快照（分页，pz<=100 稳妥）
def em_snapshot():
    rows = []
    for pn in range(1, 80):
        url = ("https://push2.eastmoney.com/api/qt/clist/get"
               f"?pn={pn}&pz=100&po=1&np=1&fltt=2&invt=2&fid=f12"
               "&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048"
               "&fields=f12,f14,f2,f3,f5,f6,f8,f9,f20,f21,f23,f115,f100")
        js = pd.read_json(url).to_dict()
        diff = (js.get("data") or {}).get("diff") or []
        if not diff:
            break
        rows += diff
    return pd.DataFrame(rows)

# 2) 东财：历史日线（fqt=0 不复权 / 1 前复权 / 2 后复权）
def em_kline(secid="1.600000", beg="19900101", end="20500101", klt="101", fqt="0"):
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get"
           f"?secid={secid}&fields1=f1,f2,f3,f4,f5,f6"
           "&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"
           f"&klt={klt}&fqt={fqt}&beg={beg}&end={end}&lmt=1000000")
    js = pd.read_json(url).to_dict()
    data = js.get("data") or {}
    rows = [dict(zip(["trade_date","open","close","high","low","vol","amount",
                      "amplitude","pct_chg","change","turnover"], x.split(",")))
            for x in data.get("klines", [])]
    return pd.DataFrame(rows), data.get("dktotal")

# 3) Tushare：按交易日拉全市场（120 积分可拉 daily；daily_basic 需 2000 分）
import tushare as ts, os
pro = ts.pro_api(os.environ["TUSHARE_TOKEN"])
def ts_daily(trade_date):
    return pro.daily(trade_date=trade_date)            # 未复权，停牌无记录
def ts_daily_basic(trade_date):
    return pro.daily_basic(trade_date=trade_date, fields=(
        "ts_code,trade_date,close,turnover_rate,turnover_rate_f,volume_ratio,"
        "pe,pe_ttm,pb,ps,ps_ttm,dv_ratio,dv_ttm,total_share,float_share,"
        "free_share,total_mv,circ_mv,limit_status"))

# 4) BaoStock：前复权日线 + 当日状态（免费备源）
import baostock as bs
def bs_kline(code="sh.600000", start="2026-12-01", end="2026-12-25"):
    bs.login()
    rs = bs.query_history_k_data_plus(
        code,
        "date,code,open,high,low,close,preclose,volume,amount,adjustflag,turn,"
        "tradestatus,pctChg,peTTM,pbMRQ,psTTM,pcfNcfTTM,isST",
        start_date=start, end_date=end, frequency="d", adjustflag="2")  # 2 前复权
    rows = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())
    bs.logout()
    return pd.DataFrame(rows, columns=rs.fields)

# 5) QMT（需先启动 MiniQMT；函数签名按迅投公开文档，参数以本地版本为准）
# from xtquant import xtdata
# xtdata.download_history_data("600000.SH", "1d", "20200101", "20261225")
# data = xtdata.get_market_data_ex([], ["600000.SH"], period="1d",
#          start_time="20200101", end_time="20261225", dividend_type="front", fill_data=True)
```

> 落库时注意单位换算：Tushare `vol` 手→股（×100）、`amount` 千元→元（×1000）、`total_mv/circ_mv` 万元→元（×10000）；东财 `push2his` 成交量已是手、成交额为元；BaoStock `volume` 已是股、`amount` 为元。换算规则集中在 silver 层映射表，raw 层保留原值与原单位。

---

## 4. A 股特有数据质量与回测偏差

### 4.1 复权（前复权、后复权、分红再投）
- 除权除息日未复权价会向下跳空，直接用 `close/close_prev-1` 会制造假负收益；必须用复权因子或除权 `pre_close` 计算收益。
- 前复权价随未来分红重算，存在「价格水平漂移」：回测若用当前前复权序列做绝对价格过滤（如「股价 < 10 元」）或均线，会用到未来分红信息；严格做法是每个交易日只用当日可见因子，或统一用后复权/收益率。
- 不同供应商因子基准不同（Tushare 后复权因子、BaoStock、东财 `fqt`、Qlib 首日归一）；跨源拼接同一只股票必须用同一来源全历史，或按收益率重基。
- 分红送转含现金红利（税前/税后）、送股、转增、配股；Tushare `dividend` 的 `cash_div`（税前每股）与 `cash_div_tax`（税后）不同；回测总收益应用税前现金红利再投（按除息日再投），并考虑红利税（持股期限差别化，按策略假设）。

### 4.2 停牌
- Tushare `daily` 停牌期间不提供数据（官方说明）；必须用交易日历补齐「应有但缺失」的证券·日，并标记 `is_suspended=true`，否则滚动窗口会错位、波动率被低估。
- 停牌股在停牌期间不可交易：调仓日遇到停牌应顺延或保留原仓位，不能假设按最后收盘价成交；复牌首日可能有补涨/补跌，涨跌幅限制按板块规则。
- 长期停牌（数月/数年）会扭曲动量、换手、波动因子；需设停牌天数阈值或行业中性化。停牌状态来源：Tushare `suspend_d`、BaoStock `tradestatus`、东财 `stock_tfp_em`、交易所停复牌公告。

### 4.3 涨跌停与一字板
- 规则：沪深主板 10%（ST/*ST 5%）、科创板/创业板 20%、北交所 30%；沪深主板/科创板/创业板新股上市前 5 个交易日不设涨跌幅，北交所新股上市首日不设涨跌幅（[AkShare 文档](https://akshare.akfamily.xyz/data/stock/stock.html)）。
- 涨跌停价按前收盘（除权后）四舍五入到 0.01 元，不能简单用 `pct_chg >= 9.9%` 判断（低价股、ST、20%/30% 板块、新股都会误判）；优先用 Tushare `stk_limit`（`up_limit/down_limit`，2000 积分起）或 `daily_basic.limit_status`（0–6 编码含一字板）。
- 回测可成交性：一字涨停买不进、一字跌停卖不出；涨停开板/炸板需盘口或分时数据判断。建议在订单撮合层加入「limit_status ∈ {2,3} 禁止买入；∈ {5,6} 禁止卖出」的约束，并做敏感性测试。
- 涨跌停制度本身影响价格发现：连板、磁吸效应、封板率是 A 股特有因子，但相关数据（封单额、开板次数）需 L2/分钟级或同花顺涨停板行情，免费源覆盖有限。

### 4.4 T+1 与交易制度
- A 股 T+1：当日买入的股票次一交易日才能卖出；回测中不能做日内回转（除非用底仓做 T，且需精确建模持仓可卖数量）。
- 卖出资金当日可用于买入、次日才能提现（对策略收益影响小，对资金曲线/调仓有影响）。
- 申报数量：沪深主板 100 股整数倍；科创板限价单 ≥200 股、可 1 股递增、上限 10 万股；创业板 100 股起、1 股递增；北交所 100 股起、1 股递增（AkShare 文档）；最小变动价位 0.01 元。
- 交易成本：佣金（双边，含最低 5 元，按券商）、过户费（沪深双边）、印花税（卖出单边，2023-08-28 起减半为 0.05%）；回测需按策略换手估算冲击成本，小市值/高换手策略尤其敏感。

### 4.5 ST / *ST / 退市风险
- ST/*ST 股票主板涨跌幅 5%，创业板/科创板 ST 为 20%；被实施风险警示的股票常被指数/基金/两融标的剔除，流动性骤降。
- 必须用历史 ST 状态（Tushare `namechange`、BaoStock `isST`、交易所名称变更公告），不能用当前简称过滤历史；`stock_zh_a_st_em` 只是当前风险警示板名单。
- 退市新规下「面值退市」「市值退市」「财务类退市」加速出清；回测若剔除 ST/退市股会高估小市值策略收益（幸存者偏差+壳价值偏差）。

### 4.6 新股与次新股
- 新股上市初期无涨跌幅（主板/创业板/科创板前 5 日，北交所首日），价格波动极大；上市首日即可融资融券（部分标的）、纳入指数有时间要求（如沪深 300 新股上市满 3 个月/总市值排名前 30 等，按指数规则）。
- 新股上市首日开盘价可能远高于发行价；`new_share`（IPO 新股列表，120 积分）含发行价、发行量、上市日；回测需剔除上市后 N 日（如 60 日）内的次新股或单独建模，避免「打新收益」混入二级市场收益。
- 次新股股本小、换手高、波动大，因子暴露极端，常需单独分组或剔除。

### 4.7 幸存者偏差
- 仅用当前上市的 5939 只股票回测历史，会剔除已退市/暂停上市股票（A 股累计退市公司数百家，按公开资料），高估小盘/绩差股收益。
- 正确做法：主数据包含 `L/D/P` 全部证券；每个调仓日按 as-of 状态构建 universe；退市股保留退市前收益与退市整理期损失；对「当前成分」指数（如当前沪深 300）回测历史更是严重幸存者偏差。
- 其他隐性幸存者偏差：只保留数据完整的股票（数据缺失与公司质量相关）、只保留连续交易股票、只保留有研报覆盖股票。

### 4.8 财务公告日、重述与 PIT
- **用公告日而非报告期**：某公司 2025 年报 `end_date=2025-12-31`，实际 `ann_date=2026-04-25`，该信息在 2026-04-25 前不可用；用 `end_date` 对齐会在 1–4 月产生前视。
- **公告时点**：多数公告在盘后/非交易时段发布，`available_from` 应设为「公告日次一交易日 09:15」；若公告在盘中发布，按实际时间戳（巨潮 `announcementTime`）处理。Tushare 只有日期粒度，严格回测需用巨潮时间或保守 +1 交易日。
- **重述**：财务数据可能因会计差错更正、追溯调整、同一控制下企业合并而重述；Tushare 财务接口「实时更新」返回最新值，历史版本可能被覆盖。`f_ann_date`（实际公告日期）与 `ann_date` 的差异、`update_flag` 可辅助识别；严格 PIT 需按公告日保存每次快照（`available_from` 版本化，追加写不覆盖）。
- **报表类型**：`report_type` 区分合并/母公司/单季等；默认取合并报表；`comp_type` 区分一般工商业/银行/保险/证券，科目体系不同（银行无 `oper_cost`、保险有 `protect_income` 等），跨行业因子需映射。
- **累计值 vs 单季值**：Tushare `income` 为年初至今累计（Q1、H1、Q1-Q3、全年），`fina_indicator` 同时提供单季字段（如 `q_roe`、`q_netprofit_yoy`）；自行差分时注意 Q4 = 全年 − Q3，且重述后历史累计值会变。
- **预告/快报**：`forecast`/`express` 是更早的 PIT 信息，但仅部分公司披露、口径为区间；用于事件因子时要按 `ann_date` 对齐并区分「预告类型」（预增/预减/扭亏/首亏等）。

### 4.9 指数成分与权重 PIT
- 沪深 300、中证 500/1000/2000、中证 A500 等通常每年 6 月、12 月定期调整（具体以中证指数公司公告为准），另有临时调整（并购、退市、快速纳入）；回测用「当前成分」会产生严重前视。
- Tushare `index_weight` 为月度成分与权重（2000 积分），粒度可能错过月中调整；中证指数公司历史调整公告与样本文件是权威 PIT 来源；JQData `get_index_stocks(date)`、RQData `get_index_weights(date)` 可按日取历史成分。
- 权重数据通常滞后（月度/季度），精确复制指数收益需用成分股收盘价与权重重建，或直接使用指数行情（`index_daily`）；做指数增强时需用「调仓日可见」的权重。
- 行业分类同样有版本切换（申万 2014→2021），回测需保留版本号与 `in_date/out_date`。

### 4.10 北交所 920 号段与跨市场差异
- 2025-10-09 起北交所全部股票统一为 920 号段，原 43/83/87 开头停用；旧数据源、旧缓存、旧因子文件若仍用旧码会导致主数据断裂、重复计数或漏股。必须维护 `old_code → new_code` 映射（Tushare doc_id=375），并在主数据中记录 `code_change_date`。
- 北交所涨跌幅 30%、新股上市首日无涨跌幅、投资者适当性门槛（50 万元+2 年经验，按公开资料）、流动性较低、做市商制度；北交所股票在部分指数/基金/两融标的中缺失，做全市场因子时需单独处理。
- 代码格式：Tushare `920001.BJ`、BaoStock `bj.920001`、QMT `920001.BJ`、东财 `secid` 市场前缀需实测、腾讯 `bj920001`（本轮实测可用）。
- 沪深京三地停牌、涨跌停、申报单位规则不同；全市场回测的订单撮合层必须按板块查规则表，不能一刀切 10%。

### 4.11 分红送转与除权除息
- 分红流程：预案（董事会）→ 股东大会通过 → 实施公告（`div_proc`）→ 股权登记日 `record_date` → 除权除息日 `ex_date` → 派息日 `pay_date`；回测应在 `ex_date` 确认分红权利并调整价格，不能用预案公告日。
- 送股/转增增加股本、摊薄每股指标；配股（ rights issue）需股东缴款，未参与会被稀释；回购注销减少股本。复权因子需同时覆盖现金分红、送转、配股。
- Tushare `dividend` 字段：`ts_code, end_date, ann_date, div_proc, stk_div, cash_div, cash_div_tax, record_date, ex_date, pay_date, div_listdate, imp_ann_date, base_share, base_date`（按公开资料）；`daily_basic.dv_ratio/dv_ttm` 为股息率口径，与自算「每股股利/股价」可能不同。
- 除权除息日 `pre_close` 为除权价，`pct_chg` 基于除权价；未复权价格在除权日跳空不是真实亏损。

### 4.12 资金流、北向、两融的口径与可得性
- 资金流（主力/超大单/大单）是供应商按成交单金额/笔数估算，不同供应商（东财、同花顺、Tushare `moneyflow`/`moneyflow_dc`/`moneyflow_ths`）结果不同，且不包含集合竞价/盘后交易细节；不能当作交易所真实「主力」数据。
- 北向资金披露口径 2024 年起多次调整（实时→盘后、每日净买入→季度，按公开报道），历史序列存在断点/修订；`hk_hold` 持股明细仍有参考价值，但需注意披露频率与标的调整。
- 两融数据 T+1 上午公布，标的名单盘前调整；融资余额是滞后指标，回测只能 T+1 使用；转融券部分数据已停止披露（Tushare 标注「停」）。
- 龙虎榜、大宗交易为盘后数据，次日才可用于交易；大宗交易折溢价、营业部席位可做事件因子但样本稀疏。

### 4.13 其他常见坑
- **单位与量纲**：Tushare `vol` 手、`amount` 千元、`total_mv` 万元；东财 `push2his` 成交量手、成交额元；BaoStock `volume` 股、`amount` 元；不统一会导致换手/市值/流动性因子差 100–10000 倍。
- **复权因子精度与基准日**：不同源因子小数位/基准不同，跨源拼接需按收益率重基；因子缺失日需向前填充并记录。
- **盘后固定价格交易**：科创板/创业板 15:05–15:30 盘后固定价格交易计入成交量但不计入常规 `vol`（Tushare 单列 `ah_vol/ah_amount`，2026-07-06 起有数据）；做日内成交量/TWAP 时需区分。
- **时间戳与时区**：全部统一为 Asia/Shanghai；公告日期与交易日不同（周末/节假日公告的 `available_from` 为下一交易日）；新闻舆情注意发布时区与采集时间。
- **代码/名称复用**：退市后代码可能被重新启用，证券主键需含交易所与生命周期；简称变更（ST 摘帽、更名）不能作为主键。
- **数据修订**：宏观 GDP、社融、PMI 等会修订，保留初值/修订版本与发布日；财务重述同理。
- **第三方封装层失效**：AkShare 依赖上游网页结构，东财/新浪改版会导致接口报错；生产链路要锁定版本、加监控、保留备源，不要把封装函数当作 SLA。

---

## 5. 推荐数据组合与落地步骤

### 5.1 零预算方案（个人研究/原型，月成本 0）

| 层 | 主源 | 备源/校验 | 说明 |
|---|---|---|---|
| 证券主数据 | Tushare `stock_basic`（L/D/P）+ `namechange`（120 分可用基础列表，曾用名按权限） | 交易所官网、AkShare `stock_info_*`、BaoStock `query_stock_basic` | 手工补齐北交所旧码映射 |
| 交易日历 | Tushare `trade_cal` 或 AkShare `tool_trade_date_hist_sina` | 交易所休市公告 | 缓存到本地 |
| 日线（未复权+复权因子） | BaoStock `query_history_k_data_plus`（`adjustflag=3` 不复权 + `query_adjust_factor`）；或东财 `push2his` `fqt=0` | 腾讯 `qt.gtimg.cn`（实时快照）、东财 `push2his` | 东财日 K 可到 1990 年代；BaoStock 免费稳定 |
| 每日指标/估值 | 东财 `push2` 快照字段（仅当日）或 AkShare `stock_zh_a_spot_em` | BaoStock `peTTM/pbMRQ/psTTM/pcfNcfTTM`（逐日） | 历史 PE/PB 序列用 BaoStock；市值用收盘价×股本自算 |
| 财务三表/指标 | AkShare 东财 `stock_balance_sheet_by_report_em` 等 + BaoStock 季频财务 | 巨潮公告原文 | PIT 用 BaoStock `pubDate` / 公告日自建；AkShare 东财财务需核对公告日字段 |
| 资金流/两融/龙虎榜 | AkShare 东财系列（`stock_individual_fund_flow`、`stock_margin_detail_sse/szse`、`stock_lhb_detail_em`） | 交易所两融专栏 | 免费但限流，盘后抓取 |
| 股东/事件 | AkShare + 巨潮公告检索 | 交易所官网 | 分红、解禁、质押、增减持 |
| 宏观/行业 | AkShare 宏观、申万/东财板块 | 统计局/人民银行 | 月度/季度更新 |
| 研究数据 | Qlib `cn_data`（Alpha158/360） | 自建 Parquet | 仅作原型/基准 |

- 注意：零预算方案缺少完整历史 `daily_basic`、完整历史资金流、月度指数权重、PIT 财务版本；做严谨多因子回测时需自建快照并用交易所/巨潮补公告日。

### 5.2 个人量化方案（低成本，年费约数百至数千元人民币）

- **Tushare Pro 2000 积分档**：解锁 `daily_basic`、三表、`fina_indicator`、`disclosure_date`、`dividend`、`adj_factor/pro_bar`、`moneyflow`、`margin/margin_detail`、`top_list/top_inst`、`block_trade`、`stk_limit`、`hk_hold`、`index_weight`、`index_classify/index_member_all` 等，覆盖日频全量约 80% 字段（具体价格/权限以官网权限中心为准）。
- **QMT/miniQMT**（开户券商达标后免费）：补 1 分钟/Tick 历史与实时行情、财务数据，同时作为实盘交易通道；`xtdata` 落本地分钟库，`xttrader` 执行。
- **BaoStock + AkShare + 东财/腾讯直连**：作为备源与交叉校验，降低单一源失效风险。
- **Qlib**：用自建 silver 数据导出 `.bin`（`scripts/dump_bin.py`）做因子/模型研究；Kronos 等模型用 Qlib 格式数据微调。
- 存储：DuckDB + Parquet（单机 15–30 GB 日频全量），每日增量；可选 ClickHouse 存分钟线。
- 预算参考（按公开资料，未核实）：Tushare 2000 积分档通常为数百元/年量级；QMT 免费但需满足券商开户/资产门槛；Wind/iFinD 个人版通常数万元/年，不建议个人首选。

### 5.3 机构级方案

- **商业终端/API**：Wind（WFT + WindPy + EDB）+ 同花顺 iFinD + 东方财富 Choice 三选二做主源，互为交叉校验；按席位/流量采购商业 SLA。
- **量化数据 API**：米筐 RQData（PIT 财务 `get_pit_financials`、因子库）或聚宽 JQData 作为因子/回测数据补充；Tushare 高积分档作为批量历史回补。
- **学术专题库**：CSMAR（财务、治理、并购、分析师）与 CNRDS（文本、ESG、专利、供应链）用于深度因子与另类研究，注意学术许可不得商用。
- **官方源**：交易所 Level-1/Level-2 授权行情（逐笔、委托队列、快照）用于高频/微观结构；巨潮公告全文、交易所问询函/监管措施用于事件与文本。
- **交易通道**：QMT/miniQMT 或 PTrade 或券商极速柜台，与研究数据分离部署。
- **架构**：对象存储（S3/MinIO）+ Iceberg/Hudi 或 Delta Lake 做 ACID 与时间旅行（天然支持 PIT 版本）+ Spark/Flink 批流一体 + ClickHouse/StarRocks 查询 + Airflow/Dagster 调度 + 数据质量平台（Great Expectations/Soda）；主数据管理（MDM）与数据血缘（OpenLineage）必备。
- **治理**：供应商许可台账（禁止再分发条款）、数据分级、访问审计、密钥管理（KMS/Vault）、灾备与回滚；PIT 快照不可变（WORM 存储）。

### 5.4 落地步骤（4 周 MVP → 生产）

**第 0 周：范围与主数据**
1. 申请 Tushare token（注册 100 + 完善资料 20 = 120 分），确认权限中心当前积分档与价格；开通 BaoStock、AkShare 环境。
2. 拉取 `stock_basic`（L/D/P）、`namechange`、`trade_cal`、北交所新旧代码对照；建立 `security_master_scd2` 初版。
3. 验收：当前 `L` 数量与 5939 对账（按板块拆分 1847/624/1642/1457/369）；北交所全部 920 开头；退市清单非空。

**第 1 周：日线全量回补与复权**
1. BaoStock/东财按证券回补 1990→2026-12-25 未复权日线；Tushare `daily` 按交易日回补作校验。
2. 回补 `adj_factor`（BaoStock `query_adjust_factor` / Tushare `adj_factor`），建 `silver.equity_adj_factor`。
3. 运行 3.9 的 1)–5) 校验；交叉校验收盘价差异 ≤0.01 元；输出首份质量报告。
4. 验收：全历史证券·日行数 1500 万–2000 万；退市股行情完整；无复权因子回退。

**第 2 周：估值、财务 PIT、分红**
1. 若积分 ≥2000：回补 `daily_basic` 全历史（按 `trade_date` 循环，单次 6000 条上限）；否则用 BaoStock 日频估值 + 自算市值。
2. 回补三表、`fina_indicator`、`disclosure_date`、`forecast`、`express`、`dividend`、`fina_audit`；按 `ann_date/f_ann_date` 建 `financial_*_pit` 追加表，`available_from = 公告日次一交易日 09:15`。
3. 对最近 30 天公告与巨潮原文抽样核对（至少 50 份年报/季报的营收、净利润、公告日）。
4. 验收：三表勾稽通过率 >99%；重述版本可追溯；分红 `ex_date` 与复权因子跳变日一致。

**第 3 周：资金流、两融、北向、股东、指数**
1. 回补 `moneyflow`、`margin/margin_detail`、`hk_hold`、`top_list`、`block_trade`、`top10_holders`、`holder_number`、`pledge_*`、`share_float`、`repurchase`。
2. 回补 `index_weight`（月度）、申万行业成分、指数日线；建立 `index_constituent_pit`。
3. 接入巨潮公告检索（分红、业绩预告、停复牌、问询函）与交易所两融/停复牌校验。
4. 验收：资金流/两融按日行数稳定；指数成分调整日与中证公告一致（抽样沪深 300 最近 2 次调整）。

**第 4 周：分钟/Tick、舆情、另类与生产化**
1. 开通 QMT/miniQMT，`xtdata.download_history_data` 回补近 1–5 年 1 分钟线；按需回补 Tick 样本；建立分钟库。
2. 接入研报/盈利预测/新闻（AkShare/Tushare）与互动易；建 `news_sentiment` 原始表（先存原文+发布时间，后做 NLP）。
3. 编排：Airflow/Dagster 日更 DAG（3.4 时序）、监控告警、失败重试、备源切换；历史回填脚本与日常增量脚本分离。
4. 建 gold 面板（复权收益、因子、状态、行业、指数权重），用 Qlib/自研回测做「全 A 等权 vs 沪深 300」基准与幸存者偏差对照测试。
5. 验收：连续 10 个交易日增量零人工干预；每日质量报告绿灯；回测可复现（相同 as-of 快照得到相同结果）。

### 5.5 验收指标清单

- 覆盖率：每日 `equity_daily_bar` 行数 / 当日应有交易证券数 ≥ 99.9%；`daily_basic` 覆盖率 ≥ 99%；三表覆盖全部上市满 1 年公司。
- 准确性：跨源收盘价差异 ≤0.01 元比例 ≥ 99.5%；三表勾稽通过率 ≥ 99%；复权因子单调性 100% 通过。
- 时效性：日线 T 日 17:30 前入库；`daily_basic` 18:30 前；财务公告 T+0 夜间或 T+1 09:00 前；两融 T+1 10:00 前。
- PIT：任取一个历史交易日，所有财务/主数据/指数成分均可复现当时可见版本；无 `end_date` 直接对齐的前视。
- 可回滚：raw 层不可变；silver/gold 分区可重建；保留 30 天回滚快照。

---

## 6. 核实记录与参考链接

### 6.1 本轮已核实（web_fetch 成功且内容相关）

| 来源 | URL | 核实到的关键事实 |
|---|---|---|
| AkShare 股票数据文档 | https://akshare.akfamily.xyz/data/stock/stock.html | 版本 1.20.94，最后更新 2026-12-25；A 股交易时间、板块代码规则、北交所 2025-10-09 起统一 920 号段、涨跌幅与申报规则；数据页面目录（行情/财务/股东/发行分红/估值/资金/板块/研报） |
| Tushare 权限总表 | https://tushare.pro/document/2?doc_id=108 | 各 API 最低积分与更新说明（daily 120 起；daily_basic、三表、fina_indicator、disclosure_date、dividend、moneyflow、margin、top_list、index_weight 等 2000 起；share_float 3000；index_dailybasic 4000；fund_portfolio/fund_adj 5000 起） |
| Tushare 日线 | https://tushare.pro/document/2?doc_id=27 | daily 未复权、停牌不提供数据、120 分每分钟 50 次、5000 分 500 次/分、单次 6000 条；字段含 pre_close（除权价）、vol（手）、amount（千元）、ah_vol/ah_amount（2026-07-06 起） |
| Tushare 每日指标 | https://tushare.pro/document/2?doc_id=32 | daily_basic 2000 分起、15–17 点更新、字段 pe/pe_ttm/pb/ps/ps_ttm/dv_ratio/dv_ttm/turnover_rate/turnover_rate_f/volume_ratio/total_share/float_share/free_share/total_mv/circ_mv/limit_status |
| Tushare 平台积分 | https://tushare.pro/document/1?doc_id=13 | 注册 100 + 资料 20；推荐 50/人；积分一年有效不消耗；付费不支持退款 |
| BaoStock PyPI | https://pypi.org/project/baostock/ | 版本 0.9.4（2026-09-21），BSD，免费；`query_history_k_data_plus` 字段与 adjustflag 2 前复权示例；`pip install baostock` |
| Qlib 数据层文档 | https://qlib.readthedocs.io/en/latest/component/data.html | `scripts/get_data.py qlib_data --region cn` 下载 cn_data；1min 数据；Alpha360/Alpha158；`.bin` 为复权价且首日归一为 1，`$factor` 还原；PITProvider/PIT 数据库 |
| Kronos README | https://raw.githubusercontent.com/shiyu-coder/Kronos/master/README.md | MIT；45+ 交易所预训练；Kronos-mini/small/base 开源（4.1M/24.7M/102.3M），large 499.2M 未开源；上下文 2048/512；A 股微调用 Qlib 数据；示例 XSHG_5min_600977.csv |
| 东财 push2 全市场列表 | https://push2.eastmoney.com/api/qt/clist/get?...（见 2.2） | 返回 `data.total=5939`，`diff[0]` 含 f2/f12/f14 |
| 东财 push2his 日 K | https://push2his.eastmoney.com/api/qt/stock/kline/get?...secid=1.600000... | 返回 `dktotal=6457`；klines 字段顺序（日期,开,收,高,低,量,额,振幅,涨跌幅,涨跌额,换手） |
| 腾讯行情 | https://qt.gtimg.cn/q=sh600000,sz000001,bj920001 | 三只均返回 GBK `~` 分隔快照；北交所 bj920001 可用（纬达光电 8.70，-3.44%） |
| 迅投知识库首页 | https://dict.thinktrader.net/ | QMT 说明、XtQuant 文档、数据字典；股票数据 2005 年至今沪深 A 股行情、财务、基本面 |
| 迅投 XtQuant 快速开始 | https://dict.thinktrader.net/nativeApi/start_now.html | XtQuant 基于 MiniQMT；64 位 Python 3.6–3.12；运行前需启动 MiniQMT；Xtdata 行情 + Xttrader 交易 |
| Wind 官网 | https://www.wind.com.cn/ | 产品线：Wind Financial Terminal、ESG、EDB、企业库、数据服务 |
| 深交所市场总貌 | https://www.szse.cn/market/overview/index.html | 栏目：市场总貌、股票数据、名称变更、暂停/终止上市、融资融券、深港通、股票列表 |
| 北交所官网 | https://www.bse.cn/ | 首页栏目与近期上市均为 920 号段（920097、920113 等） |
| 巨潮资讯网 | http://www.cninfo.com.cn/new/index | 深交所指定信息披露平台（深证信运营）；公告/资讯/数据栏目；互动易 irm.cninfo.com.cn；数据平台 webapi.cninfo.com.cn |
| 同花顺 iFinD 官网 | https://www.51ifind.com/ | 仅取到标题（JS 渲染），产品存在 |
| 东方财富 Choice 官网 | https://choice.eastmoney.com/ | 仅取到标题（JS 渲染），产品存在 |
| CNRDS | https://www.cnrds.com/ | 登录页可访问，学术数据平台存在 |
| 上交所官网 | https://www.sse.com.cn/market/stockdata/overview/ | 该具体路径 404，但站点导航含股票数据、融资融券、公告、停复牌、行情等栏目 |

### 6.2 未核实 / 按公开资料

- BaoStock 官网（`www.baostock.com`）为 JS 渲染，抓取仅得空壳；历史起点（日线 1990-12-19、分钟 1999-07-26、财务 2007 起）、`pubDate` PIT 用法、限流细节为公开资料/社区经验，未在本轮逐页核实。
- 新浪 `hq.sinajs.cn` 本轮返回 `unsupported content type "unknown"`（未带 Referer/GBK），字段与可用性按公开资料。
- 腾讯历史 K 线端点 `web.ifzq.gtimg.cn` 本轮未请求，按公开资料。
- 同花顺免费接口、问财、数据中心：反爬强，未实测。
- iFinD、Choice、Wind 的具体 API 函数名、价格、PIT 能力细节：官网为 JS/需登录，按公开资料；Wind 首页仅核实产品线。
- JoinQuant/JQData、米筐 RQData、CSMAR、CNRDS、RESSET 的价格、历史起点、PIT 接口细节：官网页面为空/需登录/重定向，按公开资料。
- PTrade：`ptrade.cn` 连接超时，接口名与券商门槛按公开资料。
- 东财 `datacenter-web` 的 `reportName` 清单与分页上限、`push2` 北交所 `secid` 前缀：按公开资料/需实测。
- 北向资金 2024 年披露口径调整的具体日期与范围：按公开报道，未逐条核对交易所/港交所原文。
- Qlib 官方 `cn_data` 截止日期与是否持续更新：未核实。
- 各类价格/年费数字（Wind、iFinD、Choice、JQData、RQData、Tushare 积分价格）：均为公开资料量级，实际以官网/销售报价为准。
- 数据量估算为工程估算（基于 5939 只、242 交易日、历史年均上市家数与常见压缩率），非精确实测。

### 6.3 参考链接汇总

- AkShare 文档：https://akshare.akfamily.xyz/data/stock/stock.html ；GitHub：https://github.com/akfamily/akshare
- Tushare Pro 文档：https://tushare.pro/document/2?doc_id=108 ；日线：https://tushare.pro/document/2?doc_id=27 ；每日指标：https://tushare.pro/document/2?doc_id=32 ；积分：https://tushare.pro/document/1?doc_id=13
- BaoStock：https://pypi.org/project/baostock/ ；官网：http://www.baostock.com
- Qlib 文档：https://qlib.readthedocs.io/en/latest/component/data.html ；PIT：https://qlib.readthedocs.io/en/latest/advanced/PIT.html ；GitHub：https://github.com/microsoft/qlib
- Kronos：https://github.com/shiyu-coder/Kronos ；论文：https://arxiv.org/abs/2508.02739 ；Hugging Face：https://huggingface.co/NeoQuasar
- 东方财富：https://quote.eastmoney.com ；Choice：https://choice.eastmoney.com/ ；数据中心：https://data.eastmoney.com
- 新浪财经：https://finance.sina.com.cn ；腾讯行情：https://qt.gtimg.cn
- 同花顺：https://www.10jqka.com.cn ；iFinD：https://www.51ifind.com ；问财：https://www.iwencai.com
- 聚宽：https://www.joinquant.com ；JQData：https://www.joinquant.com/jqdata
- 米筐：https://www.ricequant.com ；RQData 文档：https://www.ricequant.com/doc/rqdata
- Wind：https://www.wind.com.cn ；iFinD：https://www.51ifind.com ；Choice：https://choice.eastmoney.com
- CSMAR：https://data.csmar.com ；CNRDS：https://www.cnrds.com ；RESSET：https://www.resset.com
- 迅投知识库：https://dict.thinktrader.net ；XtQuant：https://dict.thinktrader.net/nativeApi/start_now.html
- 上交所：https://www.sse.com.cn ；深交所：https://www.szse.cn ；北交所：https://www.bse.cn
- 巨潮资讯：http://www.cninfo.com.cn ；互动易：https://irm.cninfo.com.cn
- 中证指数：https://www.csindex.com.cn ；申万宏源研究：https://www.swsresearch.com
- 国家统计局：https://www.stats.gov.cn ；中国人民银行：http://www.pbc.gov.cn
