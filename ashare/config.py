from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Paths:
    data_dir: Path = PROJECT_ROOT / "data"
    output_dir: Path = PROJECT_ROOT / "outputs"

    @property
    def raw(self) -> Path:
        return self.data_dir / "raw"

    @property
    def curated(self) -> Path:
        return self.data_dir / "curated"

    def ensure(self) -> "Paths":
        for p in (self.data_dir, self.output_dir, self.raw, self.curated):
            p.mkdir(parents=True, exist_ok=True)
        return self


DEFAULT_START = "20160101"
DEFAULT_END = "20500101"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


# 东方财富沪深京 A 股列表筛选串：沪主板、科创板、深主板、创业板、北交所
FS_ALL_A = "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048"

BOARD_FS = {
    "沪主板": "m:1+t:2",
    "科创板": "m:1+t:23",
    "深主板": "m:0+t:6",
    "创业板": "m:0+t:80",
    "北交所": "m:0+t:81+s:2048",
}


# 各板块涨跌幅限制（普通股票；ST 与新股需单独判断）
LIMIT_PCT = {
    "沪主板": 10.0,
    "深主板": 10.0,
    "科创板": 20.0,
    "创业板": 20.0,
    "北交所": 30.0,
}
