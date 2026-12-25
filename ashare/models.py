"""预测模型：零依赖基线 + 可选 GBDT/集成。"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np
import pandas as pd

log = logging.getLogger("ashare.models")


class BaseForecaster:
    name = "base"

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "BaseForecaster":
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        raise NotImplementedError


class ZeroForecaster(BaseForecaster):
    """随机游走基线：预测收益为 0，横截面无区分度。"""

    name = "zero"

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.zeros(len(X), dtype=float)


class MomentumForecaster(BaseForecaster):
    """直接用 20 日动量作为打分（不训练）。"""

    name = "momentum"

    def __init__(self, feature: str = "ret_20", sign: float = 1.0):
        self.feature = feature
        self.sign = sign

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if self.feature not in X.columns:
            raise ValueError(f"feature {self.feature!r} not in X")
        return self.sign * X[self.feature].astype(float).fillna(0.0).to_numpy()


class RidgeForecaster(BaseForecaster):
    """带截距的岭回归；只用训练集统计量做缺失填补/标准化。"""

    name = "ridge"

    def __init__(self, alpha: float = 10.0, winsorize_y: float | None = 0.01):
        self.alpha = float(alpha)
        self.winsorize_y = winsorize_y
        self.coef_: np.ndarray | None = None
        self.intercept_: float = 0.0
        self.medians_: np.ndarray | None = None
        self.means_: np.ndarray | None = None
        self.stds_: np.ndarray | None = None
        self.feature_names_: list[str] = []

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "RidgeForecaster":
        self.feature_names_ = list(X.columns)
        Xa = X.astype(float).replace([np.inf, -np.inf], np.nan).to_numpy()
        ya = y.astype(float).to_numpy()
        self.medians_ = np.nanmedian(Xa, axis=0)
        self.medians_ = np.where(np.isfinite(self.medians_), self.medians_, 0.0)
        Xa = np.where(np.isfinite(Xa), Xa, self.medians_)
        self.means_ = Xa.mean(axis=0)
        self.stds_ = Xa.std(axis=0)
        self.stds_ = np.where(self.stds_ > 1e-12, self.stds_, 1.0)
        Xs = (Xa - self.means_) / self.stds_
        if self.winsorize_y is not None and len(ya) > 20:
            lo, hi = np.nanquantile(ya, [self.winsorize_y, 1.0 - self.winsorize_y])
            ya = np.clip(ya, lo, hi)
        self.intercept_ = float(np.mean(ya))
        yc = ya - self.intercept_
        n, p = Xs.shape
        if n >= p:
            gram = Xs.T @ Xs + self.alpha * np.eye(p)
            rhs = Xs.T @ yc
            self.coef_ = np.linalg.solve(gram, rhs)
        else:
            gram = Xs @ Xs.T + self.alpha * np.eye(n)
            dual = np.linalg.solve(gram, yc)
            self.coef_ = Xs.T @ dual
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if self.coef_ is None or self.medians_ is None or self.means_ is None or self.stds_ is None:
            raise RuntimeError("RidgeForecaster must be fitted first")
        Xa = X[self.feature_names_].astype(float).replace([np.inf, -np.inf], np.nan).to_numpy()
        Xa = np.where(np.isfinite(Xa), Xa, self.medians_)
        Xs = (Xa - self.means_) / self.stds_
        return self.intercept_ + Xs @ self.coef_


@dataclass
class GradientBoostForecaster(BaseForecaster):
    """GBDT 包装器；需要安装 lightgbm / xgboost / catboost / scikit-learn 之一。"""

    backend: str = "lightgbm"
    params: dict[str, Any] = field(default_factory=dict)
    model: Any = None

    @property
    def name(self) -> str:  # type: ignore[override]
        return self.backend

    def _build(self) -> Any:
        b = self.backend.lower()
        if b == "lightgbm":
            import lightgbm as lgb

            cfg = dict(
                n_estimators=300, learning_rate=0.03, num_leaves=31, max_depth=-1,
                subsample=0.8, colsample_bytree=0.8, reg_alpha=0.1, reg_lambda=1.0,
                n_jobs=-1, random_state=42, verbose=-1,
            )
            cfg.update(self.params)
            return lgb.LGBMRegressor(**cfg)
        if b == "xgboost":
            import xgboost as xgb

            cfg = dict(
                n_estimators=300, learning_rate=0.03, max_depth=5, subsample=0.8,
                colsample_bytree=0.8, reg_alpha=0.1, reg_lambda=1.0, n_jobs=-1,
                random_state=42, tree_method="hist",
            )
            cfg.update(self.params)
            return xgb.XGBRegressor(**cfg)
        if b == "catboost":
            from catboost import CatBoostRegressor

            cfg = dict(
                iterations=400, learning_rate=0.03, depth=6, l2_leaf_reg=3.0,
                random_seed=42, verbose=False, thread_count=-1, allow_writing_files=False,
            )
            cfg.update(self.params)
            return CatBoostRegressor(**cfg)
        if b in ("histgb", "hist_gradient_boosting", "sklearn"):
            from sklearn.ensemble import HistGradientBoostingRegressor

            cfg = dict(
                max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                l2_regularization=1.0, random_state=42,
            )
            cfg.update(self.params)
            return HistGradientBoostingRegressor(**cfg)
        raise ValueError(f"unknown GBDT backend: {self.backend}")

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "GradientBoostForecaster":
        self.model = self._build()
        self.model.fit(X.astype(float), y.astype(float))
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if self.model is None:
            raise RuntimeError("GradientBoostForecaster must be fitted first")
        return np.asarray(self.model.predict(X.astype(float)), dtype=float)


class EnsembleForecaster(BaseForecaster):
    """简单等权平均；可传入任意已配置的模型列表。"""

    name = "ensemble"

    def __init__(self, models: list[BaseForecaster]):
        if not models:
            raise ValueError("models must not be empty")
        self.models = models

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "EnsembleForecaster":
        for m in self.models:
            m.fit(X, y)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        preds = [m.predict(X) for m in self.models]
        return np.mean(np.vstack(preds), axis=0)


def make_model(name: str, **kwargs: Any) -> BaseForecaster:
    n = name.lower()
    if n in ("zero", "naive", "random_walk"):
        return ZeroForecaster()
    if n in ("momentum", "mom"):
        return MomentumForecaster(**kwargs)
    if n in ("ridge", "linear"):
        return RidgeForecaster(**kwargs)
    if n in ("lightgbm", "lgbm", "xgboost", "xgb", "catboost", "cat", "histgb"):
        backend = {"lgbm": "lightgbm", "xgb": "xgboost", "cat": "catboost"}.get(n, n)
        return GradientBoostForecaster(backend=backend, **kwargs)
    if n in ("ensemble", "stack"):
        return EnsembleForecaster(
            [RidgeForecaster(alpha=kwargs.get("alpha", 10.0)), GradientBoostForecaster("lightgbm")]
        )
    raise ValueError(f"unknown model: {name}")
