from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from ashare.eastmoney import EastMoneyClient, code_to_secid, normalize_universe
from ashare.features import build_symbol_features
from ashare.labels import add_forward_labels, purged_walk_forward_splits
from ashare.metrics import daily_ic, ic_summary, topk_backtest
from ashare.models import RidgeForecaster
from ashare.pipeline import prepare_panel, run_demo
from ashare.quality import validate_daily
from ashare.storage import DataStore
from ashare.synthetic import make_synthetic_panel


class TestFeaturesLabels(unittest.TestCase):
    def setUp(self) -> None:
        self.panel = make_synthetic_panel(n_stocks=8, n_days=150, seed=7)
        self.one = self.panel[self.panel["code"] == self.panel["code"].iloc[0]].copy()

    def test_label_matches_open_to_open(self) -> None:
        d = add_forward_labels(self.one, horizons=(1, 5))
        d = d.sort_values("date").reset_index(drop=True)
        for t in range(10, len(d) - 8):
            expected1 = d.loc[t + 2, "open"] / d.loc[t + 1, "open"] - 1.0
            expected5 = d.loc[t + 6, "open"] / d.loc[t + 1, "open"] - 1.0
            self.assertAlmostEqual(d.loc[t, "fwd_ret_1"], expected1, places=10)
            self.assertAlmostEqual(d.loc[t, "fwd_ret_5"], expected5, places=10)

    def test_features_do_not_use_future(self) -> None:
        full = build_symbol_features(self.one)
        cut = 100
        mutated = self.one.copy()
        mutated.loc[mutated.index[cut + 1 :], ["open", "high", "low", "close"]] *= 5.0
        mutated.loc[mutated.index[cut + 1 :], "volume"] *= 9.0
        partial = build_symbol_features(mutated)
        cols = ["ret_20", "vol_20", "rsi_14", "macd_hist", "boll_z_20", "amihud_20", "turnover_ratio"]
        pd.testing.assert_frame_equal(
            full.loc[:cut, cols].reset_index(drop=True),
            partial.loc[:cut, cols].reset_index(drop=True),
            check_exact=False,
            atol=1e-12,
        )

    def test_walk_forward_purge(self) -> None:
        dates = [f"2025-01-{i:02d}" for i in range(1, 31)]
        for embargo in (1, 5):
            splits = list(purged_walk_forward_splits(dates, train_window=10, test_window=3, min_train=10, embargo=embargo))
            self.assertTrue(splits)
            for s in splits:
                gap = dates.index(s.test_dates[0]) - dates.index(s.train_dates[-1])
                self.assertGreaterEqual(gap, embargo)


class TestModelsMetrics(unittest.TestCase):
    def test_ridge_recovers_linear(self) -> None:
        rng = np.random.default_rng(0)
        X = pd.DataFrame(rng.normal(size=(1000, 3)), columns=["a", "b", "c"])
        y = pd.Series(1.5 + 2.0 * X["a"] - 0.7 * X["b"] + 0.3 * X["c"])
        m = RidgeForecaster(alpha=1e-8, winsorize_y=None).fit(X, y)
        pred = m.predict(X)
        self.assertLess(float(np.mean(np.abs(pred - y))), 1e-6)

    def test_ic_perfect_and_topk_cost(self) -> None:
        rows = []
        for day in range(20):
            for j in range(30):
                rows.append({"date": f"2025-01-{day+1:02d}", "code": f"{j:06d}", "score": float(j), "fwd_ret_1": 0.001 * j})
        pred = pd.DataFrame(rows)
        ic = daily_ic(pred, method="pearson")
        self.assertAlmostEqual(float(ic.mean()), 1.0, places=9)
        ric = daily_ic(pred, method="spearman")
        self.assertAlmostEqual(float(ric.mean()), 1.0, places=9)
        self.assertGreater(ic_summary(ic)["mean_ic"], 0.99)
        curve0, s0 = topk_backtest(pred, k=10, cost_bps=0.0)
        curve1, s1 = topk_backtest(pred, k=10, cost_bps=50.0)
        self.assertGreater(s0["total_return"], s1["total_return"])
        self.assertGreater(curve1["cost"].sum(), 0.0)
        self.assertAlmostEqual(s0["total_return"], (1.0 + 0.001 * 24.5) ** 20 - 1.0, places=8)

    def test_quality_detects_bad_rows(self) -> None:
        df = pd.DataFrame(
            {
                "date": ["2025-01-02", "2025-01-02", "2025-01-03"],
                "open": [10.0, 10.0, 10.0], "high": [9.0, 11.0, 9.0],
                "low": [9.5, 9.5, 9.5], "close": [10.5, 10.5, 10.5],
                "volume": [100, 100, -1], "amount": [1000, 1000, 0],
            }
        )
        report = validate_daily(df, code="000001")
        types = set(report.issues["type"])
        self.assertIn("duplicate_date", types)
        self.assertIn("ohlc_inconsistent", types)
        self.assertIn("negative_volume_amount", types)


class TestEndToEnd(unittest.TestCase):
    def test_small_demo(self) -> None:
        tmp = Path("outputs") / "test_demo_tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            res = run_demo(str(tmp), n_stocks=40, n_days=310, seed=3, models=("zero", "momentum", "ridge"), k=10)
            self.assertIn("ridge", res["models"])
            self.assertIn("mean_ic", res["models"]["ridge"]["ic"])
            self.assertTrue((tmp / "demo_report.md").exists())
            self.assertTrue((tmp / "demo_predictions_ridge.csv.gz").exists())
            self.assertTrue(np.isfinite(res["models"]["ridge"]["ic"]["mean_ic"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestEastMoneyParsing(unittest.TestCase):
    def test_code_to_secid(self) -> None:
        self.assertEqual(code_to_secid("600000"), "1.600000")
        self.assertEqual(code_to_secid("688001"), "1.688001")
        self.assertEqual(code_to_secid("000001"), "0.000001")
        self.assertEqual(code_to_secid("300001"), "0.300001")
        self.assertEqual(code_to_secid("920001"), "0.920001")
        self.assertEqual(code_to_secid("830001"), "0.830001")

    def test_normalize_universe(self) -> None:
        raw = pd.DataFrame(
            [
                {"f12": "600000", "f14": "浦发银行", "f2": 10.5, "f3": "-", "f20": 300000000000},
                {"f12": "920001", "f14": "北交所样本", "f2": 8.0, "f3": 2.5, "f20": 1000000000},
                {"f12": "300001", "f14": "*ST样本", "f2": 5.0, "f3": 1.2, "f20": 5000000000},
            ]
        )
        out = normalize_universe(raw)
        self.assertEqual(out.loc[0, "board"], "沪主板")
        self.assertEqual(out.loc[1, "board"], "北交所")
        self.assertEqual(out.loc[1, "exchange"], "BJ")
        self.assertEqual(out.loc[2, "board"], "创业板")
        self.assertTrue(bool(out.loc[2, "is_st"]))
        self.assertTrue(pd.isna(out.loc[0, "pct_chg"]))

    def test_fetch_universe_and_daily_with_fake_transport(self) -> None:
        class FakeClient(EastMoneyClient):
            def __init__(self) -> None:
                super().__init__(min_interval=0.0)

            def _get_json(self, url: str, params: dict) -> dict:
                if "clist" in url:
                    page = int(params["pn"])
                    rows = [
                        {"f12": "600000", "f14": "浦发银行", "f2": 10.5, "f3": 1.0, "f20": 3e11},
                        {"f12": "920001", "f14": "北交所样本", "f2": 8.0, "f3": -2.0, "f20": 1e9},
                    ]
                    return {"rc": 0, "data": {"total": 2, "diff": [rows[page - 1]]}}
                if "kline" in url:
                    return {
                        "rc": 0,
                        "data": {
                            "klines": [
                                "2025-01-02,10.00,10.50,10.80,9.90,10000,105000,9.0,5.0,0.50,1.2",
                                "2025-01-03,10.50,10.60,10.90,10.20,12000,127200,6.7,0.95,0.10,1.4",
                            ]
                        },
                    }
                if "ulist" in url:
                    return {
                        "rc": 0,
                        "data": {
                            "diff": [
                                {"f12": "600519", "f14": "贵州茅台", "f2": 1600.0, "f3": 2.0, "f6": 4.0e9, "f8": 0.5}
                            ]
                        },
                    }
                raise AssertionError(url)

        c = FakeClient()
        uni = c.fetch_universe(page_size=1)
        self.assertEqual(len(uni), 2)
        self.assertEqual(set(uni["board"]), {"沪主板", "北交所"})
        daily = c.fetch_daily("600000", start="20250101", end="20250110")
        self.assertEqual(len(daily), 2)
        self.assertAlmostEqual(daily.loc[0, "close"], 10.5)
        self.assertEqual(daily.loc[1, "code"], "600000")
        snap = c.fetch_stock_snapshots(["600519"])
        self.assertEqual(snap.loc[0, "code"], "600519")
        self.assertAlmostEqual(snap.loc[0, "price"], 1600.0)
        self.assertAlmostEqual(snap.loc[0, "amount"], 4.0e9)


class TestStorage(unittest.TestCase):
    def test_store_roundtrip(self) -> None:
        root = Path("outputs") / "test_store_tmp"
        shutil.rmtree(root, ignore_errors=True)
        try:
            store = DataStore(root)
            uni = normalize_universe(pd.DataFrame([{"f12": "600000", "f14": "浦发银行", "f2": 10.5}]))
            store.save_universe(uni, "2026-12-25")
            self.assertEqual(len(store.load_universe()), 1)
            df1 = pd.DataFrame({"date": ["2025-01-02"], "code": ["600000"], "close": [10.0]})
            df2 = pd.DataFrame({"date": ["2025-01-02", "2025-01-03"], "code": ["600000", "600000"], "close": [10.1, 10.2]})
            store.upsert_daily("600000", df1)
            store.upsert_daily("600000", df2)
            loaded = store.load_daily("600000")
            self.assertEqual(len(loaded), 2)
            self.assertAlmostEqual(loaded.iloc[0]["close"], 10.1)  # 同日保留最新
            panel = pd.DataFrame({"date": ["2025-01-02", "2026-01-02"], "code": ["600000", "600000"], "x": [1, 2]})
            paths = store.save_panel(panel, name="features")
            self.assertEqual(len(paths), 2)
            back = store.load_panel("features")
            self.assertEqual(len(back), 2)
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
