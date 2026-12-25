from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from live_provider import LiveEastMoneyProvider  # noqa: E402


class FakeClient:
    def fetch_stock_snapshots(self, codes):
        return pd.DataFrame(
            [
                {"code": "600519", "price": 1600.0, "pct_chg": 2.0, "amount": 4.0e9, "turnover": 0.5},
                {"code": "300750", "price": 270.0, "pct_chg": 1.0, "amount": 4.2e9, "turnover": 1.3},
            ]
        )

    def fetch_index_snapshot(self):
        return pd.DataFrame(
            [
                {"code": "000001", "name": "上证指数", "price_x100": 360000.0, "pct_chg_x100": 50.0, "amount": 6.0e11},
            ]
        )


class FailingClient:
    def fetch_stock_snapshots(self, codes):
        raise RuntimeError("network unavailable")

    def fetch_index_snapshot(self):
        raise RuntimeError("network unavailable")


class TestLiveProvider(unittest.TestCase):
    def test_live_snapshot_overrides_mock(self) -> None:
        p = LiveEastMoneyProvider(client=FakeClient(), refresh_seconds=100.0)
        snap = p.snapshot("600519")
        self.assertEqual(snap["source"], "EASTMONEY_LIVE")
        self.assertAlmostEqual(snap["price"], 1600.0)
        self.assertFalse(snap["stale"])
        ov = p.overview()
        self.assertEqual(ov["source"], "EASTMONEY_LIVE")
        self.assertAlmostEqual(ov["indices"][0]["price"], 3600.0)
        self.assertAlmostEqual(ov["indices"][0]["pctChg"], 0.5)

    def test_fallback_on_network_failure(self) -> None:
        p = LiveEastMoneyProvider(client=FailingClient(), refresh_seconds=100.0)
        snap = p.snapshot("600519")
        self.assertEqual(snap["source"], "EASTMONEY_LIVE")
        self.assertTrue(snap["stale"])
        self.assertAlmostEqual(snap["price"], 1520.0)  # 保留 mock 数据
        ov = p.overview()
        self.assertTrue(ov["stale"])
        self.assertEqual(len(ov["indices"]), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
