"""预测 vs 实际偏差分析（离线参考实现，后续移植到 Android Room/本地计算）。

输入为已到期样本：每行包含预测收益、实际收益、分数；可选区间上下界、基准收益、置信度、模型名。
输出：逐行偏差、总体指标、按日期/分数分桶/置信度/模型分组。
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .metrics import daily_ic, ic_summary


def evaluate_deviation(
    pred: pd.DataFrame,
    *,
    pred_col: str = "pred_ret",
    actual_col: str = "actual_ret",
    score_col: str = "score",
    low_col: str | None = None,
    high_col: str | None = None,
    benchmark_col: str | None = None,
    k: int = 10,
) -> dict[str, Any]:
    d = pred.copy()
    for c in (pred_col, actual_col, score_col):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=[pred_col, actual_col]).reset_index(drop=True)
    if d.empty:
        return {"summary": {"n": 0}, "rows": d, "by_date": pd.DataFrame(), "by_score_bucket": pd.DataFrame()}
    d["bias"] = d[actual_col] - d[pred_col]
    d["abs_error"] = d["bias"].abs()
    d["sq_error"] = d["bias"] ** 2
    d["direction_correct"] = (np.sign(d[pred_col]) == np.sign(d[actual_col])).astype(float)
    if benchmark_col and benchmark_col in d.columns:
        d["excess_actual"] = d[actual_col] - pd.to_numeric(d[benchmark_col], errors="coerce")
        d["excess_bias"] = d["excess_actual"] - d[pred_col]
    interval_ok = None
    if low_col and high_col and low_col in d.columns and high_col in d.columns:
        lo = pd.to_numeric(d[low_col], errors="coerce")
        hi = pd.to_numeric(d[high_col], errors="coerce")
        d["interval_covered"] = ((d[actual_col] >= lo) & (d[actual_col] <= hi)).astype(float)
        d.loc[lo.isna() | hi.isna(), "interval_covered"] = np.nan
        interval_ok = d["interval_covered"].dropna()

    score_ic = daily_ic(d, score_col=score_col, ret_col=actual_col, method="pearson")
    rank_ic = daily_ic(d, score_col=score_col, ret_col=actual_col, method="spearman")

    summary: dict[str, Any] = {
        "n": int(len(d)),
        "n_dates": int(d["date"].nunique()) if "date" in d.columns else None,
        "mean_pred": float(d[pred_col].mean()),
        "mean_actual": float(d[actual_col].mean()),
        "mean_bias": float(d["bias"].mean()),
        "mae": float(d["abs_error"].mean()),
        "rmse": float(np.sqrt(d["sq_error"].mean())),
        "direction_accuracy": float(d["direction_correct"].mean()),
        "ic": ic_summary(score_ic),
        "rank_ic": ic_summary(rank_ic),
    }
    if interval_ok is not None and len(interval_ok):
        summary["interval_coverage"] = float(interval_ok.mean())
    if "excess_actual" in d.columns:
        summary["mean_excess_actual"] = float(d["excess_actual"].mean())
        summary["mean_excess_bias"] = float(d["excess_bias"].mean())

    by_date = pd.DataFrame()
    if "date" in d.columns:
        rows = []
        for date, g in d.groupby("date", sort=True):
            rows.append({
                "date": str(date),
                "n": int(len(g)),
                "mean_pred": float(g[pred_col].mean()),
                "mean_actual": float(g[actual_col].mean()),
                "mean_bias": float(g["bias"].mean()),
                "mae": float(g["abs_error"].mean()),
                "direction_accuracy": float(g["direction_correct"].mean()),
            })
        by_date = pd.DataFrame(rows)

    by_score_bucket = pd.DataFrame()
    if d[score_col].nunique() >= 5:
        ranks = d[score_col].rank(method="first")
        d["_score_bucket"] = pd.qcut(ranks, 5, labels=["Q1", "Q2", "Q3", "Q4", "Q5"])
        by_score_bucket = d.groupby("_score_bucket", observed=True).agg(
            n=("bias", "size"),
            mean_pred=(pred_col, "mean"),
            mean_actual=(actual_col, "mean"),
            mean_bias=("bias", "mean"),
            mae=("abs_error", "mean"),
            direction_accuracy=("direction_correct", "mean"),
        ).reset_index().rename(columns={"_score_bucket": "score_bucket"})

    result: dict[str, Any] = {
        "summary": summary,
        "rows": d,
        "by_date": by_date,
        "by_score_bucket": by_score_bucket,
    }
    for col, name in (("confidence", "by_confidence"), ("model", "by_model")):
        if col in d.columns:
            result[name] = d.groupby(col, dropna=False).agg(
                n=("bias", "size"),
                mean_pred=(pred_col, "mean"),
                mean_actual=(actual_col, "mean"),
                mean_bias=("bias", "mean"),
                mae=("abs_error", "mean"),
                direction_accuracy=("direction_correct", "mean"),
            ).reset_index()
    # Top-K 实际/预测偏差（按每个交易日 score 排序后汇总）
    if "date" in d.columns and "code" in d.columns and "score" in d.columns:
        top_rows = []
        for date, g in d.groupby("date", sort=True):
            kk = min(k, len(g))
            top = g.nlargest(kk, score_col)
            top_rows.append({
                "date": str(date),
                "k": int(kk),
                "top_mean_pred": float(top[pred_col].mean()),
                "top_mean_actual": float(top[actual_col].mean()),
                "top_bias": float(top["bias"].mean()),
                "top_direction_accuracy": float(top["direction_correct"].mean()),
            })
        result["topk"] = pd.DataFrame(top_rows)
    return result
