"""Walk-forward 训练/预测与评估。"""
from __future__ import annotations

import logging
from typing import Any, Callable

import numpy as np
import pandas as pd

from .labels import make_supervised, purged_walk_forward_splits
from .metrics import evaluate_predictions
from .models import BaseForecaster, make_model

log = logging.getLogger("ashare.backtest")


def run_walk_forward(
    panel: pd.DataFrame,
    feature_cols: list[str],
    model: str | Callable[[], BaseForecaster] = "ridge",
    *,
    horizon: int = 1,
    train_window: int = 252,
    test_window: int = 21,
    min_train: int = 252,
    embargo: int | None = None,
    expanding: bool = False,
    min_train_rows: int = 500,
    verbose: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """滚动训练并预测。返回 (predictions, folds)。

    predictions 列：date, code, score, fwd_ret_{horizon}, fold。
    """
    label_col = f"fwd_ret_{horizon}"
    embargo = horizon if embargo is None else int(embargo)
    dates = sorted(panel["date"].astype(str).unique())
    preds: list[pd.DataFrame] = []
    fold_rows: list[dict[str, Any]] = []

    for split in purged_walk_forward_splits(
        dates,
        train_window=train_window,
        test_window=test_window,
        min_train=min_train,
        embargo=embargo,
        expanding=expanding,
    ):
        train_df = panel[panel["date"].astype(str).isin(set(split.train_dates))]
        test_df = panel[panel["date"].astype(str).isin(set(split.test_dates))]
        X_train, y_train, _ = make_supervised(train_df, feature_cols, horizon=horizon, label=label_col)
        if len(X_train) < min_train_rows or len(test_df) == 0:
            continue
        X_test = test_df[[c for c in feature_cols if c in test_df.columns]].astype(float).replace([np.inf, -np.inf], np.nan)
        y_test = pd.to_numeric(test_df[label_col], errors="coerce") if label_col in test_df.columns else pd.Series(np.nan, index=test_df.index)

        if callable(model) and not isinstance(model, str):
            m = model()
        else:
            m = make_model(str(model))
        m.fit(X_train, y_train)
        score = m.predict(X_test)
        pred = pd.DataFrame(
            {
                "date": test_df["date"].astype(str).to_numpy(),
                "code": test_df["code"].astype(str).to_numpy(),
                "score": np.asarray(score, dtype=float),
                label_col: y_test.to_numpy(dtype=float),
                "fold": split.fold,
            }
        )
        preds.append(pred)
        fold_rows.append(
            {
                "fold": split.fold,
                "train_start": split.train_dates[0],
                "train_end": split.train_dates[-1],
                "test_start": split.test_dates[0],
                "test_end": split.test_dates[-1],
                "n_train_dates": len(split.train_dates),
                "n_test_dates": len(split.test_dates),
                "n_train_rows": int(len(X_train)),
                "n_test_rows": int(len(test_df)),
                "model": m.name,
            }
        )
        if verbose:
            log.info(
                "fold %d | train %s..%s (%d rows) | test %s..%s (%d rows) | %s",
                split.fold, split.train_dates[0], split.train_dates[-1], len(X_train),
                split.test_dates[0], split.test_dates[-1], len(test_df), m.name,
            )

    if not preds:
        raise RuntimeError("walk-forward produced no predictions; check dates/train_window/min_train_rows")
    return pd.concat(preds, ignore_index=True), pd.DataFrame(fold_rows)


def evaluate_walk_forward(
    pred: pd.DataFrame,
    *,
    horizon: int = 1,
    k: int = 50,
    cost_bps: float = 10.0,
    long_short: bool = False,
) -> dict[str, Any]:
    label_col = f"fwd_ret_{horizon}"
    d = pred.dropna(subset=[label_col, "score"]).copy()
    return evaluate_predictions(
        d,
        score_col="score",
        ret_col=label_col,
        k=k,
        cost_bps=cost_bps,
        long_short=long_short,
        rebalance_every=max(1, horizon),
    )
