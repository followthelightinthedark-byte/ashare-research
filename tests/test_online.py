from __future__ import annotations

import unittest

import numpy as np

from ashare.online import OnlineRidge


class TestOnlineRidge(unittest.TestCase):
    def test_rls_learns_linear_function(self) -> None:
        rng = np.random.default_rng(42)
        X = rng.normal(size=(400, 3))
        true_w = np.array([1.5, -0.8, 0.4])
        y = X @ true_w + 0.2
        model = OnlineRidge(3, alpha=0.1, forgetting_factor=1.0, error_clip=1.0)
        model.fit_stream(X, y)
        pred = model.predict(X)
        mse = float(np.mean((pred - y) ** 2))
        self.assertLess(mse, 0.01)
        self.assertLess(float(np.max(np.abs(model.weights[:3] - true_w))), 0.15)
        self.assertLess(abs(float(model.weights[3]) - 0.2), 0.15)
        self.assertEqual(model.n_updates, 400)

    def test_state_roundtrip_and_forgetting(self) -> None:
        rng = np.random.default_rng(0)
        X = rng.normal(size=(100, 2))
        y = X @ np.array([1.0, -0.5])
        model = OnlineRidge(2, alpha=0.5, forgetting_factor=0.98, error_clip=0.2)
        model.fit_stream(X, y)
        clone = OnlineRidge.from_state(model.state_dict())
        np.testing.assert_allclose(model.weights, clone.weights)
        np.testing.assert_allclose(model.covariance, clone.covariance)
        self.assertAlmostEqual(model.predict_one([1.0, 2.0]), clone.predict_one([1.0, 2.0]))
        self.assertEqual(clone.forgetting_factor, 0.98)
        # 极端标签被 error_clip 截断，权重保持有限
        model.update([1.0, 1.0], 1e9)
        self.assertTrue(np.all(np.isfinite(model.weights)))

    def test_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            OnlineRidge(0)
        with self.assertRaises(ValueError):
            OnlineRidge(2, forgetting_factor=0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
