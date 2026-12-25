"""可选数据源适配器。

核心工具只依赖 numpy/pandas；以下函数在对应第三方包已安装时可用。
AkShare 接口字段可能随版本变化，使用前请查阅当前文档。
"""
from __future__ import annotations

import logging
from typing import Any

import pandas as pd

log = logging.getLogger("ashare.sources")


def has_module(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


def fetch_universe_akshare() -> pd.DataFrame:
    import akshare as ak

    raw = ak.stock_zh_a_spot_em()
    rename = {
        "代码": "code", "名称": "name", "最新价": "price", "涨跌幅": "pct_chg",
        "涨跌额": "change", "成交量": "volume", "成交额": "amount", "振幅": "amplitude",
        "最高": "high", "最低": "low", "今开": "open", "昨收": "prev_close",
        "量比": "volume_ratio", "换手率": "turnover", "市盈率-动态": "pe_dynamic",
        "市净率": "pb", "总市值": "total_mcap", "流通市值": "float_mcap",
        "涨速": "speed", "5分钟涨跌": "pct_chg_5m", "60日涨跌幅": "pct_chg_60d",
        "年初至今涨跌幅": "pct_chg_ytd",
    }
    out = raw.rename(columns=rename)
    out["code"] = out["code"].astype(str).str.zfill(6)
    from .eastmoney import infer_exchange_board, code_to_secid

    out["exchange"] = out["code"].map(lambda c: infer_exchange_board(c)[0])
    out["board"] = out["code"].map(lambda c: infer_exchange_board(c)[1])
    out["secid"] = out["code"].map(code_to_secid)
    out["is_st"] = out["name"].astype(str).str.contains("ST|退", case=False, na=False)
    return out


def fetch_daily_akshare(code: str, start: str = "20160101", end: str = "20500101", adjust: str = "qfq") -> pd.DataFrame:
    import akshare as ak

    raw = ak.stock_zh_a_hist(symbol=str(code).zfill(6), period="daily", start_date=start, end_date=end, adjust=adjust)
    rename = {
        "日期": "date", "股票代码": "code", "开盘": "open", "收盘": "close", "最高": "high",
        "最低": "low", "成交量": "volume", "成交额": "amount", "振幅": "amplitude",
        "涨跌幅": "pct_chg", "涨跌额": "change", "换手率": "turnover",
    }
    out = raw.rename(columns=rename)
    out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    out["code"] = str(code).zfill(6)
    return out.sort_values("date").reset_index(drop=True)


def fetch_daily_baostock(code: str, start: str = "2016-01-01", end: str = "2050-01-01", adjust: str = "qfq") -> pd.DataFrame:
    """BaoStock 日线；adjust: qfq/hfq/none。需要先联网 login。"""
    import baostock as bs

    lg = bs.login()
    if getattr(lg, "error_code", "0") != "0":
        raise RuntimeError(f"baostock login failed: {lg.error_msg}")
    try:
        c = str(code).zfill(6)
        symbol = ("sh." if c.startswith("6") else "sz.") + c
        adjustflag = {"hfq": "1", "qfq": "2", "none": "3"}[adjust]
        fields = "date,code,open,high,low,close,preclose,volume,amount,adjustflag,turn,tradestatus,pctChg,isST"
        rs = bs.query_history_k_data_plus(symbol, fields, start_date=start, end_date=end, frequency="d", adjustflag=adjustflag)
        rows = []
        while rs.error_code == "0" and rs.next():
            rows.append(rs.get_row_data())
        return pd.DataFrame(rows, columns=fields.split(","))
    finally:
        bs.logout()


def fetch_daily_tushare(ts_code: str, start: str = "20160101", end: str = "20500101", token: str | None = None) -> pd.DataFrame:
    """Tushare Pro 日线（未复权）+ adj_factor；需 token 与相应积分权限。"""
    import os

    import tushare as ts

    token = token or os.environ.get("TUSHARE_TOKEN")
    if not token:
        raise RuntimeError("TUSHARE_TOKEN is required")
    pro = ts.pro_api(token)
    daily = pro.daily(ts_code=ts_code, start_date=start, end_date=end)
    adj = pro.adj_factor(ts_code=ts_code, start_date=start, end_date=end)
    out = daily.merge(adj[["trade_date", "adj_factor"]], on="trade_date", how="left")
    out = out.rename(columns={"trade_date": "date", "vol": "volume", "pct_chg": "pct_chg"})
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    return out.sort_values("date").reset_index(drop=True)


def fetch_financial_akshare(code: str, indicator: str = "按报告期") -> pd.DataFrame:
    """示例：同花顺财务摘要（字段/可用性随 AkShare 版本变化）。"""
    import akshare as ak

    return ak.stock_financial_abstract_ths(symbol=str(code).zfill(6), indicator=indicator)
