"""一键运行合成数据端到端验证。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ashare.pipeline import run_demo  # noqa: E402


if __name__ == "__main__":
    run_demo(ROOT / "outputs", n_stocks=240, n_days=520, seed=42, models=("zero", "momentum", "ridge"), k=30, cost_bps=10.0)
    print("demo 完成：outputs/demo_report.md")
