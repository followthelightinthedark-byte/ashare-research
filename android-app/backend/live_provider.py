"""东方财富实时快照适配器（可选；网络不可用时自动降级到 Mock 数据）。

用法：
    python backend/server.py --provider eastmoney --port 8000

说明：
- 仅用于内部 MVP/联调；公开网页接口无 SLA、无转售授权，不能直接作为生产 App 数据源；
- 预测分数仍由 MockMarketProvider 的演示集成逻辑生成，但会随实时快照的涨跌幅做轻量修正；
- 生产环境应替换为持牌行情/财务/新闻源与真实模型服务。
"""
from __future__ import annotations

import logging
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ashare.eastmoney import EastMoneyClient  # noqa: E402

from market_data import CN_TZ, INDEX_BASE, MockMarketProvider, now_iso  # noqa: E402

log = logging.getLogger("alphalens.live_provider")


class LiveEastMoneyProvider(MockMarketProvider):
    def __init__(
        self,
        client: Any | None = None,
        force_trading: bool = True,
        refresh_seconds: float = 5.0,
        seed: int = 20261226,
        state_db: str | None = None,
    ):
        super().__init__(force_trading=force_trading, seed=seed, state_db=state_db)
        self.source_name = "EASTMONEY_LIVE"
        self._client = client or EastMoneyClient(min_interval=0.0, timeout=3.0, retries=0)
        self._refresh_seconds = float(refresh_seconds)
        self._last_refresh = 0.0
        self._refresh_lock = threading.Lock()
        self._live_initialized = False
        self.refresh(force=True)

    def tick(self) -> None:
        self.refresh(force=False)

    def refresh(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_refresh < self._refresh_seconds:
            return
        if not self._refresh_lock.acquire(blocking=False):
            return
        try:
            if not force and time.monotonic() - self._last_refresh < self._refresh_seconds:
                return
            codes = [s["code"] for s in self._stocks]
            df = self._client.fetch_stock_snapshots(codes)
            if df is None or df.empty:
                self.stale = True
                return
            with self._lock:
                for row in df.to_dict("records"):
                    code = str(row.get("code", "")).zfill(6)
                    s = self._find(code)
                    if not s:
                        continue
                    price = row.get("price")
                    pct = row.get("pct_chg")
                    if price is not None and pd.notna(price) and float(price) > 0:
                        s["price"] = float(price)
                    if pct is not None and pd.notna(pct):
                        s["pct"] = float(pct)
                        if not self._live_initialized:
                            s["base_pct"] = s["pct"]
                    if row.get("amount") is not None and pd.notna(row.get("amount")):
                        s["amount"] = float(row["amount"])
                    if row.get("turnover") is not None and pd.notna(row.get("turnover")):
                        s["turnover"] = float(row["turnover"])
                self._live_initialized = True
                self.stale = False
        except Exception as exc:  # noqa: BLE001 - 网络失败必须降级，不阻塞接口
            log.warning("live snapshot refresh failed, keeping previous data: %s", exc)
            self.stale = True
        finally:
            self._last_refresh = time.monotonic()
            self._refresh_lock.release()

    def overview(self) -> dict[str, Any]:
        self.refresh(force=False)
        data = super().overview()
        try:
            idx = self._client.fetch_index_snapshot()
            if idx is not None and not idx.empty:
                by_code = {str(r["code"]): r for r in idx.to_dict("records")}
                out = []
                for base in INDEX_BASE:
                    r = by_code.get(base["code"])
                    if r is None:
                        out.append({**base, "asOf": now_iso(), "stale": self.stale})
                        continue
                    out.append({
                        "code": base["code"],
                        "name": r.get("name", base["name"]),
                        "price": round(float(r.get("price_x100", base["price"] * 100)) / 100.0, 4),
                        "pctChg": round(float(r.get("pct_chg_x100", base["pctChg"] * 100)) / 100.0, 4),
                        "turnover": float(r.get("amount", base["turnover"])),
                        "asOf": now_iso(),
                        "stale": self.stale,
                    })
                data["indices"] = out
        except Exception as exc:  # noqa: BLE001
            log.warning("live index refresh failed, keeping mock indices: %s", exc)
            self.stale = True
        data["source"] = self.source_name
        data["stale"] = self.stale
        return data
