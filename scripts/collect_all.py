"""全A采集流水线：universe -> daily（可断点续传）-> quality -> features panel。

示例：
    python scripts/collect_all.py --data-dir data --start 20160101 --adjust qfq
    python scripts/collect_all.py --data-dir data --limit 100          # 先小批量试跑
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ashare.pipeline import (  # noqa: E402
    build_live_panel,
    collect_daily,
    collect_universe,
    validate_live_store,
)
from ashare.utils import setup_logging  # noqa: E402


def main() -> None:
    setup_logging()
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default=str(ROOT / "data"))
    p.add_argument("--start", default="20160101")
    p.add_argument("--end", default="20500101")
    p.add_argument("--adjust", choices=["qfq", "hfq", "none"], default="qfq")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--min-interval", type=float, default=0.25)
    p.add_argument("--skip-download", action="store_true")
    p.add_argument("--skip-panel", action="store_true")
    args = p.parse_args()

    if not args.skip_download:
        uni = collect_universe(args.data_dir, include_bse=True)
        print(f"universe={len(uni)} boards={uni['board'].value_counts().to_dict()}")
        summary = collect_daily(
            args.data_dir, start=args.start, end=args.end, adjust=args.adjust,
            limit=args.limit, min_interval=args.min_interval, resume=True,
        )
        print("download:", summary)
    q = validate_live_store(args.data_dir)
    print("quality:", q)
    if not args.skip_panel:
        panel = build_live_panel(args.data_dir, save=True)
        print(f"panel: rows={len(panel)} codes={panel['code'].nunique()} dates={panel['date'].nunique()}")


if __name__ == "__main__":
    main()
