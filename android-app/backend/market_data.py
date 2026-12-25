"""AlphaLens MVP 的演示数据提供器（无外部依赖）。

重要：这是用于打通 Android <-> API <-> 后端的 MOCK 数据，不是实时行情，不构成投资建议。
生产环境应替换为有授权的行情/财务/新闻数据源，并接入真实特征与模型服务。
"""
from __future__ import annotations

import copy
import random
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from state_store import StateStore

CN_TZ = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(CN_TZ).isoformat(timespec="seconds")


STOCKS: list[dict[str, Any]] = [
    {
        "code": "600519", "name": "贵州茅台", "board": "沪主板", "price": 1520.00, "pct": 0.85,
        "amount": 38.2e8, "turnover": 0.42, "score": 82, "conf": 78, "exp": 1.1, "low": 0.4, "high": 1.8,
        "risk": "低", "riskFlags": ["估值偏高"],
        "spark": [1490, 1496, 1492, 1500, 1508, 1504, 1512, 1510, 1516, 1514, 1518, 1515, 1519, 1517, 1521, 1518, 1522, 1520, 1521, 1520],
        "votes": [["Ridge", 78], ["LightGBM", 84], ["CatBoost", 81], ["TCN", 80], ["Kronos·影子", 73]],
        "drivers": [["盈利质量", 0.42], ["北向/资金", 0.31], ["20日动量", 0.22], ["低波动", 0.12], ["估值", -0.18]],
        "news": [["示例事件：季度经营数据更新，盈利质量保持稳定", "示例数据 · 10:18"], ["示例资讯：机构关注度上升，北向资金净流入", "示例数据 · 09:52"], ["示例公告：回购计划进展公告", "示例数据 · 昨日"]],
    },
    {
        "code": "300750", "name": "宁德时代", "board": "创业板", "price": 265.30, "pct": -0.42,
        "amount": 41.6e8, "turnover": 1.28, "score": 76, "conf": 69, "exp": 0.8, "low": 0.1, "high": 1.5,
        "risk": "中", "riskFlags": ["行业波动", "高波动"],
        "spark": [270, 268, 269, 266, 267, 264, 265, 263, 266, 264, 267, 265, 266, 264, 265, 263, 266, 265, 264, 265.3],
        "votes": [["Ridge", 72], ["LightGBM", 80], ["CatBoost", 77], ["TCN", 74], ["Kronos·影子", 70]],
        "drivers": [["成长", 0.36], ["资金流", 0.28], ["20日动量", 0.18], ["估值", -0.12], ["波动率", -0.10]],
        "news": [["示例事件：新能源产业链月度数据更新", "示例数据 · 10:05"], ["示例资讯：机构调研活动记录", "示例数据 · 09:30"]],
    },
    {
        "code": "688981", "name": "中芯国际", "board": "科创板", "price": 88.60, "pct": 1.35,
        "amount": 27.9e8, "turnover": 2.31, "score": 71, "conf": 63, "exp": 0.6, "low": -0.2, "high": 1.4,
        "risk": "中", "riskFlags": ["科创板20%", "高波动"],
        "spark": [85, 86, 85.5, 87, 86.5, 88, 87.5, 89, 88.2, 89.5, 88.8, 90, 89.2, 89.8, 88.9, 89.5, 88.6, 89.2, 88.8, 88.6],
        "votes": [["Ridge", 68], ["LightGBM", 75], ["CatBoost", 72], ["TCN", 69], ["Kronos·影子", 66]],
        "drivers": [["20日动量", 0.32], ["换手率", 0.24], ["情绪", 0.20], ["估值", -0.15], ["波动率", -0.12]],
        "news": [["示例事件：半导体行业景气度指标更新", "示例数据 · 09:45"], ["示例资讯：科创板成交活跃度提升", "示例数据 · 09:10"]],
    },
    {
        "code": "601318", "name": "中国平安", "board": "沪主板", "price": 52.80, "pct": 0.38,
        "amount": 18.4e8, "turnover": 0.36, "score": 69, "conf": 66, "exp": 0.5, "low": 0.0, "high": 1.2,
        "risk": "低", "riskFlags": ["宏观敏感"],
        "spark": [52.1, 52.3, 52.2, 52.4, 52.5, 52.3, 52.6, 52.5, 52.7, 52.6, 52.8, 52.7, 52.9, 52.8, 52.7, 52.8, 52.9, 52.8, 52.7, 52.8],
        "votes": [["Ridge", 67], ["LightGBM", 72], ["CatBoost", 70], ["TCN", 66], ["Kronos·影子", 64]],
        "drivers": [["估值", 0.30], ["盈利质量", 0.24], ["股息率", 0.18], ["20日动量", -0.08], ["波动率", -0.06]],
        "news": [["示例事件：保险行业月度保费数据更新", "示例数据 · 09:20"], ["示例公告：董事会会议决议公告", "示例数据 · 昨日"]],
    },
    {
        "code": "000001", "name": "平安银行", "board": "深主板", "price": 11.42, "pct": -0.26,
        "amount": 9.8e8, "turnover": 0.52, "score": 64, "conf": 58, "exp": 0.3, "low": -0.3, "high": 0.9,
        "risk": "低", "riskFlags": ["银行权重"],
        "spark": [11.5, 11.48, 11.49, 11.45, 11.46, 11.44, 11.45, 11.43, 11.44, 11.42, 11.43, 11.41, 11.42, 11.40, 11.41, 11.43, 11.42, 11.41, 11.42, 11.42],
        "votes": [["Ridge", 62], ["LightGBM", 67], ["CatBoost", 65], ["TCN", 60], ["Kronos·影子", 59]],
        "drivers": [["估值", 0.28], ["股息率", 0.22], ["盈利质量", 0.15], ["20日动量", -0.10], ["资金流", -0.08]],
        "news": [["示例事件：银行板块资金流向日报", "示例数据 · 09:05"], ["示例公告：季度报告披露安排", "示例数据 · 昨日"]],
    },
    {
        "code": "920001", "name": "北交所示例", "board": "北交所", "price": 18.60, "pct": 2.10,
        "amount": 1.2e8, "turnover": 3.80, "score": 58, "conf": 52, "exp": 0.4, "low": -0.8, "high": 1.6,
        "risk": "高", "riskFlags": ["北交所30%", "流动性偏低"],
        "spark": [17.8, 17.9, 18.0, 17.9, 18.1, 18.0, 18.2, 18.1, 18.3, 18.2, 18.4, 18.3, 18.5, 18.4, 18.6, 18.5, 18.7, 18.6, 18.55, 18.6],
        "votes": [["Ridge", 55], ["LightGBM", 61], ["CatBoost", 58], ["TCN", 54], ["Kronos·影子", 50]],
        "drivers": [["情绪", 0.26], ["20日动量", 0.22], ["换手率", 0.18], ["流动性", -0.20], ["波动率", -0.16]],
        "news": [["示例事件：北交所市场流动性观察", "示例数据 · 09:00"]],
    },
]


MODELS: list[dict[str, Any]] = [
    {"modelId": "ridge_v1.2", "displayName": "Ridge 基线", "version": "v1.2", "type": "linear", "status": "active", "weight": 0.20, "ic": 0.036, "rankIc": 0.044, "icir": 0.42, "coverage": 0.98, "latencyP95Ms": 28, "lastTrainedAt": "2026-12-25T18:00:00+08:00", "note": "稳定锚点；任何模型降级时兜底"},
    {"modelId": "lgbm_v1.4", "displayName": "LightGBM", "version": "v1.4", "type": "gbdt", "status": "active", "weight": 0.35, "ic": 0.041, "rankIc": 0.046, "icir": 0.48, "coverage": 0.92, "latencyP95Ms": 86, "lastTrainedAt": "2026-12-25T18:05:00+08:00", "note": "表格因子主力；非线性交互"},
    {"modelId": "catboost_v1.1", "displayName": "CatBoost", "version": "v1.1", "type": "gbdt", "status": "active", "weight": 0.25, "ic": 0.039, "rankIc": 0.044, "icir": 0.44, "coverage": 0.91, "latencyP95Ms": 112, "lastTrainedAt": "2026-12-25T18:10:00+08:00", "note": "类别特征/因子差异化"},
    {"modelId": "tcn_v0.9", "displayName": "TCN 序列模型", "version": "v0.9", "type": "sequence", "status": "shadow", "weight": 0.00, "ic": 0.033, "rankIc": 0.041, "icir": 0.31, "coverage": 0.30, "latencyP95Ms": 1800, "lastTrainedAt": "2026-12-24T18:00:00+08:00", "note": "影子运行第 3 周；等待稳定增量"},
    {"modelId": "kronos_ft_0.3", "displayName": "Kronos 微调", "version": "v0.3", "type": "foundation", "status": "shadow", "weight": 0.00, "ic": 0.029, "rankIc": 0.038, "icir": 0.22, "coverage": 0.05, "latencyP95Ms": 12000, "lastTrainedAt": "2026-12-20T18:00:00+08:00", "note": "研究模式；仅在详情页按需展示"},
    {"modelId": "finbert_cn_0.2", "displayName": "FinBERT-CN 事件", "version": "v0.2", "type": "nlp", "status": "degraded", "weight": 0.00, "ic": 0.012, "rankIc": 0.018, "icir": 0.10, "coverage": 0.20, "latencyP95Ms": 320, "lastTrainedAt": "2026-12-18T18:00:00+08:00", "note": "新闻源延迟；已降级，不参与集成"},
]


INDEX_BASE = [
    {"code": "000001", "name": "上证指数", "price": 3557.74, "pctChg": -0.72, "turnover": 556386297557.3},
    {"code": "399001", "name": "深证成指", "price": 10310.05, "pctChg": -1.60, "turnover": 670110906949.97},
    {"code": "399006", "name": "创业板指", "price": 2189.33, "pctChg": -2.18, "turnover": 307385208340.41},
    {"code": "000688", "name": "科创50", "price": 1234.62, "pctChg": -2.25, "turnover": 72665329731.2},
    {"code": "899050", "name": "北证50", "price": 768.51, "pctChg": -3.47, "turnover": 8623460198.0},
]


def limit_pct(board: str, is_st: bool = False) -> float:
    if is_st and board in ("沪主板", "深主板"):
        return 5.0
    return {"沪主板": 10.0, "深主板": 10.0, "科创板": 20.0, "创业板": 20.0, "北交所": 30.0}.get(board, 10.0)


def horizon_multiplier(horizon: str) -> tuple[float, float]:
    return {"1d": (0.0, 1.0), "5d": (-2.0, 2.1), "20d": (-5.0, 4.0)}.get(horizon, (0.0, 1.0))


@dataclass
class DeviceState:
    watchlist: list[str] = field(default_factory=lambda: ["600519", "300750", "000001"])
    alerts: list[dict[str, Any]] = field(default_factory=list)
    notifications: list[dict[str, Any]] = field(default_factory=list)
    alert_last_triggered: dict[str, float] = field(default_factory=dict)
    last_alert_eval: float = 0.0
    push_token: str = ""
    push_provider: str = ""


class MockMarketProvider:
    """线程安全的 MOCK 行情/预测提供器。"""

    def __init__(self, force_trading: bool = True, seed: int = 20261226, state_db: str | None = None):
        self._lock = threading.RLock()
        self._store = StateStore(state_db) if state_db else None
        self._stocks = copy.deepcopy(STOCKS)
        for s in self._stocks:
            s["base_pct"] = s["pct"]
        self._rng = random.Random(seed)
        self._force_trading = force_trading
        self._devices: dict[str, DeviceState] = {}
        self._model_version = "ensemble_20261225"
        self.source_name = "MOCK_DEMO"
        self.stale = False

    # ---------- 时间/市场状态 ----------
    def _now(self) -> datetime:
        return datetime.now(CN_TZ)

    def market_status(self) -> str:
        if self._force_trading:
            return "trading"
        now = self._now()
        if now.weekday() >= 5:
            return "non_trading_day"
        hm = now.hour * 60 + now.minute
        if hm < 9 * 60 + 15:
            return "pre_open"
        if hm < 9 * 60 + 30:
            return "call_auction"
        if hm < 11 * 60 + 30:
            return "trading"
        if hm < 13 * 60:
            return "lunch_break"
        if hm < 15 * 60:
            return "trading"
        return "closed"

    def tick(self) -> None:
        with self._lock:
            if self.market_status() != "trading":
                return
            for s in self._stocks:
                drift = (self._rng.random() - 0.48) * 0.0012
                s["price"] = max(0.01, round(s["price"] * (1 + drift), 4))
                s["pct"] = max(-30.0, min(30.0, round(s["pct"] + drift * 100, 4)))

    # ---------- 基础 ----------
    def _find(self, code: str) -> dict[str, Any] | None:
        for s in self._stocks:
            if s["code"] == code:
                return s
        return None

    def _as_of(self) -> str:
        return now_iso()

    def _snapshot(self, s: dict[str, Any]) -> dict[str, Any]:
        prev_close = s["price"] / (1 + s["pct"] / 100.0)
        limit = limit_pct(s["board"])
        open_ = prev_close * (1 + (s["pct"] / 100.0) * 0.3)
        high = max(open_, s["price"]) * 1.006
        low = min(open_, s["price"]) * 0.994
        return {
            "code": s["code"], "name": s["name"], "board": s["board"],
            "price": round(s["price"], 4), "pctChg": round(s["pct"], 4),
            "open": round(open_, 4), "high": round(high, 4), "low": round(low, 4),
            "prevClose": round(prev_close, 4),
            "volume": round(s["amount"] / s["price"] / 100.0, 2),
            "amount": round(s["amount"], 2), "turnover": s["turnover"],
            "volumeRatio": 1.18, "limitUpPrice": round(prev_close * (1 + limit / 100), 2),
            "limitDownPrice": round(prev_close * (1 - limit / 100), 2),
            "isSuspended": False, "isST": False,
            "asOf": self._as_of(), "source": self.source_name, "stale": self.stale,
        }

    @staticmethod
    def _live_adj(s: dict[str, Any]) -> float:
        """演示用实时修正：用盘中涨跌幅相对初始值的变化，轻量调整分数/预期收益。"""
        delta = float(s.get("pct", 0.0)) - float(s.get("base_pct", s.get("pct", 0.0)))
        return max(-5.0, min(5.0, delta * 2.0))

    # ---------- 公共 API ----------
    def overview(self) -> dict[str, Any]:
        self.tick()
        with self._lock:
            stocks = self._stocks
            active = [m for m in MODELS if m["status"] == "active"]
            avg_conf = sum(s["conf"] for s in stocks) / max(1, len(stocks))
            up = sum(1 for s in stocks if s["pct"] > 0)
            down = sum(1 for s in stocks if s["pct"] < 0)
            flat = len(stocks) - up - down
            return {
                "marketStatus": self.market_status(),
                "indices": [{**idx, "asOf": self._as_of(), "stale": False} for idx in INDEX_BASE],
                "breadth": {"up": up, "down": down, "flat": flat, "limitUp": 0, "limitDown": 0},
                "regime": {"label": "震荡", "volatility": "中", "note": "演示 regime：中波动/结构分化"},
                "modelSummary": {"activeModels": len(active), "avgConfidence": round(avg_conf, 1), "lastUpdate": self._as_of(), "degraded": any(m["status"] == "degraded" for m in MODELS)},
                "asOf": self._as_of(), "source": self.source_name, "stale": self.stale,
            }

    def search(self, q: str, limit: int = 20) -> list[dict[str, Any]]:
        q = (q or "").strip().lower()
        with self._lock:
            out = [s for s in self._stocks if not q or q in s["code"] or q in s["name"].lower()]
            return [{"code": s["code"], "name": s["name"], "exchange": "SH" if s["code"].startswith("6") else ("BJ" if s["code"].startswith("9") else "SZ"), "board": s["board"]} for s in out[:limit]]

    def snapshot(self, code: str) -> dict[str, Any] | None:
        self.tick()
        with self._lock:
            s = self._find(code)
            return self._snapshot(s) if s else None

    def quotes(self) -> list[dict[str, Any]]:
        """全部示例股票的快照，供客户端本地提醒/自选刷新使用。"""
        self.tick()
        with self._lock:
            return [self._snapshot(s) for s in self._stocks]

    def bars(self, code: str, interval: str = "1m", limit: int = 240) -> list[dict[str, Any]] | None:
        with self._lock:
            s = self._find(code)
            if not s:
                return None
            spark = list(s["spark"])
            if limit > len(spark):
                # 线性插值扩展到 limit 个点，保持演示数据稳定
                src = spark
                n = min(limit, 1000)
                spark = [src[int(round(i * (len(src) - 1) / max(1, n - 1)))] for i in range(n)]
            else:
                spark = spark[-limit:]
            n = len(spark)
            step_min = {"1m": 1, "5m": 5, "1d": 240}.get(interval, 1)
            start = datetime(2026, 12, 25, 9, 30, tzinfo=CN_TZ)
            out = []
            for i, px in enumerate(spark):
                o = spark[i - 1] if i else px
                h = max(o, px) * 1.002
                l = min(o, px) * 0.998
                out.append({
                    "time": (start + timedelta(minutes=i * step_min)).isoformat(timespec="seconds"),
                    "open": round(o, 4), "high": round(h, 4), "low": round(l, 4), "close": round(px, 4),
                    "volume": round(s["amount"] / s["price"] / max(1, n) / 100.0, 2),
                    "amount": round(s["amount"] / max(1, n), 2), "avgPrice": round((o + px) / 2, 4),
                })
            return out

    def prediction(self, code: str, horizon: str = "1d") -> dict[str, Any] | None:
        self.tick()
        with self._lock:
            s = self._find(code)
            if not s:
                return None
            adjust, mult = horizon_multiplier(horizon)
            live_adj = self._live_adj(s)
            score = max(1, min(99, round(s["score"] + adjust + live_adj)))
            ranked = sorted(self._stocks, key=lambda x: x["score"] + horizon_multiplier(horizon)[0] + self._live_adj(x), reverse=True)
            rank = next((i + 1 for i, x in enumerate(ranked) if x["code"] == code), len(ranked))
            conf = s["conf"]
            label = "高" if conf >= 70 else "中" if conf >= 55 else "低"
            votes = []
            for name, v in s["votes"]:
                votes.append({"modelId": name, "displayName": name, "score": max(1, min(99, round(v + adjust + live_adj * 0.6))), "weight": 0.0 if "影子" in name else 0.25, "status": "shadow" if "影子" in name else "active", "latencyMs": 80})
            exp_point = (s["exp"] + live_adj * 0.25) * mult / 100
            exp_low = (s["low"] + live_adj * 0.25) * mult / 100
            exp_high = (s["high"] + live_adj * 0.25) * mult / 100
            return {
                "code": code, "horizon": horizon, "score": score, "rankPct": round(1 - (rank - 1) / max(1, len(ranked)), 4),
                "expectedReturn": {"point": round(exp_point, 6), "low": round(exp_low, 6), "high": round(exp_high, 6), "unit": "ratio"},
                "confidence": conf, "confidenceLabel": label, "modelAgreement": round(conf * 0.82 / 100, 4),
                "regime": "震荡", "modelVotes": votes,
                "drivers": [{"factor": d[0], "label": d[0], "contribution": d[1], "direction": "positive" if d[1] >= 0 else "negative", "category": "factor"} for d in s["drivers"]],
                "riskFlags": [{"code": "RISK_" + str(i), "label": f, "level": "warning" if s["risk"] != "低" else "info", "detail": "演示风险标签"} for i, f in enumerate(s["riskFlags"])],
                "asOf": self._as_of(), "modelVersion": self._model_version, "featureVersion": "alpha158_v1", "stale": self.stale,
                "disclaimer": "模型研究输出，不构成投资建议；示例数据。",
            }

    def rankings(self, horizon: str = "1d", limit: int = 50, board: str = "all", min_confidence: int = 0) -> dict[str, Any]:
        self.tick()
        with self._lock:
            adjust, mult = horizon_multiplier(horizon)
            rows = []
            for s in self._stocks:
                if board not in ("all", "", None) and s["board"] != board:
                    continue
                if s["conf"] < min_confidence:
                    continue
                rows.append((s, max(1, min(99, round(s["score"] + adjust + self._live_adj(s))))))
            rows.sort(key=lambda x: x[1], reverse=True)
            items = []
            for i, (s, sc) in enumerate(rows[:limit], 1):
                items.append({
                    "rank": i, "code": s["code"], "name": s["name"], "board": s["board"],
                    "price": round(s["price"], 4), "pctChg": round(s["pct"], 4), "score": sc,
                    "expectedReturn": round((s["exp"] + self._live_adj(s) * 0.25) * mult / 100, 6), "confidence": s["conf"],
                    "riskLevel": {"低": "low", "中": "medium", "高": "high"}.get(s["risk"], "medium"),
                    "riskFlags": s["riskFlags"], "sparkline": s["spark"], "asOf": self._as_of(),
                })
            return {"horizon": horizon, "items": items, "total": len(rows), "asOf": self._as_of(), "modelVersion": self._model_version, "stale": self.stale}

    def models(self) -> dict[str, Any]:
        from model_service import load_backtest, load_registry

        artifact = load_backtest()
        registry = load_registry()
        return {
            "ensembleVersion": self._model_version,
            "ensembleMethod": "dynamic_icir_weighted_rank",
            "models": copy.deepcopy(MODELS),
            "regime": {"label": "震荡", "volatility": "中"},
            "asOf": self._as_of(),
            "disclaimer": "模型不是收益保证；示例数据。",
            "backtest": artifact,
            "registry": registry,
        }

    # ---------- 用户状态（内存演示） ----------
    def _state(self, token: str) -> DeviceState:
        with self._lock:
            if token not in self._devices:
                saved = self._store.load(token) if self._store else None
                if saved:
                    st = DeviceState(
                        watchlist=list(saved.get("watchlist", ["600519", "300750", "000001"])),
                        alerts=list(saved.get("alerts", [])),
                        notifications=list(saved.get("notifications", [])),
                        alert_last_triggered=dict(saved.get("alert_last_triggered", {})),
                        last_alert_eval=float(saved.get("last_alert_eval", 0.0)),
                        push_token=str(saved.get("push_token", "")),
                        push_provider=str(saved.get("push_provider", "")),
                    )
                else:
                    st = DeviceState()
                    st.alerts = [
                        {"id": str(uuid.uuid4()), "code": "600519", "type": "score_above", "threshold": 85, "enabled": True, "createdAt": self._as_of(), "lastTriggeredAt": None},
                        {"id": str(uuid.uuid4()), "code": "300750", "type": "risk_event", "threshold": None, "enabled": True, "createdAt": self._as_of(), "lastTriggeredAt": None},
                        {"id": str(uuid.uuid4()), "code": "000001", "type": "price_below", "threshold": 11.20, "enabled": True, "createdAt": self._as_of(), "lastTriggeredAt": None},
                    ]
                self._devices[token] = st
                if self._store:
                    self._store.save(token, asdict(st))
            return self._devices[token]

    def _save(self, token: str) -> None:
        if not self._store:
            return
        with self._lock:
            st = self._devices.get(token)
            if st is not None:
                self._store.save(token, asdict(st))

    def watchlist(self, token: str) -> list[dict[str, Any]]:
        st = self._state(token)
        out = []
        for code in st.watchlist:
            s = self._find(code)
            if s:
                out.append({"code": code, "name": s["name"], "group": "默认", "addedAt": self._as_of(), "snapshot": self._snapshot(s), "prediction": self.prediction(code)})
        return out

    def add_watch(self, token: str, code: str, group: str = "默认") -> dict[str, Any] | None:
        st = self._state(token)
        s = self._find(code)
        if not s:
            return None
        with self._lock:
            if code not in st.watchlist:
                st.watchlist.append(code)
        self._save(token)
        return {"code": code, "name": s["name"], "group": group, "addedAt": self._as_of()}

    def remove_watch(self, token: str, code: str) -> None:
        st = self._state(token)
        with self._lock:
            if code in st.watchlist:
                st.watchlist.remove(code)
        self._save(token)

    def alerts(self, token: str) -> list[dict[str, Any]]:
        return list(self._state(token).alerts)

    def add_alert(self, token: str, code: str, alert_type: str, threshold: float | None = None) -> dict[str, Any]:
        st = self._state(token)
        alert = {"id": str(uuid.uuid4()), "code": code, "type": alert_type, "threshold": threshold, "enabled": True, "createdAt": self._as_of(), "lastTriggeredAt": None}
        with self._lock:
            st.alerts.append(alert)
        self._save(token)
        return alert

    def remove_alert(self, token: str, alert_id: str) -> None:
        st = self._state(token)
        with self._lock:
            st.alerts[:] = [a for a in st.alerts if a["id"] != alert_id]
        self._save(token)

    # ---------- 服务端提醒评估 / 通知 outbox（供 Android WorkManager 轮询；FCM 发送器可复用） ----------
    def register_push(self, token: str, device_id: str, push_token: str, provider: str) -> dict[str, Any]:
        st = self._state(token)
        with self._lock:
            st.push_token = str(push_token or "")
            st.push_provider = str(provider or "")
        self._save(token)
        return {"deviceId": device_id, "pushToken": st.push_token, "provider": st.push_provider, "registered": True}

    def evaluate_alerts(self, token: str, force: bool = False) -> list[dict[str, Any]]:
        """评估当前 tick 是否触发提醒，触发则写入通知 outbox（60 秒冷却/提醒）。"""
        self.tick()
        top = {item["code"]: item for item in self.rankings("1d", 50, "all", 0)["items"]}
        now = time.time()
        created: list[dict[str, Any]] = []
        with self._lock:
            st = self._state(token)
            if not force and now - st.last_alert_eval < 1.0:
                return []
            st.last_alert_eval = now
            for alert in st.alerts:
                if not alert.get("enabled", True):
                    continue
                aid = alert["id"]
                if now - st.alert_last_triggered.get(aid, 0.0) < 60.0:
                    continue
                code = alert["code"]
                s = self._find(code)
                if not s:
                    continue
                top_item = top.get(code)
                price = s["price"]
                threshold = alert.get("threshold")
                triggered = False
                title = ""
                text = ""
                atype = alert.get("type")
                if atype == "price_above" and threshold is not None and price >= float(threshold):
                    triggered = True
                    title = f"{s['name']} · 价格上破 {threshold}"
                    text = f"最新价 {price:.2f}，触发价格提醒（研究信号，不构成投资建议）"
                elif atype == "price_below" and threshold is not None and price <= float(threshold):
                    triggered = True
                    title = f"{s['name']} · 价格下破 {threshold}"
                    text = f"最新价 {price:.2f}，触发价格提醒（研究信号，不构成投资建议）"
                elif atype == "score_above" and top_item is not None and threshold is not None and top_item["score"] >= float(threshold):
                    triggered = True
                    title = f"{s['name']} · 评分上穿 {int(float(threshold))}"
                    text = f"综合评分 {top_item['score']:.0f}，置信度 {top_item['confidence']:.0f}（研究信号，不构成投资建议）"
                elif atype == "score_below" and top_item is not None and threshold is not None and top_item["score"] <= float(threshold):
                    triggered = True
                    title = f"{s['name']} · 评分下穿 {int(float(threshold))}"
                    text = f"综合评分 {top_item['score']:.0f}，置信度 {top_item['confidence']:.0f}（研究信号，不构成投资建议）"
                elif atype == "risk_event" and top_item is not None and top_item.get("riskLevel") in ("high", "medium"):
                    triggered = True
                    title = f"{s['name']} · 风险事件提醒"
                    flags = "、".join(top_item.get("riskFlags", [])) or "无"
                    text = f"风险等级 {top_item.get('riskLevel')} · 标签 {flags}（研究信号，不构成投资建议）"
                if triggered:
                    st.alert_last_triggered[aid] = now
                    alert["lastTriggeredAt"] = now_iso()
                    note = {
                        "id": str(uuid.uuid4()),
                        "alertId": aid,
                        "code": code,
                        "title": title,
                        "text": text,
                        "createdAt": now_iso(),
                        "pushed": False,
                    }
                    st.notifications.append(note)
                    created.append(note)
            self._save(token)
        return created

    def pending_notifications(self, token: str, only_unpushed: bool = True) -> list[dict[str, Any]]:
        self.evaluate_alerts(token)
        with self._lock:
            notes = self._state(token).notifications
            return [n for n in notes if (not only_unpushed or not n.get("pushed", False))]

    def ack_notification(self, token: str, notification_id: str) -> None:
        with self._lock:
            st = self._state(token)
            st.notifications[:] = [n for n in st.notifications if n["id"] != notification_id]
        self._save(token)

    def push_target(self, token: str) -> tuple[str, str]:
        st = self._state(token)
        with self._lock:
            return st.push_token, st.push_provider

    def mark_pushed(self, token: str, notification_id: str) -> None:
        with self._lock:
            st = self._state(token)
            for n in st.notifications:
                if n["id"] == notification_id:
                    n["pushed"] = True
        self._save(token)
