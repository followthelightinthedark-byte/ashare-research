from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from market_data import STOCKS  # noqa: E402
from quant_provider import QuantMarketProvider  # noqa: E402


class FakeQuantClient:
    def fetch_stock_snapshots(self, codes):
        return pd.DataFrame(
            [{"code": s["code"], "price": s["price"], "pct_chg": s["pct"], "amount": s["amount"], "turnover": s["turnover"]} for s in STOCKS]
        )

    def fetch_index_snapshot(self):
        return pd.DataFrame([{"code": "000001", "name": "上证指数", "price_x100": 355774.0, "pct_chg_x100": -72.0, "amount": 5.5e11}])

    def fetch_daily(self, code, start="", end="", adjust="qfq"):
        dates = pd.bdate_range(end="2026-12-25", periods=300).strftime("%Y-%m-%d")
        rng = np.random.default_rng(int(code[-3:]) + 7)
        ret = rng.normal(0.0002, 0.015, len(dates))
        close = 20.0 * np.exp(np.cumsum(ret))
        open_ = close * (1 + rng.normal(0.0, 0.003, len(dates)))
        high = np.maximum(open_, close) * 1.004
        low = np.minimum(open_, close) * 0.996
        volume = rng.uniform(1e6, 5e6, len(dates))
        return pd.DataFrame(
            {
                "date": dates, "open": open_, "high": high, "low": low, "close": close,
                "volume": volume, "amount": volume * close, "turnover": rng.uniform(0.2, 3.0, len(dates)),
                "pct_chg": np.r_[0.0, np.diff(close) / close[:-1] * 100],
            }
        )


class TestQuantProvider(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.provider = QuantMarketProvider(client=FakeQuantClient(), force_trading=True, refresh_seconds=100.0)

    def test_runtime_trained(self) -> None:
        self.assertIsNotNone(self.provider.runtime)
        info = self.provider.models()["runtime"]
        self.assertTrue(info["trained"])
        self.assertEqual(info["runtime"], "quant_ridge_momentum")
        self.assertGreaterEqual(info["n_stocks"], 5)

    def test_prediction_uses_real_features(self) -> None:
        p = self.provider.prediction("600519", "1d")
        self.assertEqual(p["modelVersion"], "quant_ridge_momentum_v1")
        self.assertTrue(any(v["displayName"] == "Ridge" for v in p["modelVotes"]))
        self.assertTrue(p["drivers"])
        self.assertGreaterEqual(p["score"], 1)
        self.assertLessEqual(p["score"], 99)

    def test_rankings_sorted(self) -> None:
        r = self.provider.rankings("1d", limit=5)
        self.assertEqual(r["modelVersion"], "quant_ridge_momentum_v1")
        scores = [x["score"] for x in r["items"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertLessEqual(len(r["items"]), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
