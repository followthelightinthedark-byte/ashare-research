"""标签与时间序列切分。

核心标签（与 T+1 相容）：
    fwd_ret_h(t) = open(t+1+h) / open(t+1) - 1
含义：在 t 日收盘后得到信号，t+1 日开盘买入，持有 h 个交易日后在 open(t+1+h) 卖出。
h=1 时是 t+1 开盘到 t+2 开盘的隔夜+日内收益，规避“当日买当日卖”。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator

import numpy as np
import pandas as pd


def add_forward_labels(panel: pd.DataFrame, horizons: Iterable[int] = (1, 5)) -> pd.DataFrame:
    d = panel.copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.sort_values(["code", "date"]).reset_index(drop=True)
    for h in horizons:
        entry = d.groupby("code", group_keys=False)["open"].shift(-1)
        exit_ = d.groupby("code", group_keys=False)["open"].shift(-(1 + h))
        d[f"fwd_ret_{h}"] = exit_ / entry - 1.0
        d[f"label_cls_{h}"] = np.where(d[f"fwd_ret_{h}"].notna(), (d[f"fwd_ret_{h}"] > 0).astype(float), np.nan)
        d[f"label_rank_{h}"] = d.groupby("date")[f"fwd_ret_{h}"].rank(pct=True, method="average")
    d["date"] = d["date"].dt.strftime("%Y-%m-%d")
    return d


@dataclass(frozen=True)
class Split:
    fold: int
    train_dates: tuple[str, ...]
    test_dates: tuple[str, ...]


def purged_walk_forward_splits(
    dates: Iterable[str],
    *,
    train_window: int = 252,
    test_window: int = 21,
    min_train: int = 252,
    embargo: int = 1,
    expanding: bool = False,
) -> Iterator[Split]:
    """生成 walk-forward 切分。

    embargo 应至少等于标签 horizon（重叠期 purge）。训练集最后一天距测试集第一天至少
    隔 embargo 个交易日，避免训练标签使用测试期的价格。
    """
    ds = sorted({str(x) for x in dates})
    n = len(ds)
    start_test = max(min_train + embargo, train_window + embargo if not expanding else min_train + embargo)
    fold = 0
    while start_test < n:
        train_lo = 0 if expanding else max(0, start_test - embargo - train_window)
        train_hi = start_test - embargo
        train = ds[train_lo:train_hi]
        test = ds[start_test : min(n, start_test + test_window)]
        if len(train) >= min_train and len(test) > 0:
            yield Split(fold=fold, train_dates=tuple(train), test_dates=tuple(test))
            fold += 1
        start_test += test_window


def make_supervised(
    panel: pd.DataFrame,
    feature_cols: list[str],
    horizon: int = 1,
    *,
    label: str | None = None,
    require_tradable: bool = False,
) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """返回 X, y, meta。meta 包含 date/code/fwd_ret_h；默认只用标签非空的样本。"""
    label_col = label or f"fwd_ret_{horizon}"
    cols = [c for c in feature_cols if c in panel.columns]
    need = ["date", "code", label_col] + cols
    if require_tradable and "tradable_buy" in panel.columns:
        need.append("tradable_buy")
    d = panel[need].copy()
    d[label_col] = pd.to_numeric(d[label_col], errors="coerce")
    d = d.dropna(subset=[label_col])
    if require_tradable and "tradable_buy" in d.columns:
        d = d[d["tradable_buy"].astype(bool)]
    X = d[cols].astype(float).replace([np.inf, -np.inf], np.nan)
    y = d[label_col].astype(float)
    meta = d[["date", "code", label_col]].copy()
    return X.reset_index(drop=True), y.reset_index(drop=True), meta.reset_index(drop=True)
