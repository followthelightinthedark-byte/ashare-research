"""手机端在线学习参考实现：带遗忘因子的 RLS 线性模型。

用途：在单机 Android App 中，用已到期的“预测时特征 + 实际收益”逐条更新线性模型；
树模型/深度模型不做在线增量更新，只消费离线训练后导出的权重/ONNX。
"""
from __future__ import annotations

from typing import Any

import numpy as np


class OnlineRidge:
    def __init__(
        self,
        n_features: int,
        *,
        alpha: float = 1.0,
        forgetting_factor: float = 1.0,
        error_clip: float = 0.2,
        fit_intercept: bool = True,
    ):
        if n_features <= 0:
            raise ValueError("n_features must be positive")
        if not (0.0 < forgetting_factor <= 1.0):
            raise ValueError("forgetting_factor must be in (0, 1]")
        self.n_features = int(n_features)
        self.alpha = float(alpha)
        self.forgetting_factor = float(forgetting_factor)
        self.error_clip = float(error_clip)
        self.fit_intercept = bool(fit_intercept)
        self.n_weights = self.n_features + (1 if self.fit_intercept else 0)
        self.weights = np.zeros(self.n_weights, dtype=float)
        self.covariance = np.eye(self.n_weights, dtype=float) / max(self.alpha, 1e-12)
        self.n_updates = 0

    def _augment(self, x: np.ndarray) -> np.ndarray:
        if not self.fit_intercept:
            return x
        return np.concatenate([x, np.ones(1, dtype=float)])

    def predict_one(self, x: np.ndarray | list[float]) -> float:
        xv = np.asarray(x, dtype=float).reshape(-1)
        if xv.shape[0] != self.n_features:
            raise ValueError(f"expected {self.n_features} features, got {xv.shape[0]}")
        return float(self._augment(xv) @ self.weights)

    def predict(self, X: np.ndarray) -> np.ndarray:
        Xa = np.asarray(X, dtype=float)
        if self.fit_intercept:
            Xa = np.hstack([Xa, np.ones((Xa.shape[0], 1), dtype=float)])
        return Xa @ self.weights

    def update(self, x: np.ndarray | list[float], y: float) -> "OnlineRidge":
        """单条在线更新；残差截断防止极端标签把权重拉爆。"""
        xv = np.asarray(x, dtype=float).reshape(-1)
        if xv.shape[0] != self.n_features:
            raise ValueError(f"expected {self.n_features} features, got {xv.shape[0]}")
        if not np.all(np.isfinite(xv)) or not np.isfinite(float(y)):
            return self
        xa = self._augment(xv)
        err = float(y) - float(xa @ self.weights)
        err = float(np.clip(err, -self.error_clip, self.error_clip))
        Px = self.covariance @ xa
        denom = 1.0 + float(xa @ Px)
        if denom <= 1e-12 or not np.isfinite(denom):
            return self
        gain = Px / denom
        self.weights = self.weights + gain * err
        self.covariance = (self.covariance - np.outer(gain, Px)) / self.forgetting_factor
        self.n_updates += 1
        return self

    def fit_stream(self, X: np.ndarray, y: np.ndarray) -> "OnlineRidge":
        for row, target in zip(np.asarray(X, dtype=float), np.asarray(y, dtype=float)):
            self.update(row, float(target))
        return self

    def state_dict(self) -> dict[str, Any]:
        return {
            "n_features": self.n_features,
            "alpha": self.alpha,
            "forgetting_factor": self.forgetting_factor,
            "error_clip": self.error_clip,
            "fit_intercept": self.fit_intercept,
            "weights": self.weights.tolist(),
            "covariance": self.covariance.tolist(),
            "n_updates": self.n_updates,
        }

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> "OnlineRidge":
        model = cls(
            int(state["n_features"]),
            alpha=float(state.get("alpha", 1.0)),
            forgetting_factor=float(state.get("forgetting_factor", 1.0)),
            error_clip=float(state.get("error_clip", 0.2)),
            fit_intercept=bool(state.get("fit_intercept", True)),
        )
        model.weights = np.asarray(state["weights"], dtype=float)
        model.covariance = np.asarray(state["covariance"], dtype=float)
        model.n_updates = int(state.get("n_updates", 0))
        return model
