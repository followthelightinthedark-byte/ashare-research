"""模型评估产物读取。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ARTIFACT = Path(__file__).resolve().parent / "artifacts" / "model_metrics.json"
REGISTRY = Path(__file__).resolve().parent / "artifacts" / "registry.json"


def load_backtest() -> dict[str, Any] | None:
    if not ARTIFACT.exists():
        return None
    try:
        return json.loads(ARTIFACT.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_registry() -> dict[str, Any]:
    if not REGISTRY.exists():
        return {"models": {}, "updated_at": None}
    try:
        return json.loads(REGISTRY.read_text(encoding="utf-8"))
    except Exception:
        return {"models": {}, "updated_at": None}
