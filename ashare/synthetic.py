"""合成 A 股面板：用于无网络环境下验证特征、模型与回测流水线。

合成数据包含市场因子、规模/价值/质量暴露、20 日动量与 5 日反转、噪声与隔夜跳空，
仅用于测试代码正确性，不代表真实市场收益特征。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


BOARD_PREFIX = {
    "沪主板": "600",
    "科创板": "688",
    "深主板": "000",
    "创业板": "300",
    "北交所": "920",
}


def make_synthetic_panel(
    n_stocks: int = 240,
    n_days: int = 520,
    seed: int = 42,
    start: str = "2024-12-02",
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start=start, periods=n_days).strftime("%Y-%m-%d").tolist()

    board_names = list(BOARD_PREFIX)
    board_probs = [0.42, 0.14, 0.25, 0.15, 0.04]
    boards = rng.choice(board_names, size=n_stocks, p=board_probs)
    board_counter: dict[str, int] = {b: 0 for b in board_names}
    codes: list[str] = []
    for b in boards:
        idx = board_counter[b]
        board_counter[b] += 1
        codes.append(BOARD_PREFIX[b] + f"{idx:03d}")

    betas = rng.uniform(0.65, 1.45, size=n_stocks)
    size_z = rng.normal(0.0, 1.0, size=n_stocks)
    value_z = rng.normal(0.0, 1.0, size=n_stocks)
    quality_z = rng.normal(0.0, 1.0, size=n_stocks)
    shares = np.exp(rng.normal(np.log(5e8), 0.8, size=n_stocks))
    pe = np.exp(rng.normal(np.log(25.0), 0.55, size=n_stocks))
    pb = np.exp(rng.normal(np.log(2.2), 0.5, size=n_stocks))
    loss_mask = rng.random(n_stocks) < 0.08
    pe[loss_mask] = -pe[loss_mask]

    market_ret = rng.normal(0.00005, 0.0105, size=n_days)
    all_rows: list[pd.DataFrame] = []

    for i in range(n_stocks):
        r = np.zeros(n_days, dtype=float)
        for t in range(n_days):
            mom = r[max(0, t - 20) : t].sum()
            rev = r[max(0, t - 5) : t].sum()
            drift = 0.00003 + 0.00008 * value_z[i] + 0.00006 * quality_z[i] - 0.00003 * size_z[i]
            signal = 0.0018 * np.tanh(mom * 10.0) - 0.0008 * np.tanh(rev * 15.0)
            r[t] = drift + betas[i] * market_ret[t] + signal + rng.normal(0.0, 0.0200)

        prev_close = float(rng.uniform(6.0, 80.0))
        rows = []
        for t in range(n_days):
            gap = 0.15 * r[t] + rng.normal(0.0, 0.0025)
            open_ = max(0.02, prev_close * (1.0 + gap))
            close = max(0.02, prev_close * (1.0 + r[t]))
            high = max(open_, close) * (1.0 + abs(rng.normal(0.0, 0.0035)))
            low = min(open_, close) * (1.0 - abs(rng.normal(0.0, 0.0035)))
            low = max(0.01, low)
            base_turnover = float(np.exp(rng.normal(0.0, 0.55)))
            turnover = max(0.01, base_turnover * (1.0 + 5.0 * abs(r[t])))
            volume = shares[i] * turnover / 100.0
            amount = volume * close
            rows.append(
                {
                    "date": dates[t],
                    "code": codes[i],
                    "open": round(open_, 4),
                    "high": round(high, 4),
                    "low": round(low, 4),
                    "close": round(close, 4),
                    "volume": round(volume, 2),
                    "amount": round(amount, 2),
                    "turnover": round(turnover, 4),
                    "pct_chg": round(r[t] * 100.0, 4),
                    "board": str(boards[i]),
                    "is_st": False,
                    "pe_dynamic": float(pe[i]),
                    "pb": float(pb[i]),
                    "total_mcap": round(close * shares[i], 2),
                    "float_mcap": round(close * shares[i] * 0.75, 2),
                }
            )
            prev_close = close
        all_rows.append(pd.DataFrame(rows))

    out = pd.concat(all_rows, ignore_index=True)
    out = out.sort_values(["date", "code"]).reset_index(drop=True)
    return out
