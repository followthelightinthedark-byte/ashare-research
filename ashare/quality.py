"""数据质量检查：不修改原始数据，只输出问题清单与摘要。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd


REQUIRED_DAILY = ["date", "open", "high", "low", "close", "volume", "amount"]


@dataclass
class QualityReport:
    table: str
    rows: int
    issues: pd.DataFrame = field(default_factory=pd.DataFrame)
    summary: dict[str, Any] = field(default_factory=dict)

    @property
    def n_issues(self) -> int:
        return int(len(self.issues))

    def to_dict(self) -> dict[str, Any]:
        return {
            "table": self.table,
            "rows": self.rows,
            "n_issues": self.n_issues,
            "summary": self.summary,
            "issues": self.issues.head(200).to_dict(orient="records"),
        }


def validate_daily(df: pd.DataFrame, code: str | None = None) -> QualityReport:
    """检查单只股票日线；返回问题类型、日期、说明。"""
    issues: list[dict[str, Any]] = []
    n = len(df)
    if n == 0:
        return QualityReport("daily", 0, pd.DataFrame(), {"empty": True})
    missing = [c for c in REQUIRED_DAILY if c not in df.columns]
    if missing:
        return QualityReport("daily", n, pd.DataFrame(), {"missing_columns": missing})

    d = df.copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    if d["date"].isna().any():
        for idx in d.index[d["date"].isna()]:
            issues.append({"type": "invalid_date", "code": code, "date": None, "detail": f"row={idx}"})
    d = d.dropna(subset=["date"]).sort_values("date")

    dup = d[d.duplicated("date", keep=False)]
    for _, row in dup.head(50).iterrows():
        issues.append({"type": "duplicate_date", "code": code, "date": row["date"].date().isoformat(), "detail": ""})
    d = d.drop_duplicates("date", keep="last")

    for col in ("open", "high", "low", "close", "volume", "amount"):
        d[col] = pd.to_numeric(d[col], errors="coerce")
        bad = d[d[col].isna() | ~np.isfinite(d[col])]
        for _, row in bad.head(30).iterrows():
            issues.append({"type": f"invalid_{col}", "code": code, "date": row["date"].date().isoformat(), "detail": ""})

    valid = d.dropna(subset=["open", "high", "low", "close", "volume", "amount"]).copy()
    if len(valid):
        bad_price = valid[(valid[["open", "high", "low", "close"]] <= 0).any(axis=1)]
        for _, row in bad_price.head(30).iterrows():
            issues.append({"type": "nonpositive_price", "code": code, "date": row["date"].date().isoformat(), "detail": ""})
        bad_ohlc = valid[
            (valid["high"] + 1e-9 < valid[["open", "close", "low"]].max(axis=1))
            | (valid["low"] - 1e-9 > valid[["open", "close", "high"]].min(axis=1))
        ]
        for _, row in bad_ohlc.head(30).iterrows():
            issues.append({"type": "ohlc_inconsistent", "code": code, "date": row["date"].date().isoformat(), "detail": ""})
        bad_vol = valid[(valid["volume"] < 0) | (valid["amount"] < 0)]
        for _, row in bad_vol.head(30).iterrows():
            issues.append({"type": "negative_volume_amount", "code": code, "date": row["date"].date().isoformat(), "detail": ""})
        zero = valid[(valid["volume"] == 0) | (valid["amount"] == 0)]
        for _, row in zero.head(30).iterrows():
            issues.append({"type": "zero_volume_or_amount", "code": code, "date": row["date"].date().isoformat(), "detail": "可能是停牌/无成交"})
        if "pct_chg" in valid.columns:
            r = pd.to_numeric(valid["pct_chg"], errors="coerce")
            extreme = valid[r.abs() > 31.0]
            for _, row in extreme.head(30).iterrows():
                issues.append({"type": "extreme_pct_chg", "code": code, "date": row["date"].date().isoformat(), "detail": f"pct_chg={row['pct_chg']}"})

    dates = valid["date"].sort_values()
    gaps = dates.diff().dt.days.dropna()
    long_gaps = int((gaps > 20).sum())  # 仅提示，不等于错误（长期停牌）
    issue_df = pd.DataFrame(issues, columns=["type", "code", "date", "detail"])
    summary = {
        "rows": int(n),
        "date_min": str(dates.min().date()) if len(dates) else None,
        "date_max": str(dates.max().date()) if len(dates) else None,
        "n_issue_rows": int(len(issue_df)),
        "issue_types": issue_df["type"].value_counts().to_dict() if len(issue_df) else {},
        "long_gaps_gt20d": long_gaps,
    }
    return QualityReport("daily", n, issue_df, summary)


def validate_universe(df: pd.DataFrame) -> QualityReport:
    issues: list[dict[str, Any]] = []
    n = len(df)
    for col in ("code", "name", "exchange", "board"):
        if col not in df.columns:
            issues.append({"type": "missing_column", "code": None, "date": None, "detail": col})
    if n and "code" in df.columns:
        dup = df[df["code"].astype(str).duplicated(keep=False)]
        for _, row in dup.head(50).iterrows():
            issues.append({"type": "duplicate_code", "code": row["code"], "date": None, "detail": row.get("name", "")})
        bad_code = df[~df["code"].astype(str).str.fullmatch(r"\d{6}")]
        for _, row in bad_code.head(50).iterrows():
            issues.append({"type": "bad_code", "code": row["code"], "date": None, "detail": ""})
    issue_df = pd.DataFrame(issues, columns=["type", "code", "date", "detail"])
    summary = {
        "rows": int(n),
        "unique_codes": int(df["code"].nunique()) if "code" in df.columns else 0,
        "by_board": df["board"].value_counts().to_dict() if "board" in df.columns else {},
        "by_exchange": df["exchange"].value_counts().to_dict() if "exchange" in df.columns else {},
        "n_issue_rows": int(len(issue_df)),
    }
    return QualityReport("universe", n, issue_df, summary)


def compare_sources(a: pd.DataFrame, b: pd.DataFrame, key: str = "date", cols: list[str] | None = None) -> pd.DataFrame:
    """按日期对齐两个数据源，返回数值差异表（用于多源交叉验证）。"""
    cols = cols or ["close", "volume", "amount"]
    left = a[[key] + [c for c in cols if c in a.columns]].copy()
    right = b[[key] + [c for c in cols if c in b.columns]].copy()
    merged = left.merge(right, on=key, suffixes=("_a", "_b"))
    rows = []
    for c in cols:
        ca, cb = f"{c}_a", f"{c}_b"
        if ca not in merged or cb not in merged:
            continue
        diff = (merged[ca] - merged[cb]).abs()
        rel = diff / merged[cb].abs().replace(0, np.nan)
        rows.append(
            {
                "field": c,
                "n": int(len(merged)),
                "n_diff_gt_1e-6": int((diff > 1e-6).sum()),
                "max_abs_diff": float(diff.max()) if len(diff) else np.nan,
                "median_rel_diff": float(rel.median()) if len(rel.dropna()) else np.nan,
            }
        )
    return pd.DataFrame(rows)
