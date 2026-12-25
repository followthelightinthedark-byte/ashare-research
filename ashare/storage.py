"""分层存储：raw（原始）/ curated（特征面板），CSV.gz 分区，原子替换。"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd

from .utils import ensure_dir, utc_now, write_json

log = logging.getLogger("ashare.storage")


@dataclass
class DataStore:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        ensure_dir(self.root)

    # ---------- 路径 ----------
    @property
    def universe_dir(self) -> Path:
        return ensure_dir(self.root / "raw" / "universe")

    @property
    def daily_dir(self) -> Path:
        return ensure_dir(self.root / "raw" / "daily")

    @property
    def akshare_dir(self) -> Path:
        return ensure_dir(self.root / "raw" / "akshare")

    @property
    def panel_dir(self) -> Path:
        return ensure_dir(self.root / "curated" / "panel")

    @property
    def manifest_path(self) -> Path:
        return self.root / "manifest.json"

    # ---------- 证券主数据 ----------
    def save_universe(self, df: pd.DataFrame, snapshot_date: str) -> Path:
        path = self.universe_dir / f"universe_{snapshot_date}.csv.gz"
        _atomic_to_csv(df, path)
        _atomic_to_csv(df, self.universe_dir / "latest.csv.gz")
        self._update_manifest("universe", {"snapshot_date": snapshot_date, "rows": int(len(df)), "path": str(path)})
        return path

    def load_universe(self, snapshot_date: str | None = None) -> pd.DataFrame:
        path = self.universe_dir / (f"universe_{snapshot_date}.csv.gz" if snapshot_date else "latest.csv.gz")
        if not path.exists():
            raise FileNotFoundError(f"universe snapshot not found: {path}")
        return pd.read_csv(path, dtype={"code": str, "secid": str, "exchange": str, "board": str})

    # ---------- 日线 ----------
    def daily_path(self, code: str, layer: str = "raw") -> Path:
        base = self.daily_dir if layer == "raw" else ensure_dir(self.root / layer / "daily")
        return base / f"{str(code).zfill(6)}.csv.gz"

    def upsert_daily(self, code: str, df: pd.DataFrame, layer: str = "raw") -> Path:
        path = self.daily_path(code, layer=layer)
        if path.exists():
            old = pd.read_csv(path, dtype={"code": str})
            merged = pd.concat([old, df], ignore_index=True)
        else:
            merged = df.copy()
        merged["date"] = pd.to_datetime(merged["date"], errors="coerce").dt.strftime("%Y-%m-%d")
        merged["code"] = str(code).zfill(6)
        merged = merged.dropna(subset=["date"]).drop_duplicates(["code", "date"], keep="last")
        merged = merged.sort_values("date").reset_index(drop=True)
        _atomic_to_csv(merged, path)
        return path

    def load_daily(self, code: str, layer: str = "raw") -> pd.DataFrame:
        path = self.daily_path(code, layer=layer)
        if not path.exists():
            raise FileNotFoundError(path)
        return pd.read_csv(path, dtype={"code": str})

    def list_daily_codes(self, layer: str = "raw") -> list[str]:
        base = self.daily_dir if layer == "raw" else self.root / layer / "daily"
        if not base.exists():
            return []
        return sorted(p.name.split(".")[0] for p in base.glob("*.csv.gz"))

    # ---------- 面板 ----------
    def save_panel(self, df: pd.DataFrame, name: str = "features", partition_by_year: bool = True) -> list[Path]:
        """按年分区保存面板，避免单文件过大；返回生成的文件列表。"""
        out_dir = ensure_dir(self.panel_dir / name)
        if not partition_by_year or "date" not in df.columns:
            path = out_dir / "part.csv.gz"
            _atomic_to_csv(df, path)
            return [path]
        years = pd.to_datetime(df["date"], errors="coerce").dt.year
        paths: list[Path] = []
        for year, part in df.groupby(years, sort=True):
            if pd.isna(year):
                continue
            path = out_dir / f"year={int(year)}.csv.gz"
            _atomic_to_csv(part.reset_index(drop=True), path)
            paths.append(path)
        self._update_manifest(f"panel_{name}", {"rows": int(len(df)), "parts": len(paths), "updated_at": utc_now()})
        return paths

    def load_panel(self, name: str = "features", years: Iterable[int] | None = None) -> pd.DataFrame:
        out_dir = self.panel_dir / name
        if not out_dir.exists():
            raise FileNotFoundError(out_dir)
        year_set = {int(y) for y in years} if years else None
        parts: list[pd.DataFrame] = []
        for path in sorted(out_dir.glob("*.csv.gz")):
            if path.name.startswith("year=") and year_set is not None:
                y = int(path.name.split("=")[1].split(".")[0])
                if y not in year_set:
                    continue
            parts.append(pd.read_csv(path, dtype={"code": str}))
        if not parts:
            raise FileNotFoundError(f"no panel parts under {out_dir}")
        df = pd.concat(parts, ignore_index=True)
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
            df = df.sort_values(["date", "code"]).reset_index(drop=True)
        return df

    # ---------- manifest ----------
    def _update_manifest(self, key: str, value: dict) -> None:
        from .utils import read_json

        manifest = read_json(self.manifest_path, default={}) or {}
        manifest[key] = value
        manifest["updated_at"] = utc_now()
        write_json(self.manifest_path, manifest)


def _atomic_to_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    df.to_csv(tmp, index=False, compression="gzip")
    tmp.replace(path)
