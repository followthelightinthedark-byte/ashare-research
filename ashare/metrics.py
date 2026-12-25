"""预测信号评估：IC、RankIC、分层收益、Top-K 组合与交易成本。"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def daily_ic(
    pred: pd.DataFrame,
    score_col: str = "score",
    ret_col: str = "fwd_ret_1",
    method: str = "pearson",
    min_n: int = 5,
) -> pd.Series:
    rows: dict[str, float] = {}
    for date, g in pred.groupby("date", sort=True):
        x = pd.to_numeric(g[score_col], errors="coerce")
        y = pd.to_numeric(g[ret_col], errors="coerce")
        mask = np.isfinite(x) & np.isfinite(y)
        if int(mask.sum()) < min_n or x[mask].nunique() < 2 or y[mask].nunique() < 2:
            continue
        xv, yv = x[mask], y[mask]
        if method == "spearman":
            # 不依赖 scipy：先各自 rank，再算 Pearson
            rows[str(date)] = float(xv.rank(method="average").corr(yv.rank(method="average")))
        else:
            rows[str(date)] = float(xv.corr(yv))
    return pd.Series(rows, dtype=float).sort_index()


def ic_summary(ic: pd.Series) -> dict[str, Any]:
    ic = ic.dropna()
    n = int(len(ic))
    if n == 0:
        return {"n_days": 0, "mean_ic": np.nan, "std_ic": np.nan, "icir": np.nan, "t_stat": np.nan, "positive_rate": np.nan}
    mean = float(ic.mean())
    std = float(ic.std(ddof=1)) if n > 1 else np.nan
    icir = mean / std if std and std > 0 else np.nan
    t_stat = icir * np.sqrt(n) if np.isfinite(icir) else np.nan
    return {
        "n_days": n,
        "mean_ic": mean,
        "std_ic": std,
        "icir": icir,
        "t_stat": t_stat,
        "positive_rate": float((ic > 0).mean()),
        "ic_p25": float(ic.quantile(0.25)),
        "ic_p75": float(ic.quantile(0.75)),
    }


def quantile_returns(
    pred: pd.DataFrame,
    score_col: str = "score",
    ret_col: str = "fwd_ret_1",
    q: int = 5,
) -> pd.DataFrame:
    """每个交易日按 score 分 q 组，返回各组的平均未来收益与样本数。"""
    records: list[dict[str, Any]] = []
    for date, g in pred.groupby("date", sort=True):
        g = g[[score_col, ret_col]].replace([np.inf, -np.inf], np.nan).dropna()
        if len(g) < q:
            continue
        # 先 rank 再 qcut，避免重复值导致分箱失败
        ranks = g[score_col].rank(method="first")
        g = g.assign(quantile=pd.qcut(ranks, q=q, labels=False) + 1)
        means = g.groupby("quantile")[ret_col].mean()
        for k in range(1, q + 1):
            records.append({"date": date, "quantile": k, "ret": float(means.get(k, np.nan)), "n": int((g["quantile"] == k).sum())})
    return pd.DataFrame(records)


def topk_backtest(
    pred: pd.DataFrame,
    *,
    score_col: str = "score",
    ret_col: str = "fwd_ret_1",
    k: int = 50,
    cost_bps: float = 10.0,
    long_short: bool = False,
    rebalance_every: int = 1,
    periods_per_year: float | None = None,
    risk_free: float = 0.0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Top-K 组合回测（等权）。

    cost_bps 为单边换手成本（基点）；每期成本 = 换手率 × cost_bps/10000。
    多空组合同时计两条腿成本。收益为 ret_col（应为可交易的前瞻收益）。
    """
    if k <= 0:
        raise ValueError("k must be positive")
    dates = sorted(pred["date"].astype(str).unique())
    if rebalance_every > 1:
        dates = dates[::rebalance_every]
    if periods_per_year is None:
        periods_per_year = 242.0 / max(1, rebalance_every)

    prev_long: set[str] = set()
    prev_short: set[str] = set()
    rows: list[dict[str, Any]] = []
    for date in dates:
        g = pred[pred["date"].astype(str) == date][["code", score_col, ret_col]].copy()
        g[score_col] = pd.to_numeric(g[score_col], errors="coerce")
        g[ret_col] = pd.to_numeric(g[ret_col], errors="coerce")
        g = g.replace([np.inf, -np.inf], np.nan).dropna().sort_values(score_col, ascending=False)
        if len(g) < min(k, 5):
            continue
        n_side = min(k, len(g) // 2 if long_short else len(g))
        long = g.head(n_side)
        short = g.tail(n_side) if long_short else g.iloc[0:0]
        long_ret = float(long[ret_col].mean())
        short_ret = float(short[ret_col].mean()) if long_short else 0.0
        gross = long_ret - short_ret

        curr_long = set(long["code"].astype(str))
        curr_short = set(short["code"].astype(str))
        turn_long = 1.0 if not prev_long else 1.0 - len(prev_long & curr_long) / max(len(prev_long), len(curr_long))
        turn_short = 0.0
        if long_short:
            turn_short = 1.0 if not prev_short else 1.0 - len(prev_short & curr_short) / max(len(prev_short), len(curr_short))
        turnover = turn_long + (turn_short if long_short else 0.0)
        cost = turnover * cost_bps / 10000.0
        net = gross - cost
        rows.append(
            {
                "date": date,
                "n": int(len(g)),
                "n_long": int(len(long)),
                "n_short": int(len(short)),
                "gross_ret": gross,
                "turnover": float(turnover),
                "cost": float(cost),
                "net_ret": net,
            }
        )
        prev_long, prev_short = curr_long, curr_short

    curve = pd.DataFrame(rows)
    if curve.empty:
        return curve, {"n_periods": 0}
    curve["equity"] = (1.0 + curve["net_ret"]).cumprod()
    curve["gross_equity"] = (1.0 + curve["gross_ret"]).cumprod()
    running_max = curve["equity"].cummax()
    curve["drawdown"] = curve["equity"] / running_max - 1.0
    n = len(curve)
    total_return = float(curve["equity"].iloc[-1] - 1.0)
    ann_return = float((1.0 + total_return) ** (periods_per_year / n) - 1.0) if n > 0 else np.nan
    net_std = float(curve["net_ret"].std(ddof=1)) if n > 1 else np.nan
    ann_vol = net_std * np.sqrt(periods_per_year) if np.isfinite(net_std) else np.nan
    sharpe = (float(curve["net_ret"].mean()) - risk_free / periods_per_year) / net_std * np.sqrt(periods_per_year) if net_std and net_std > 0 else np.nan
    max_dd = float(curve["drawdown"].min())
    calmar = ann_return / abs(max_dd) if max_dd < 0 else np.nan
    summary = {
        "n_periods": int(n),
        "total_return": total_return,
        "annualized_return": ann_return,
        "annualized_vol": float(ann_vol) if np.isfinite(ann_vol) else np.nan,
        "sharpe": float(sharpe) if np.isfinite(sharpe) else np.nan,
        "max_drawdown": max_dd,
        "calmar": float(calmar) if np.isfinite(calmar) else np.nan,
        "win_rate": float((curve["net_ret"] > 0).mean()),
        "avg_gross_ret": float(curve["gross_ret"].mean()),
        "avg_net_ret": float(curve["net_ret"].mean()),
        "avg_turnover": float(curve["turnover"].mean()),
        "total_cost": float(curve["cost"].sum()),
        "periods_per_year": float(periods_per_year),
    }
    return curve, summary


def evaluate_predictions(
    pred: pd.DataFrame,
    *,
    score_col: str = "score",
    ret_col: str = "fwd_ret_1",
    k: int = 50,
    cost_bps: float = 10.0,
    long_short: bool = False,
    rebalance_every: int = 1,
) -> dict[str, Any]:
    pearson = daily_ic(pred, score_col, ret_col, method="pearson")
    rank = daily_ic(pred, score_col, ret_col, method="spearman")
    _, bt = topk_backtest(
        pred, score_col=score_col, ret_col=ret_col, k=k, cost_bps=cost_bps,
        long_short=long_short, rebalance_every=rebalance_every,
    )
    q = quantile_returns(pred, score_col, ret_col, q=5)
    q_mean = q.groupby("quantile")["ret"].mean().to_dict() if not q.empty else {}
    bench = pred.dropna(subset=[ret_col]).groupby("date")[ret_col].mean().sort_index()
    if rebalance_every > 1:
        bench = bench.iloc[::rebalance_every]
    bench_ann = float((1.0 + bench).prod() ** (242.0 / max(1, len(bench) * rebalance_every)) - 1.0) if len(bench) else np.nan
    bench_std = float(bench.std(ddof=1)) if len(bench) > 1 else np.nan
    bench_sharpe = float(bench.mean() / bench_std * np.sqrt(242.0 / max(1, rebalance_every))) if bench_std and bench_std > 0 else np.nan
    return {
        "ic": ic_summary(pearson),
        "rank_ic": ic_summary(rank),
        "backtest": bt,
        "benchmark_equal_weight": {
            "n_days": int(len(bench)),
            "mean_daily_ret": float(bench.mean()) if len(bench) else np.nan,
            "annualized_return": bench_ann,
            "sharpe": bench_sharpe,
        },
        "quantile_mean_ret": {str(k): float(v) for k, v in q_mean.items()},
        "n_pred_rows": int(len(pred)),
    }
