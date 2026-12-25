"""设备状态持久化（SQLite，标准库）。

保存自选、提醒、通知 outbox、推送 token 与提醒冷却时间；默认仅内存使用，传入路径即可持久化。
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class StateStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS device_state (token TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at REAL NOT NULL)"
            )
            self._conn.commit()

    def load(self, token: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT data FROM device_state WHERE token = ?", (token,)).fetchone()
        if not row:
            return None
        try:
            obj = json.loads(row[0])
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    def save(self, token: str, data: dict[str, Any]) -> None:
        raw = json.dumps(data, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                "INSERT INTO device_state(token, data, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(token) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
                (token, raw, time.time()),
            )
            self._conn.commit()

    def delete(self, token: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM device_state WHERE token = ?", (token,))
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
