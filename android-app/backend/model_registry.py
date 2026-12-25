"""轻量模型注册表（JSON），用于记录训练来源、指标、状态与产物路径。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path(__file__).resolve().parent / "artifacts" / "registry.json"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_registry(path: Path = REGISTRY_PATH) -> dict[str, Any]:
    if not path.exists():
        return {"models": {}, "updated_at": None}
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {"models": {}, "updated_at": None}
    except Exception:
        return {"models": {}, "updated_at": None}


def register_model(entry: dict[str, Any], path: Path = REGISTRY_PATH) -> dict[str, Any]:
    reg = load_registry(path)
    models = reg.setdefault("models", {})
    models[str(entry["modelId"])] = entry
    reg["updated_at"] = _now()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return entry


def list_models(path: Path = REGISTRY_PATH) -> list[dict[str, Any]]:
    return list(load_registry(path).get("models", {}).values())
