from __future__ import annotations

import json
import logging
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable


log = logging.getLogger("ashare")


def setup_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_json(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(path: str | Path, obj: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(p)


class RateLimiter:
    """简单全局限速器：保证相邻请求至少间隔 min_interval 秒。"""

    def __init__(self, min_interval: float = 0.2):
        self.min_interval = max(0.0, float(min_interval))
        self._last = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        delta = self.min_interval - (now - self._last)
        if delta > 0:
            time.sleep(delta)
        self._last = time.monotonic()


def retry_call(
    fn: Callable[[], Any],
    *,
    retries: int = 4,
    base_sleep: float = 1.0,
    max_sleep: float = 20.0,
    exceptions: tuple[type[BaseException], ...] = (Exception,),
    label: str = "request",
) -> Any:
    last: BaseException | None = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except exceptions as exc:  # noqa: BLE001 - 下载器需要兜底并记录
            last = exc
            if attempt >= retries:
                break
            sleep_s = min(max_sleep, base_sleep * (2**attempt)) + random.uniform(0, 0.4)
            log.warning("%s failed (%s), retry %d/%d in %.1fs", label, exc, attempt + 1, retries, sleep_s)
            time.sleep(sleep_s)
    assert last is not None
    raise last


def chunks(seq: Iterable[Any], size: int) -> Iterable[list[Any]]:
    bucket: list[Any] = []
    for item in seq:
        bucket.append(item)
        if len(bucket) >= size:
            yield bucket
            bucket = []
    if bucket:
        yield bucket


def to_float(value: Any) -> float:
    """把东方财富的 '-' / '' / None 统一为 NaN，其余转 float。"""
    import math

    if value is None or value == "" or value == "-":
        return math.nan
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan
