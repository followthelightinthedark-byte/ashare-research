from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from .backtest import evaluate_walk_forward, run_walk_forward
from .config import DEFAULT_END, DEFAULT_START, Paths
from .eastmoney import EastMoneyClient
from .pipeline import (
    build_live_panel,
    collect_daily,
    collect_universe,
    model_feature_columns,
    run_demo,
    validate_live_store,
)
from .utils import setup_logging, write_json

log = logging.getLogger("ashare.cli")


def _parse_codes(value: str | None) -> list[str] | None:
    if not value:
        return None
    codes = []
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        if Path(part).exists():
            codes.extend([x.strip().zfill(6) for x in Path(part).read_text(encoding="utf-8").splitlines() if x.strip()])
        else:
            codes.append(part.zfill(6))
    return codes


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ashare", description="A股全市场数据采集与预测研究工具")
    p.add_argument("--data-dir", default=str(Paths().data_dir), help="数据根目录（默认 ./data）")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("universe", help="抓取全A证券主数据/快照")
    s.add_argument("--no-bse", action="store_true", help="排除北交所")
    s.add_argument("--counts", action="store_true", help="同时打印各板块数量")

    s = sub.add_parser("download", help="下载全A/指定代码日线（可断点续传）")
    s.add_argument("--codes", help="逗号分隔代码或代码文件")
    s.add_argument("--start", default=DEFAULT_START)
    s.add_argument("--end", default=DEFAULT_END)
    s.add_argument("--adjust", choices=["qfq", "hfq", "none"], default="qfq")
    s.add_argument("--limit", type=int, default=None)
    s.add_argument("--min-interval", type=float, default=0.25)
    s.add_argument("--no-resume", action="store_true")

    s = sub.add_parser("panel", help="由 raw/daily 构建特征面板")
    s.add_argument("--codes", help="逗号分隔代码或代码文件（默认全部已下载）")
    s.add_argument("--start", default=None)
    s.add_argument("--end", default=None)

    s = sub.add_parser("validate", help="检查已下载日线数据质量")
    s.add_argument("--sample", type=int, default=None)

    s = sub.add_parser("demo", help="合成数据端到端验证（无需联网）")
    s.add_argument("--out", default=str(Paths().output_dir))
    s.add_argument("--n-stocks", type=int, default=240)
    s.add_argument("--n-days", type=int, default=520)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--models", default="zero,momentum,ridge")
    s.add_argument("--k", type=int, default=30)
    s.add_argument("--cost-bps", type=float, default=10.0)
    s.add_argument("--long-short", action="store_true")

    s = sub.add_parser("train", help="在已构建特征面板上运行 walk-forward 并评估")
    s.add_argument("--model", default="ridge")
    s.add_argument("--horizon", type=int, default=1, choices=[1, 5])
    s.add_argument("--train-window", type=int, default=252)
    s.add_argument("--test-window", type=int, default=21)
    s.add_argument("--expanding", action="store_true")
    s.add_argument("--k", type=int, default=50)
    s.add_argument("--cost-bps", type=float, default=10.0)
    s.add_argument("--long-short", action="store_true")
    s.add_argument("--out", default=None)

    s = sub.add_parser("snapshot", help="打印指数快照与板块数量（需联网）")
    return p


def main(argv: list[str] | None = None) -> None:
    setup_logging()
    args = build_parser().parse_args(argv)
    data_dir = Path(args.data_dir)
    if args.command == "universe":
        client = EastMoneyClient()
        df = collect_universe(data_dir, include_bse=not args.no_bse, client=client)
        print(f"已保存全A快照：{len(df)} 只；板块分布：{df['board'].value_counts().to_dict()}")
        if args.counts:
            print("接口计数：", client.fetch_board_counts(include_bse=not args.no_bse))
    elif args.command == "download":
        codes = _parse_codes(args.codes)
        summary = collect_daily(
            data_dir, codes=codes, start=args.start, end=args.end, adjust=args.adjust,
            limit=args.limit, min_interval=args.min_interval, resume=not args.no_resume,
        )
        print(summary)
    elif args.command == "panel":
        codes = _parse_codes(args.codes)
        panel = build_live_panel(data_dir, codes=codes, start=args.start, end=args.end, save=True)
        print(f"特征面板：{len(panel)} 行，{panel['code'].nunique()} 只，{panel['date'].nunique()} 个交易日")
        print("可用特征：", model_feature_columns(panel))
    elif args.command == "validate":
        print(validate_live_store(data_dir, sample=args.sample))
    elif args.command == "demo":
        result = run_demo(
            args.out, n_stocks=args.n_stocks, n_days=args.n_days, seed=args.seed,
            models=tuple(x.strip() for x in args.models.split(",") if x.strip()),
            k=args.k, cost_bps=args.cost_bps, long_short=args.long_short,
        )
        print(f"demo 完成：{args.out}/demo_report.md")
    elif args.command == "train":
        from .storage import DataStore

        store = DataStore(data_dir)
        panel = store.load_panel("features")
        feature_cols = model_feature_columns(panel)
        pred, folds = run_walk_forward(
            panel, feature_cols, model=args.model, horizon=args.horizon,
            train_window=args.train_window, test_window=args.test_window,
            expanding=args.expanding,
        )
        metrics = evaluate_walk_forward(pred, horizon=args.horizon, k=args.k, cost_bps=args.cost_bps, long_short=args.long_short)
        out_dir = Path(args.out) if args.out else (data_dir.parent / "outputs")
        out_dir.mkdir(parents=True, exist_ok=True)
        pred.to_csv(out_dir / f"live_predictions_{args.model}_h{args.horizon}.csv.gz", index=False, compression="gzip")
        folds.to_csv(out_dir / f"live_folds_{args.model}_h{args.horizon}.csv", index=False)
        write_json(out_dir / f"live_metrics_{args.model}_h{args.horizon}.json", metrics)
        print(f"walk-forward 完成：{out_dir}")
    elif args.command == "snapshot":
        client = EastMoneyClient()
        print(client.fetch_board_counts())
        print(client.fetch_index_snapshot().to_string(index=False))


if __name__ == "__main__":
    main()
