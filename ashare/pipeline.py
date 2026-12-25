"""端到端流水线：采集 → 校验 → 特征/标签 → walk-forward → 评估/报告。"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from .backtest import evaluate_walk_forward, run_walk_forward
from .config import DEFAULT_END, DEFAULT_START, Paths
from .eastmoney import EastMoneyClient
from .features import (
    BASE_FEATURES,
    CROSS_SECTIONAL_FEATURES,
    VALUATION_FEATURES,
    available_features,
    build_panel_features,
    cross_sectional_rank,
)
from .labels import add_forward_labels
from .models import MomentumForecaster
from .quality import compare_sources, validate_daily, validate_universe
from .storage import DataStore
from .synthetic import make_synthetic_panel
from .utils import ensure_dir, setup_logging, utc_now, write_json

log = logging.getLogger("ashare.pipeline")


def prepare_panel(panel: pd.DataFrame, *, rank_features: bool = True) -> pd.DataFrame:
    """由原始面板生成特征、标签与横截面排名特征。"""
    feat = build_panel_features(panel)
    feat = add_forward_labels(feat, horizons=(1, 5))
    raw_cols = available_features(feat)
    if rank_features:
        feat = cross_sectional_rank(feat, raw_cols, suffix="_cs")
    return feat


def model_feature_columns(panel: pd.DataFrame, rank_features: bool = True) -> list[str]:
    raw_cols = available_features(panel)
    if rank_features:
        cols = [c + "_cs" for c in raw_cols if c + "_cs" in panel.columns]
        if cols:
            return cols
    return raw_cols


# ---------------------------- 实盘/历史采集 ----------------------------
def collect_universe(data_dir: str | Path, include_bse: bool = True, client: EastMoneyClient | None = None) -> pd.DataFrame:
    store = DataStore(Path(data_dir))
    client = client or EastMoneyClient()
    df = client.fetch_universe(include_bse=include_bse)
    snapshot_date = pd.Timestamp.now(tz="Asia/Shanghai").strftime("%Y-%m-%d")
    report = validate_universe(df)
    store.save_universe(df, snapshot_date)
    write_json(Path(data_dir) / "raw" / "universe" / f"quality_{snapshot_date}.json", report.to_dict())
    log.info("universe saved: %d rows, boards=%s", len(df), df["board"].value_counts().to_dict())
    return df


def collect_daily(
    data_dir: str | Path,
    *,
    codes: Iterable[str] | None = None,
    start: str = DEFAULT_START,
    end: str = DEFAULT_END,
    adjust: str = "qfq",
    limit: int | None = None,
    min_interval: float = 0.25,
    resume: bool = True,
    client: EastMoneyClient | None = None,
) -> dict[str, Any]:
    store = DataStore(Path(data_dir))
    client = client or EastMoneyClient(min_interval=min_interval)
    universe = store.load_universe()
    if codes is None:
        code_list = universe["code"].astype(str).str.zfill(6).tolist()
    else:
        code_list = [str(c).zfill(6) for c in codes]
    if limit:
        code_list = code_list[: int(limit)]
    failures: list[dict[str, Any]] = []
    ok = 0
    skipped = 0
    for idx, code in enumerate(code_list, 1):
        path = store.daily_path(code)
        fetch_start = start
        had_old = path.exists()
        today_str = pd.Timestamp.now(tz="Asia/Shanghai").strftime("%Y%m%d")
        effective_end = min(str(end), today_str)
        if resume and path.exists():
            try:
                old = store.load_daily(code)
                last = str(pd.to_datetime(old["date"]).max().date()).replace("-", "")
                if adjust == "qfq":
                    # 前复权历史会随分红除权变化，必须全量重抓
                    fetch_start = start
                else:
                    if last >= effective_end:
                        skipped += 1
                        continue
                    fetch_start = (pd.to_datetime(last) + pd.Timedelta(days=1)).strftime("%Y%m%d")
                    if fetch_start > effective_end:
                        skipped += 1
                        continue
            except Exception as exc:  # noqa: BLE001
                log.warning("resume read failed %s: %s", code, exc)
        try:
            df = client.fetch_daily(code, start=fetch_start, end=end, adjust=adjust)
            if df.empty:
                if resume and had_old:
                    skipped += 1
                else:
                    failures.append({"code": code, "error": "empty"})
                continue
            report = validate_daily(df, code=code)
            store.upsert_daily(code, df)
            ok += 1
            if idx % 50 == 0 or idx == len(code_list):
                log.info("download progress %d/%d | ok=%d skipped=%d fail=%d | last=%s rows=%d issues=%d",
                         idx, len(code_list), ok, skipped, len(failures), code, len(df), report.n_issues)
        except Exception as exc:  # noqa: BLE001
            failures.append({"code": code, "error": repr(exc)})
            log.warning("download failed %s: %s", code, exc)
    out_dir = ensure_dir(Path(data_dir).parent / "outputs")
    fail_path = out_dir / "download_failures.csv"
    pd.DataFrame(failures, columns=["code", "error"]).to_csv(fail_path, index=False)
    summary = {"requested": len(code_list), "ok": ok, "skipped": skipped, "failed": len(failures), "failures_file": str(fail_path), "updated_at": utc_now()}
    write_json(out_dir / "download_summary.json", summary)
    return summary


def build_live_panel(
    data_dir: str | Path,
    *,
    codes: Iterable[str] | None = None,
    start: str | None = None,
    end: str | None = None,
    save: bool = True,
) -> pd.DataFrame:
    """读取 raw/daily，生成原始面板与特征面板。

    注意：默认只合并按代码可静态推断的板块，不使用“当前 ST/当前市值/当前估值”回填历史，
    避免快照信息泄漏；历史 ST、市值、财务需另行接入 PIT 数据。
    """
    store = DataStore(Path(data_dir))
    available_codes = store.list_daily_codes()
    use_codes = [str(c).zfill(6) for c in codes] if codes is not None else available_codes
    frames = []
    for code in use_codes:
        if code not in available_codes:
            continue
        d = store.load_daily(code)
        frames.append(d)
    if not frames:
        raise RuntimeError("no daily data found; run collect_daily first")
    raw = pd.concat(frames, ignore_index=True)
    raw["date"] = pd.to_datetime(raw["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    if start:
        raw = raw[raw["date"] >= pd.to_datetime(start).strftime("%Y-%m-%d")]
    if end:
        raw = raw[raw["date"] <= pd.to_datetime(end).strftime("%Y-%m-%d")]
    from .eastmoney import infer_exchange_board

    if "board" not in raw.columns:
        raw["board"] = raw["code"].map(lambda c: infer_exchange_board(str(c))[1])
    if "is_st" not in raw.columns:
        raw["is_st"] = False
    raw = raw.sort_values(["date", "code"]).reset_index(drop=True)
    if save:
        store.save_panel(raw, name="raw_panel")
    feat = prepare_panel(raw)
    if save:
        store.save_panel(feat, name="features")
    log.info("live panel built: rows=%d codes=%d dates=%d features=%d", len(feat), feat["code"].nunique(), feat["date"].nunique(), len(model_feature_columns(feat)))
    return feat


def validate_live_store(data_dir: str | Path, sample: int | None = None) -> dict[str, Any]:
    store = DataStore(Path(data_dir))
    codes = store.list_daily_codes()
    if sample:
        codes = codes[: int(sample)]
    reports = []
    for code in codes:
        try:
            reports.append(validate_daily(store.load_daily(code), code=code))
        except Exception as exc:  # noqa: BLE001
            reports.append({"code": code, "error": repr(exc)})
    total_rows = sum(r.rows for r in reports if hasattr(r, "rows"))
    total_issues = sum(r.n_issues for r in reports if hasattr(r, "n_issues"))
    issue_frames = [r.issues for r in reports if hasattr(r, "issues") and len(r.issues)]
    all_issues = pd.concat(issue_frames, ignore_index=True) if issue_frames else pd.DataFrame()
    summary = {
        "n_files_checked": len(codes),
        "total_rows": int(total_rows),
        "total_issues": int(total_issues),
        "by_type": all_issues["type"].value_counts().to_dict() if len(all_issues) else {},
        "updated_at": utc_now(),
    }
    out_dir = ensure_dir(Path(data_dir).parent / "outputs")
    write_json(out_dir / "quality_report.json", summary)
    if len(all_issues):
        all_issues.to_csv(out_dir / "quality_issues.csv", index=False)
    return summary


# ---------------------------- 合成数据演示 ----------------------------
def _jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj) if np.isfinite(obj) else None
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def run_demo(
    output_dir: str | Path | None = None,
    *,
    n_stocks: int = 240,
    n_days: int = 520,
    seed: int = 42,
    models: tuple[str, ...] = ("zero", "momentum", "ridge"),
    k: int = 30,
    cost_bps: float = 10.0,
    long_short: bool = False,
) -> dict[str, Any]:
    setup_logging()
    out = ensure_dir(output_dir or Paths().output_dir)
    log.info("synthetic panel: n_stocks=%d n_days=%d seed=%d", n_stocks, n_days, seed)
    raw = make_synthetic_panel(n_stocks=n_stocks, n_days=n_days, seed=seed)
    panel = prepare_panel(raw)
    feature_cols = model_feature_columns(panel)
    log.info("prepared panel rows=%d dates=%d features=%d", len(panel), panel["date"].nunique(), len(feature_cols))
    # 保存特征面板（demo 规模可接受）
    panel.to_csv(out / "demo_features.csv.gz", index=False, compression="gzip")
    results: dict[str, Any] = {}
    summary_rows = []
    for model_name in models:
        if model_name == "momentum":
            model_arg: Any = lambda: MomentumForecaster(feature="ret_20_cs")
        else:
            model_arg = model_name
        try:
            pred, folds = run_walk_forward(
                panel, feature_cols, model=model_arg, horizon=1,
                train_window=252, test_window=21, min_train=252, embargo=1,
                verbose=False,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("model %s skipped: %s", model_name, exc)
            results[model_name] = {"error": repr(exc)}
            continue
        metrics = evaluate_walk_forward(pred, horizon=1, k=k, cost_bps=cost_bps, long_short=long_short)
        results[model_name] = _jsonable(metrics)
        pred.to_csv(out / f"demo_predictions_{model_name}.csv.gz", index=False, compression="gzip")
        folds.to_csv(out / f"demo_folds_{model_name}.csv", index=False)
        ic = metrics["ic"]
        ric = metrics["rank_ic"]
        bt = metrics["backtest"]
        summary_rows.append(
            {
                "model": model_name,
                "ic_mean": ic.get("mean_ic"),
                "rank_ic_mean": ric.get("mean_ic"),
                "icir": ic.get("icir"),
                "rank_icir": ric.get("icir"),
                "ann_return": bt.get("annualized_return"),
                "sharpe": bt.get("sharpe"),
                "max_drawdown": bt.get("max_drawdown"),
                "avg_turnover": bt.get("avg_turnover"),
                "total_cost": bt.get("total_cost"),
            }
        )
        log.info("model=%s | IC=%.4f RankIC=%.4f ICIR=%.3f | ann_ret=%.2f%% Sharpe=%.2f MaxDD=%.2f%%",
                 model_name, ic.get("mean_ic", np.nan), ric.get("mean_ic", np.nan), ic.get("icir", np.nan),
                 100 * bt.get("annualized_return", np.nan), bt.get("sharpe", np.nan), 100 * bt.get("max_drawdown", np.nan))

    result = {
        "generated_at": utc_now(),
        "data": "synthetic (pipeline validation only, not real market evidence)",
        "n_stocks": n_stocks, "n_days": n_days, "seed": seed,
        "n_rows": int(len(panel)), "n_dates": int(panel["date"].nunique()),
        "n_features": len(feature_cols),
        "k": k, "cost_bps": cost_bps, "long_short": long_short,
        "models": results,
    }
    write_json(out / "demo_metrics.json", result)
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(out / "demo_summary.csv", index=False)
    _write_demo_report(out / "demo_report.md", result, summary_df)
    return result


def _write_demo_report(path: Path, result: dict[str, Any], summary: pd.DataFrame) -> None:
    first_model = next((v for v in result["models"].values() if isinstance(v, dict) and "benchmark_equal_weight" in v), None)
    bench_ann = first_model["benchmark_equal_weight"].get("annualized_return") if first_model else None
    bench_text = f"{100 * bench_ann:.2f}%" if isinstance(bench_ann, (int, float)) and np.isfinite(bench_ann) else "—"
    lines = [
        "# 合成数据流水线验证报告",
        "",
        f"- 生成时间：{result['generated_at']}",
        f"- 数据：合成面板 {result['n_stocks']} 只 × {result['n_days']} 个交易日，共 {result['n_rows']} 行，{result['n_features']} 个特征",
        f"- 回测：Top-{result['k']} 等权，单边成本 {result['cost_bps']} bps，long_short={result['long_short']}",
        f"- 全市场等权基准（同一前瞻收益）：年化 {bench_text}",
        "- 目的：验证特征、标签、walk-forward、成本与指标计算链路；**不是对真实 A 股的收益证明**。",
        "",
        "| 模型 | 平均 IC | 平均 RankIC | ICIR | RankICIR | 年化收益 | Sharpe | 最大回撤 | 平均换手 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in summary.iterrows():
        def fmt(x: Any, pct: bool = False) -> str:
            if x is None or (isinstance(x, float) and not np.isfinite(x)):
                return "—"
            return f"{100*x:.2f}%" if pct else f"{x:.4f}"
        lines.append(
            f"| {r['model']} | {fmt(r['ic_mean'])} | {fmt(r['rank_ic_mean'])} | {fmt(r['icir'])} | {fmt(r['rank_icir'])} | "
            f"{fmt(r['ann_return'], True)} | {fmt(r['sharpe'])} | {fmt(r['max_drawdown'], True)} | {fmt(r['avg_turnover'])} |"
        )
    lines += [
        "",
        "## 解读要点",
        "",
        "1. `zero` 为随机游走基线：预测全为 0，IC 无定义；Top-K 实际是按代码顺序选股，用来暴露“没有信号也能靠单边市场上涨”的假象。",
        "2. `momentum` 直接使用横截面 20 日动量排名；`ridge` 使用全部量价/流动性/波动/市场 beta 特征做岭回归。",
        "3. 合成数据内置了动量/价值/质量效应，因此模型跑赢零基线只说明流水线能识别已知信号，不代表真实市场可复制。",
        "4. 真实研究必须替换为复权行情 + PIT 财务 + 退市股 + 涨跌停/停牌可成交性 + 更严格成本与容量模型。",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
