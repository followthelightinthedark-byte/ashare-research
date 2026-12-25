"""真实特征 + Ridge/动量（可选 LightGBM）的演示推理提供器。

训练数据来自数据提供器的历史日线（EastMoneyClient.fetch_daily 或测试用 FakeClient）；
网络不可用/历史不足时自动退回 LiveEastMoneyProvider/MockMarketProvider 的演示分数。
这不是生产模型：没有做完整 walk-forward 选参、PIT 财务、组合优化与容量约束。
"""
from __future__ import annotations

import logging
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ashare.features import add_market_features, available_features, build_symbol_features  # noqa: E402
from ashare.backtest import evaluate_walk_forward, run_walk_forward  # noqa: E402
from ashare.labels import add_forward_labels  # noqa: E402
from ashare.models import GradientBoostForecaster, RidgeForecaster  # noqa: E402
from ashare.pipeline import _jsonable  # noqa: E402

from live_provider import LiveEastMoneyProvider  # noqa: E402
from market_data import CN_TZ, horizon_multiplier  # noqa: E402

log = logging.getLogger("alphalens.quant")


def _zscore(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    std = float(np.nanstd(values))
    if not np.isfinite(std) or std < 1e-12:
        return np.zeros_like(values)
    out = (values - float(np.nanmean(values))) / std
    return np.nan_to_num(out, nan=0.0)


def _to_score(z: np.ndarray) -> np.ndarray:
    return np.clip(50.0 + 15.0 * z, 1.0, 99.0)


class QuantModelRuntime:
    def __init__(self, client: Any, stocks: list[dict[str, Any]], lookback_days: int = 900):
        self.client = client
        self.stocks = stocks
        self.lookback_days = lookback_days
        self.model: RidgeForecaster | None = None
        self.gbdt: GradientBoostForecaster | None = None
        self.feature_cols: list[str] = []
        self.predictions: dict[str, dict[str, Any]] = {}
        self.n_rows = 0
        self.trained = False
        self.validation: dict[str, Any] = {}

    def train(self) -> bool:
        end = pd.Timestamp.now(tz=CN_TZ)
        start = (end - timedelta(days=self.lookback_days)).strftime("%Y%m%d")
        end_str = end.strftime("%Y%m%d")
        frames: list[pd.DataFrame] = []
        board_map = {s["code"]: s["board"] for s in self.stocks}
        for s in self.stocks:
            code = s["code"]
            try:
                df = self.client.fetch_daily(code, start=start, end=end_str, adjust="qfq")
            except Exception as exc:  # noqa: BLE001
                log.warning("history fetch failed %s: %s", code, exc)
                continue
            if df is None or len(df) < 80:
                continue
            d = df.copy()
            d["code"] = code
            d["board"] = board_map.get(code, "沪主板")
            d["is_st"] = False
            for col in ("open", "high", "low", "close", "volume", "amount", "turnover", "pct_chg"):
                if col in d.columns:
                    d[col] = pd.to_numeric(d[col], errors="coerce")
            if "turnover" not in d.columns:
                d["turnover"] = np.nan
            if "amount" not in d.columns:
                d["amount"] = np.nan
            frames.append(d[["code", "date", "open", "high", "low", "close", "volume", "amount", "turnover", "pct_chg", "board", "is_st"]])
        if not frames:
            log.warning("no history available for quant runtime")
            return False
        panel = pd.concat(frames, ignore_index=True)
        panel["date"] = pd.to_datetime(panel["date"], errors="coerce")
        panel = panel.dropna(subset=["date", "open", "high", "low", "close"]).sort_values(["code", "date"])
        parts = [build_symbol_features(g) for _, g in panel.groupby("code", sort=False)]
        feat = add_market_features(pd.concat(parts, ignore_index=True))
        feat = add_forward_labels(feat, horizons=(1,))
        cols = available_features(feat)
        if len(feat) < 200 or not cols:
            log.warning("insufficient feature rows for quant runtime: %d", len(feat))
            return False
        train = feat.dropna(subset=["fwd_ret_1"])
        if len(train) < 150:
            return False
        X = train[cols].replace([np.inf, -np.inf], np.nan)
        y = train["fwd_ret_1"].astype(float)
        self.model = RidgeForecaster(alpha=10.0).fit(X, y)
        self.feature_cols = cols
        self.n_rows = len(train)
        # 在历史面板上做小规模 walk-forward，作为模型中心/上线门禁的验证依据
        try:
            pred, _ = run_walk_forward(
                feat, cols, model="ridge", horizon=1,
                train_window=120, test_window=20, min_train=120, embargo=1,
                min_train_rows=100, verbose=False,
            )
            k = max(1, min(3, len(self.stocks) // 2))
            self.validation = _jsonable(evaluate_walk_forward(pred, horizon=1, k=k, cost_bps=10.0, long_short=False))
        except Exception as exc:  # noqa: BLE001
            log.warning("quant walk-forward validation skipped: %s", exc)
            self.validation = {}
        # 可选 LightGBM；未安装时自动只用 Ridge/动量
        try:
            self.gbdt = GradientBoostForecaster("lightgbm").fit(X, y)
        except Exception as exc:  # noqa: BLE001
            self.gbdt = None
            log.info("LightGBM unavailable, using Ridge/momentum only: %s", exc)
        latest = feat.sort_values("date").groupby("code").tail(1).set_index("code")
        latest = latest.loc[[s["code"] for s in self.stocks if s["code"] in latest.index]]
        if latest.empty:
            return False
        X_latest = latest[cols].replace([np.inf, -np.inf], np.nan)
        ridge_pred = np.asarray(self.model.predict(X_latest), dtype=float)
        ridge_score = _to_score(_zscore(ridge_pred))
        mom = latest["ret_20"].astype(float).fillna(0.0).to_numpy() if "ret_20" in latest.columns else np.zeros(len(latest))
        mom_score = _to_score(_zscore(mom))
        gbdt_score = None
        if self.gbdt is not None:
            try:
                gbdt_score = _to_score(_zscore(np.asarray(self.gbdt.predict(X_latest), dtype=float)))
            except Exception:  # noqa: BLE001
                gbdt_score = None
        resid_std = float(np.nanstd(y.to_numpy() - self.model.predict(X)))
        coef = self.model.coef_ if self.model.coef_ is not None else np.zeros(len(cols))
        means = self.model.means_ if self.model.means_ is not None else np.zeros(len(cols))
        stds = self.model.stds_ if self.model.stds_ is not None else np.ones(len(cols))
        for idx, (code, row) in enumerate(latest.iterrows()):
            raw = row[cols].astype(float).to_numpy()
            med = self.model.medians_ if self.model.medians_ is not None else np.zeros(len(cols))
            raw = np.where(np.isfinite(raw), raw, med)
            contrib = coef * (raw - means) / np.where(stds > 1e-12, stds, 1.0)
            order = np.argsort(np.abs(contrib))[::-1][:6]
            drivers = [
                {
                    "factor": cols[j],
                    "label": cols[j],
                    "contribution": round(float(contrib[j]), 4),
                    "direction": "positive" if contrib[j] >= 0 else "negative",
                    "category": "factor",
                }
                for j in order
            ]
            votes = [
                {"modelId": "ridge_v1", "displayName": "Ridge", "score": float(ridge_score[idx]), "weight": 0.6 if gbdt_score is not None else 0.7, "status": "active", "latencyMs": 22},
                {"modelId": "momentum_v1", "displayName": "Momentum", "score": float(mom_score[idx]), "weight": 0.2 if gbdt_score is not None else 0.3, "status": "active", "latencyMs": 4},
            ]
            if gbdt_score is not None:
                votes.append({"modelId": "lgbm_v1", "displayName": "LightGBM", "score": float(gbdt_score[idx]), "weight": 0.2, "status": "active", "latencyMs": 90})
            vote_scores = np.asarray([v["score"] for v in votes], dtype=float)
            agreement = float(np.clip(1.0 - np.std(vote_scores) / 25.0, 0.0, 1.0))
            score = float(np.clip(
                0.6 * ridge_score[idx] + 0.2 * mom_score[idx] + 0.2 * gbdt_score[idx]
                if gbdt_score is not None else 0.7 * ridge_score[idx] + 0.3 * mom_score[idx],
                1.0, 99.0,
            ))
            confidence = float(np.clip(45.0 + abs(score - 50.0) * 0.9 + agreement * 18.0, 45.0, 90.0))
            point = float(np.clip(ridge_pred[idx], -0.15, 0.15))
            band = max(0.005, min(0.15, resid_std * 1.28))
            self.predictions[str(code)] = {
                "score": score,
                "confidence": confidence,
                "expected": {"point": point, "low": point - band, "high": point + band},
                "drivers": drivers,
                "votes": votes,
                "agreement": agreement,
            }
        self.trained = bool(self.predictions)
        return self.trained

    def info(self) -> dict[str, Any]:
        return {
            "runtime": "quant_ridge_momentum" if self.trained else "fallback_mock",
            "trained": self.trained,
            "n_stocks": len(self.predictions),
            "n_rows": self.n_rows,
            "n_features": len(self.feature_cols),
            "lightgbm": self.gbdt is not None,
            "validation": self.validation,
        }


class QuantMarketProvider(LiveEastMoneyProvider):
    def __init__(self, client: Any | None = None, force_trading: bool = True, refresh_seconds: float = 5.0, state_db: str | None = None):
        super().__init__(client=client, force_trading=force_trading, refresh_seconds=refresh_seconds, state_db=state_db)
        self.runtime: QuantModelRuntime | None = None
        try:
            runtime = QuantModelRuntime(self._client, self._stocks)
            if runtime.train():
                self.runtime = runtime
                log.info("quant runtime trained: %s", runtime.info())
            else:
                log.warning("quant runtime fallback to demo predictions")
        except Exception as exc:  # noqa: BLE001
            log.warning("quant runtime init failed, fallback: %s", exc)

    def prediction(self, code: str, horizon: str = "1d") -> dict[str, Any] | None:
        base = super().prediction(code, horizon)
        if base is None or self.runtime is None or code not in self.runtime.predictions:
            return base
        rp = self.runtime.predictions[code]
        _, mult = horizon_multiplier(horizon)
        point = rp["expected"]["point"] * mult
        base["score"] = max(1, min(99, round(rp["score"] - (0 if horizon == "1d" else 2 if horizon == "5d" else 5))))
        base["expectedReturn"] = {
            "point": round(point, 6),
            "low": round(rp["expected"]["low"] * mult, 6),
            "high": round(rp["expected"]["high"] * mult, 6),
            "unit": "ratio",
        }
        base["confidence"] = round(rp["confidence"], 1)
        base["confidenceLabel"] = "高" if rp["confidence"] >= 70 else "中" if rp["confidence"] >= 55 else "低"
        base["modelAgreement"] = round(rp["agreement"], 4)
        base["modelVotes"] = rp["votes"]
        base["drivers"] = rp["drivers"]
        base["modelVersion"] = "quant_ridge_momentum_v1"
        base["featureVersion"] = "alpha_core_v1"
        base["disclaimer"] = "真实特征 + Ridge/动量（可选 LightGBM）在历史日线上的演示训练；非生产、非投资建议。"
        return base

    def rankings(self, horizon: str = "1d", limit: int = 50, board: str = "all", min_confidence: int = 0) -> dict[str, Any]:
        if self.runtime is None:
            return super().rankings(horizon, limit, board, min_confidence)
        data = super().rankings(horizon, 200, board, 0)
        _, mult = horizon_multiplier(horizon)
        items = []
        for item in data["items"]:
            rp = self.runtime.predictions.get(item["code"])
            if rp is None:
                continue
            item["score"] = max(1, min(99, round(rp["score"] - (0 if horizon == "1d" else 2 if horizon == "5d" else 5))))
            item["expectedReturn"] = round(rp["expected"]["point"] * mult, 6)
            item["confidence"] = round(rp["confidence"], 1)
            if item["confidence"] < min_confidence:
                continue
            items.append(item)
        items.sort(key=lambda x: x["score"], reverse=True)
        items = items[:limit]
        for i, item in enumerate(items, 1):
            item["rank"] = i
        data["items"] = items
        data["total"] = len(items)
        data["modelVersion"] = "quant_ridge_momentum_v1"
        return data

    def models(self) -> dict[str, Any]:
        data = super().models()
        data["runtime"] = self.runtime.info() if self.runtime is not None else {"runtime": "fallback_mock", "trained": False}
        data["ensembleMethod"] = "ridge_momentum_lightgbm"
        return data
