"""东方财富公开行情接口的最小客户端（仅标准库，便于零依赖采集）。

接口属于公开网页接口，可能变更、限流或需要验证；生产使用应优先选择有 SLA 的数据商。
所有函数只负责取数与字段归一，不做投资判断。
"""
from __future__ import annotations

import json
import logging
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

import pandas as pd

from .config import BOARD_FS, DEFAULT_END, DEFAULT_START, DEFAULT_USER_AGENT, FS_ALL_A
from .utils import RateLimiter, retry_call, to_float

log = logging.getLogger("ashare.eastmoney")

CLIST_URL = "https://push2.eastmoney.com/api/qt/clist/get"
ULIST_URL = "https://push2.eastmoney.com/api/qt/ulist.np/get"
KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"


@dataclass
class EastMoneyClient:
    timeout: float = 20.0
    min_interval: float = 0.15
    retries: int = 3
    user_agent: str = DEFAULT_USER_AGENT

    def __post_init__(self) -> None:
        self.limiter = RateLimiter(self.min_interval)

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        query = urllib.parse.urlencode(params, safe=",:+")
        full_url = f"{url}?{query}"

        def _once() -> dict[str, Any]:
            self.limiter.wait()
            req = urllib.request.Request(
                full_url,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "application/json,text/plain,*/*",
                    "Referer": "https://quote.eastmoney.com/",
                },
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            obj = json.loads(raw)
            if obj.get("rc") not in (0, None):
                raise RuntimeError(f"EastMoney rc={obj.get('rc')} url={url}")
            return obj

        return retry_call(_once, retries=self.retries, label=url.rsplit("/", 1)[-1])

    # ---------- 证券主数据 / 全市场快照 ----------
    def fetch_universe(
        self,
        *,
        include_bse: bool = True,
        page_size: int = 100,
        fs: str | None = None,
    ) -> pd.DataFrame:
        """分页抓取沪深京 A 股实时快照，返回统一字段。

        说明：这是“当前上市”快照，不含已退市证券；做长期回测必须另外保存历史主数据。
        """
        fields = ",".join(
            [
                "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10",
                "f12", "f13", "f14", "f15", "f16", "f17", "f18",
                "f20", "f21", "f23", "f24", "f25", "f100",
            ]
        )
        fs_value = fs or FS_ALL_A
        if not include_bse and fs is None:
            fs_value = "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23"
        rows: list[dict[str, Any]] = []
        total = None
        page = 1
        while True:
            obj = self._get_json(
                CLIST_URL,
                {
                    "pn": page,
                    "pz": page_size,
                    "po": 1,
                    "np": 1,
                    "fltt": 2,
                    "invt": 2,
                    "fid": "f12",
                    "fs": fs_value,
                    "fields": fields,
                },
            )
            data = obj.get("data") or {}
            total = int(data.get("total") or 0)
            diff = data.get("diff") or []
            if not diff:
                break
            rows.extend(diff)
            if len(rows) >= total:
                break
            page += 1
            if page > 200:  # 防御：避免接口异常导致死循环
                raise RuntimeError("universe pagination exceeded 200 pages")

        if not rows:
            raise RuntimeError("EastMoney universe returned no rows")
        return normalize_universe(pd.DataFrame(rows))

    def fetch_board_counts(self, include_bse: bool = True) -> dict[str, int]:
        out: dict[str, int] = {}
        for board, fs in BOARD_FS.items():
            if board == "北交所" and not include_bse:
                continue
            obj = self._get_json(
                CLIST_URL,
                {
                    "pn": 1, "pz": 1, "po": 1, "np": 1,
                    "fltt": 2, "invt": 2, "fid": "f12",
                    "fs": fs, "fields": "f12,f14",
                },
            )
            out[board] = int(((obj.get("data") or {}).get("total")) or 0)
        return out

    # ---------- 指数快照 ----------
    def fetch_index_snapshot(
        self,
        secids: tuple[str, ...] = ("1.000001", "0.399001", "0.399006", "1.000688", "0.899050"),
    ) -> pd.DataFrame:
        obj = self._get_json(
            ULIST_URL,
            {
                "secids": ",".join(secids),
                "fields": "f2,f3,f4,f5,f6,f12,f14,f20",
            },
        )
        rows = ((obj.get("data") or {}).get("diff")) or []
        df = pd.DataFrame(rows)
        rename = {
            "f12": "code", "f14": "name", "f2": "price_x100", "f3": "pct_chg_x100",
            "f4": "change_x100", "f5": "volume", "f6": "amount", "f20": "total_mcap",
        }
        df = df.rename(columns=rename)
        for col in ("price_x100", "pct_chg_x100", "change_x100", "volume", "amount", "total_mcap"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def fetch_stock_snapshots(self, codes: list[str] | tuple[str, ...]) -> pd.DataFrame:
        """批量抓取指定股票的实时快照（东方财富 ulist 接口）。

        返回字段：code, name, price, pct_chg, change, volume, amount, amplitude,
        turnover, pe_dynamic, volume_ratio, high, low, open, prev_close,
        total_mcap, float_mcap, pb, industry。
        """
        if not codes:
            return pd.DataFrame()
        secids = ",".join(code_to_secid(c) for c in codes)
        obj = self._get_json(
            ULIST_URL,
            {
                "secids": secids,
                "fields": "f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18,f20,f21,f23,f100",
            },
        )
        rows = ((obj.get("data") or {}).get("diff")) or []
        if not rows:
            return pd.DataFrame()
        rename = {
            "f2": "price", "f3": "pct_chg", "f4": "change", "f5": "volume",
            "f6": "amount", "f7": "amplitude", "f8": "turnover",
            "f9": "pe_dynamic", "f10": "volume_ratio", "f12": "code",
            "f13": "market_id", "f14": "name", "f15": "high", "f16": "low",
            "f17": "open", "f18": "prev_close", "f20": "total_mcap",
            "f21": "float_mcap", "f23": "pb", "f100": "industry",
        }
        out = pd.DataFrame(rows).rename(columns=rename)
        if "code" not in out.columns:
            return pd.DataFrame()
        out["code"] = out["code"].astype(str).str.zfill(6)
        for col in (
            "price", "pct_chg", "change", "volume", "amount", "amplitude", "turnover",
            "pe_dynamic", "volume_ratio", "high", "low", "open", "prev_close",
            "total_mcap", "float_mcap", "pb",
        ):
            if col in out.columns:
                out[col] = out[col].map(to_float)
        return out.reset_index(drop=True)

    # ---------- 个股日线 ----------
    def fetch_daily(
        self,
        code: str,
        start: str = DEFAULT_START,
        end: str = DEFAULT_END,
        *,
        adjust: str = "qfq",
        period: str = "daily",
    ) -> pd.DataFrame:
        """抓取单只股票日线。

        adjust: qfq(前复权, fqt=1) / hfq(后复权, fqt=2) / none(不复权, fqt=0)
        period: daily / weekly / monthly
        返回列：date, open, close, high, low, volume, amount, amplitude, pct_chg, change, turnover
        注意：东方财富成交量单位通常为“手”，成交额单位为元；字段含义以接口实际返回为准。
        """
        fqt = {"none": 0, "qfq": 1, "hfq": 2}[adjust]
        klt = {"daily": 101, "weekly": 102, "monthly": 103}[period]
        secid = code_to_secid(code)
        obj = self._get_json(
            KLINE_URL,
            {
                "secid": secid,
                "klt": klt,
                "fqt": fqt,
                "beg": str(start),
                "end": str(end),
                "fields1": "f1,f2,f3,f4,f5,f6",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            },
        )
        data = obj.get("data") or {}
        klines = data.get("klines") or []
        if not klines:
            return pd.DataFrame(columns=KLINE_COLUMNS)
        records = []
        for line in klines:
            parts = str(line).split(",")
            if len(parts) < 11:
                continue
            records.append(parts[:11])
        df = pd.DataFrame(records, columns=KLINE_COLUMNS)
        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
        for col in KLINE_COLUMNS[1:]:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["code"] = str(code).zfill(6)
        df = df.dropna(subset=["date"]).drop_duplicates("date", keep="last").sort_values("date")
        return df.reset_index(drop=True)


KLINE_COLUMNS = [
    "date", "open", "close", "high", "low", "volume", "amount",
    "amplitude", "pct_chg", "change", "turnover",
]


def code_to_secid(code: str) -> str:
    c = str(code).strip().zfill(6)
    # 沪市股票：600/601/603/605 主板、688/689 科创板、900 B股；北交所 920 属于深市通道(0.)
    if c.startswith(("600", "601", "603", "605", "688", "689", "900")):
        return f"1.{c}"
    return f"0.{c}"


def infer_exchange_board(code: str, name: str = "") -> tuple[str, str]:
    c = str(code).strip().zfill(6)
    if c.startswith(("688", "689")):
        return "SH", "科创板"
    if c.startswith("6"):
        return "SH", "沪主板"
    if c.startswith(("300", "301")):
        return "SZ", "创业板"
    if c.startswith(("000", "001", "002", "003")):
        return "SZ", "深主板"
    if c.startswith(("920", "8", "4")):
        return "BJ", "北交所"
    return "UNKNOWN", "其他"


def normalize_universe(df: pd.DataFrame) -> pd.DataFrame:
    rename = {
        "f2": "price", "f3": "pct_chg", "f4": "change", "f5": "volume",
        "f6": "amount", "f7": "amplitude", "f8": "turnover",
        "f9": "pe_dynamic", "f10": "volume_ratio", "f12": "code",
        "f13": "market_id", "f14": "name", "f15": "high", "f16": "low",
        "f17": "open", "f18": "prev_close", "f20": "total_mcap",
        "f21": "float_mcap", "f23": "pb", "f24": "pct_chg_60d",
        "f25": "pct_chg_ytd", "f100": "industry",
    }
    out = df.rename(columns=rename).copy()
    out["code"] = out["code"].astype(str).str.zfill(6)
    if "name" not in out.columns:
        out["name"] = ""
    out["name"] = out["name"].astype(str)
    numeric = [
        "price", "pct_chg", "change", "volume", "amount", "amplitude", "turnover",
        "pe_dynamic", "volume_ratio", "high", "low", "open", "prev_close",
        "total_mcap", "float_mcap", "pb", "pct_chg_60d", "pct_chg_ytd",
    ]
    for col in numeric:
        if col in out.columns:
            out[col] = out[col].map(to_float)
        else:
            out[col] = pd.NA
    out["market_id"] = out.get("market_id", pd.NA)
    ex_board = out.apply(lambda r: infer_exchange_board(r["code"], r.get("name", "")), axis=1)
    out["exchange"] = [x[0] for x in ex_board]
    out["board"] = [x[1] for x in ex_board]
    out["is_st"] = out["name"].str.contains("ST|退", case=False, regex=True, na=False)
    out["secid"] = out["code"].map(code_to_secid)
    out["is_bse"] = out["exchange"].eq("BJ")
    # 统一列顺序
    first = ["code", "name", "exchange", "board", "secid", "is_st", "price", "pct_chg"]
    cols = [c for c in first if c in out.columns] + [c for c in out.columns if c not in first]
    return out[cols].reset_index(drop=True)


def fetch_with_fallback(code: str, **kwargs: Any) -> pd.DataFrame:
    """便捷函数：供 notebook 直接调用。"""
    return EastMoneyClient().fetch_daily(code, **kwargs)
