from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from ashare.evaluation import evaluate_deviation


class TestDeviationEvaluation(unittest.TestCase):
    def test_known_bias_and_metrics(self) -> None:
        rng = np.random.default_rng(0)
        rows = []
        for day in range(10):
            for j in range(30):
                pred = float(rng.normal(0, 0.01))
                actual = pred + 0.01 + float(rng.normal(0, 0.002))
                rows.append({
                    "date": f"2026-01-{day+1:02d}", "code": f"{j:06d}",
                    "score": float(j), "pred_ret": pred, "actual_ret": actual,
                    "pred_low": pred - 0.02, "pred_high": pred + 0.02,
                })
        res = evaluate_deviation(pd.DataFrame(rows), low_col="pred_low", high_col="pred_high", k=10)
        s = res["summary"]
        self.assertEqual(s["n"], 300)
        self.assertAlmostEqual(s["mean_bias"], 0.01, places=3)
        self.assertGreater(s["direction_accuracy"], 0.55)
        self.assertGreater(s["interval_coverage"], 0.95)
        self.assertEqual(len(res["by_score_bucket"]), 5)
        self.assertEqual(len(res["topk"]), 10)
        self.assertEqual(s["n_dates"], 10)

    def test_perfect_prediction(self) -> None:
        actual = np.linspace(-0.05, 0.05, 40)
        df = pd.DataFrame({
            "date": ["2026-01-02"] * 40,
            "code": [f"{i:06d}" for i in range(40)],
            "score": np.arange(40, dtype=float),
            "pred_ret": actual,
            "actual_ret": actual,
        })
        res = evaluate_deviation(df)
        s = res["summary"]
        self.assertAlmostEqual(s["mae"], 0.0, places=12)
        self.assertAlmostEqual(s["mean_bias"], 0.0, places=12)
        self.assertAlmostEqual(s["direction_accuracy"], 1.0)
        self.assertAlmostEqual(s["ic"]["mean_ic"], 1.0, places=9)
        self.assertAlmostEqual(s["rank_ic"]["mean_ic"], 1.0, places=9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
