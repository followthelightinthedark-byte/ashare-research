"""walk-forward 训练/评估脚本：合成面板或公开历史日线，生成模型中心产物与注册表。

示例：
    python backend/train_model.py --source synthetic
    python backend/train_model.py --source eastmoney --codes 600519,300750,688981,601318,000001 --lookback-days 1200

注意：eastmoney 模式使用公开网页接口，仅用于内部研究；生产环境必须替换为授权数据源。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ashare.backtest import evaluate_walk_forward, run_walk_forward  # noqa: E402
from ashare.models import MomentumForecaster  # noqa: E402
from ashare.pipeline import _jsonable, model_feature_columns, prepare_panel  # noqa: E402
from ashare.synthetic import make_synthetic_panel  # noqa: E402
from ashare.utils import utc_now  # noqa: E402

from model_registry import register_model  # noqa: E402


def build_synthetic(args: argparse.Namespace):
    raw = make_synthetic_panel(n_stocks=args.n_stocks, n_days=args.n_days, seed=args.seed)
    panel = prepare_panel(raw)
    return panel, model_feature_columns(panel), "SYNTHETIC_DEMO", "ret_20_cs"


def build_eastmoney(args: argparse.Namespace):
    import pandas as pd

    from ashare.eastmoney import EastMoneyClient, infer_exchange_board
    from ashare.features import available_features, build_panel_features
    from ashare.labels import add_forward_labels

    codes = [c.strip().zfill(6) for c in (args.codes or "600519,300750,688981,601318,000001").split(",") if c.strip()]
    client = EastMoneyClient(min_interval=0.15, timeout=10.0, retries=2)
    end = datetime.now(timezone(timedelta(hours=8)))
    start = end - timedelta(days=args.lookback_days)
    frames = []
    for code in codes:
        df = client.fetch_daily(code, start=start.strftime("%Y%m%d"), end=end.strftime("%Y%m%d"), adjust="qfq")
        if df is None or len(df) < 80:
            continue
        d = df.copy()
        d["code"] = code
        d["board"] = infer_exchange_board(code)[1]
        d["is_st"] = False
        frames.append(d)
    if not frames:
        raise RuntimeError("no historical bars fetched; check network/codes or use --source synthetic")
    raw = pd.concat(frames, ignore_index=True)
    feat = add_forward_labels(build_panel_features(raw), horizons=(1,))
    return feat, available_features(feat), "EASTMONEY_PUBLIC", "ret_20"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["synthetic", "eastmoney"], default="synthetic")
    parser.add_argument("--n-stocks", type=int, default=120)
    parser.add_argument("--n-days", type=int, default=360)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--codes", default="")
    parser.add_argument("--lookback-days", type=int, default=1200)
    parser.add_argument("--train-window", type=int, default=252)
    parser.add_argument("--test-window", type=int, default=21)
    parser.add_argument("--min-train", type=int, default=252)
    parser.add_argument("--topk", type=int, default=30)
    args = parser.parse_args()

    if args.source == "synthetic":
        panel, cols, source, mom_feature = build_synthetic(args)
        note = "合成面板上的真实 walk-forward 评估；不代表真实 A 股或实盘收益。"
    else:
        panel, cols, source, mom_feature = build_eastmoney(args)
        note = "公开历史日线上的 walk-forward 评估；仅内部研究，不代表实盘收益，生产需授权数据。"

    out = {
        "generated_at": utc_now(),
        "data_source": source,
        "note": note,
        "n_stocks": int(panel["code"].nunique()),
        "n_days": int(panel["date"].nunique()),
        "n_features": len(cols),
        "models": {},
    }
    configs = [
        ("ridge", "ridge", "linear"),
        ("momentum", lambda: MomentumForecaster(feature=mom_feature), "baseline"),
    ]
    for name, model, model_type in configs:
        pred, _ = run_walk_forward(
            panel, cols, model=model, horizon=1, train_window=args.train_window,
            test_window=args.test_window, min_train=args.min_train, embargo=1,
            min_train_rows=100, verbose=False,
        )
        metrics = _jsonable(evaluate_walk_forward(pred, horizon=1, k=args.topk, cost_bps=10.0, long_short=False))
        out["models"][name] = metrics
        print(name, "IC", metrics["ic"]["mean_ic"], "RankIC", metrics["rank_ic"]["mean_ic"], "ann", metrics["backtest"]["annualized_return"])
    artifact = Path(__file__).resolve().parent / "artifacts" / "model_metrics.json"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, _, model_type in configs:
        m = out["models"][name]
        register_model({
            "modelId": f"{name}_{source.lower()}_v1",
            "displayName": "Ridge" if name == "ridge" else "Momentum",
            "version": "v1",
            "type": model_type,
            "status": "active" if (m.get("ic", {}).get("mean_ic") or 0) > 0 else "shadow",
            "data_source": source,
            "n_stocks": out["n_stocks"],
            "n_days": out["n_days"],
            "metrics": m,
            "artifact": str(artifact),
            "registered_at": utc_now(),
        })
    print("saved", artifact)
    print("registry updated")


if __name__ == "__main__":
    main()
