"""A 股量价/流动性/波动特征工程（严格只使用 t 日及之前的数据）。

约定：
- 输入为单只股票按日期升序的日线，至少包含 open/high/low/close/volume/amount；
- 所有滚动窗口默认只向后看；不使用 shift(-k)；
- 横截面 rank/zscore 只在同一交易日内部计算，不使用未来交易日；
- 复权价用于计算收益与均线；成交量/额用于流动性特征。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


BASE_FEATURES = [
    "ret_1", "ret_5", "ret_10", "ret_20", "ret_60",
    "rev_5", "vol_20", "vol_60", "downside_vol_20", "skew_20", "kurt_20",
    "max_ret_20", "turnover_5", "turnover_20", "turnover_ratio",
    "volume_ratio_5_20", "log_amount_20", "amihud_20",
    "rsi_14", "macd_hist", "boll_z_20", "drawdown_60", "dist_high_120",
    "limit_up_20", "limit_down_20", "close_ma_ratio_20",
    "overnight_gap", "intraday_ret", "range_pct", "volume_price_corr_20",
]

VALUATION_FEATURES = ["ep", "bp", "log_mcap", "log_float_mcap"]

CROSS_SECTIONAL_FEATURES = ["beta_60", "market_corr_60"]


def limit_pct_series(df: pd.DataFrame) -> pd.Series:
    """按板块/ST 返回涨跌幅限制（百分数）。新股无涨跌幅阶段需外部另行标记。"""
    board = df.get("board", pd.Series("沪主板", index=df.index)).astype(str)
    is_st = df.get("is_st", pd.Series(False, index=df.index)).astype(bool)
    limit = board.map({"沪主板": 10.0, "深主板": 10.0, "科创板": 20.0, "创业板": 20.0, "北交所": 30.0}).fillna(10.0)
    limit = np.where(is_st & board.isin(["沪主板", "深主板"]), 5.0, limit)
    return pd.Series(limit, index=df.index)


def _safe_div(a: pd.Series, b: pd.Series) -> pd.Series:
    return a / b.replace(0, np.nan)


def build_symbol_features(df: pd.DataFrame) -> pd.DataFrame:
    """单只股票特征；返回按日期排序的新 DataFrame，不修改入参。"""
    if df.empty:
        return df.copy()
    d = df.copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.dropna(subset=["date"]).sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
    for col in ("open", "high", "low", "close", "volume", "amount", "turnover", "pct_chg"):
        if col in d.columns:
            d[col] = pd.to_numeric(d[col], errors="coerce")
    if "pct_chg" not in d.columns:
        d["pct_chg"] = d["close"].pct_change() * 100.0
    if "turnover" not in d.columns:
        d["turnover"] = np.nan
    if "amount" not in d.columns:
        d["amount"] = np.nan

    close = d["close"]
    open_ = d["open"]
    high = d["high"]
    low = d["low"]
    volume = d["volume"]
    amount = d["amount"]
    prev_close = close.shift(1)

    d["ret_1"] = close.pct_change()
    for n in (5, 10, 20, 60):
        d[f"ret_{n}"] = close.pct_change(n)
    d["rev_5"] = -d["ret_5"]

    r1 = d["ret_1"]
    d["vol_20"] = r1.rolling(20, min_periods=10).std()
    d["vol_60"] = r1.rolling(60, min_periods=30).std()
    d["downside_vol_20"] = r1.where(r1 < 0, 0.0).rolling(20, min_periods=10).std()
    d["skew_20"] = r1.rolling(20, min_periods=10).skew()
    d["kurt_20"] = r1.rolling(20, min_periods=10).kurt()
    d["max_ret_20"] = r1.rolling(20, min_periods=10).max()

    d["turnover_5"] = d["turnover"].rolling(5, min_periods=3).mean()
    d["turnover_20"] = d["turnover"].rolling(20, min_periods=10).mean()
    d["turnover_ratio"] = _safe_div(d["turnover_5"], d["turnover_20"])
    vol5 = volume.rolling(5, min_periods=3).mean()
    vol20 = volume.rolling(20, min_periods=10).mean()
    d["volume_ratio_5_20"] = _safe_div(vol5, vol20)

    amt20 = amount.rolling(20, min_periods=10).mean()
    d["log_amount_20"] = np.log1p(amt20.clip(lower=0))
    # Amihud 非流动性：|收益| / 成交额，放大 1e9 便于数值稳定
    d["amihud_20"] = (r1.abs() / amount.replace(0, np.nan)).rolling(20, min_periods=10).mean() * 1e9

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14, min_periods=7).mean()
    loss = (-delta.clip(upper=0)).rolling(14, min_periods=7).mean()
    rs = _safe_div(gain, loss)
    rsi = 100.0 - 100.0 / (1.0 + rs)
    d["rsi_14"] = rsi.where(~((gain == 0) & (loss == 0)), 50.0)

    ema12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    dif = ema12 - ema26
    dea = dif.ewm(span=9, adjust=False, min_periods=9).mean()
    d["macd_hist"] = 2.0 * (dif - dea)

    ma20 = close.rolling(20, min_periods=10).mean()
    std20 = close.rolling(20, min_periods=10).std()
    d["boll_z_20"] = _safe_div(close - ma20, std20)
    d["close_ma_ratio_20"] = _safe_div(close, ma20) - 1.0

    high60 = close.rolling(60, min_periods=30).max()
    d["drawdown_60"] = _safe_div(close, high60) - 1.0
    high120 = close.rolling(120, min_periods=60).max()
    d["dist_high_120"] = _safe_div(close, high120) - 1.0

    lim = limit_pct_series(d)
    pct = d["pct_chg"]
    up = (pct >= (lim - 0.2)).astype(float)
    down = (pct <= -(lim - 0.2)).astype(float)
    up = up.where(pct.notna(), np.nan)
    down = down.where(pct.notna(), np.nan)
    d["limit_up_flag"] = up
    d["limit_down_flag"] = down
    d["limit_up_20"] = up.rolling(20, min_periods=10).sum()
    d["limit_down_20"] = down.rolling(20, min_periods=10).sum()
    d["tradable_buy"] = ((volume > 0) & (up < 0.5)).astype(bool)
    d["tradable_sell"] = ((volume > 0) & (down < 0.5)).astype(bool)

    d["overnight_gap"] = _safe_div(open_, prev_close) - 1.0
    d["intraday_ret"] = _safe_div(close, open_) - 1.0
    d["range_pct"] = _safe_div(high - low, prev_close)
    vol_chg = volume.pct_change().replace([np.inf, -np.inf], np.nan)
    d["volume_price_corr_20"] = r1.rolling(20, min_periods=10).corr(vol_chg)

    # 估值/市值类：只有在输入已带当日可得字段时才生成
    if "pe_dynamic" in d.columns:
        d["ep"] = _safe_div(pd.Series(1.0, index=d.index), pd.to_numeric(d["pe_dynamic"], errors="coerce"))
    if "pb" in d.columns:
        d["bp"] = _safe_div(pd.Series(1.0, index=d.index), pd.to_numeric(d["pb"], errors="coerce"))
    if "total_mcap" in d.columns:
        d["log_mcap"] = np.log(pd.to_numeric(d["total_mcap"], errors="coerce").clip(lower=1))
    if "float_mcap" in d.columns:
        d["log_float_mcap"] = np.log(pd.to_numeric(d["float_mcap"], errors="coerce").clip(lower=1))
    return d


def add_market_features(panel: pd.DataFrame) -> pd.DataFrame:
    """在已拼接的全市场面板上计算市场收益、beta、相关性。

    市场收益为当日全样本等权平均收益；beta/相关性使用过去 60 个交易日滚动窗口。
    """
    d = panel.copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.sort_values(["code", "date"]).reset_index(drop=True)
    d["market_ret"] = d.groupby("date")["ret_1"].transform("mean")

    beta_parts: list[pd.Series] = []
    corr_parts: list[pd.Series] = []
    for _, g in d.groupby("code", sort=False):
        g = g.sort_values("date")
        m = g["market_ret"]
        r = g["ret_1"]
        cov = r.rolling(60, min_periods=30).cov(m)
        var = m.rolling(60, min_periods=30).var()
        beta_parts.append(cov / var.replace(0, np.nan))
        corr_parts.append(r.rolling(60, min_periods=30).corr(m))
    if beta_parts:
        d["beta_60"] = pd.concat(beta_parts).sort_index()
        d["market_corr_60"] = pd.concat(corr_parts).sort_index()
    else:
        d["beta_60"] = np.nan
        d["market_corr_60"] = np.nan
    return d


def build_panel_features(panel: pd.DataFrame) -> pd.DataFrame:
    """对全市场面板逐股票计算特征，再追加市场 beta/相关性。"""
    parts = [build_symbol_features(g) for _, g in panel.groupby("code", sort=False)]
    out = pd.concat(parts, ignore_index=True) if parts else panel.copy()
    out = add_market_features(out)
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    return out.sort_values(["date", "code"]).reset_index(drop=True)


def available_features(df: pd.DataFrame) -> list[str]:
    wanted = BASE_FEATURES + CROSS_SECTIONAL_FEATURES + VALUATION_FEATURES
    return [c for c in wanted if c in df.columns]


def cross_sectional_rank(df: pd.DataFrame, cols: list[str], suffix: str = "_cs") -> pd.DataFrame:
    """按交易日做横截面百分位排名（0~1），缺失保持 NaN。"""
    d = df.copy()
    for c in cols:
        if c not in d.columns:
            continue
        d[c + suffix] = d.groupby("date")[c].rank(pct=True, method="average")
    return d


def winsorize_cross_section(df: pd.DataFrame, cols: list[str], lower: float = 0.01, upper: float = 0.99) -> pd.DataFrame:
    """按交易日缩尾，避免极端值主导线性模型。"""
    d = df.copy()
    for c in cols:
        if c not in d.columns:
            continue
        grp = d.groupby("date")[c]
        lo = grp.transform(lambda s: s.quantile(lower))
        hi = grp.transform(lambda s: s.quantile(upper))
        d[c] = d[c].clip(lower=lo, upper=hi)
    return d
