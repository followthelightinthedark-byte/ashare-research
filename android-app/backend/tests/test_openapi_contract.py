from __future__ import annotations

import re
import unittest
from pathlib import Path

SPEC = Path(__file__).resolve().parents[2] / "docs" / "api_spec.yaml"


class TestOpenApiContract(unittest.TestCase):
    def test_implemented_paths_are_documented(self) -> None:
        text = SPEC.read_text(encoding="utf-8")
        documented = set(re.findall(r"^  (/v1/[^:]+):", text, flags=re.M))
        required = {
            "/v1/health", "/v1/auth/device", "/v1/market/overview",
            "/v1/stocks/search", "/v1/stocks/{code}/snapshot",
            "/v1/stocks/{code}/bars", "/v1/stocks/{code}/prediction",
            "/v1/rankings", "/v1/watchlist", "/v1/watchlist/{code}",
            "/v1/alerts", "/v1/alerts/{alertId}", "/v1/models/status",
            "/v1/models/backtest", "/v1/stream/ticket", "/v1/stream/sse",
            "/v1/stream", "/v1/push/register", "/v1/notifications/pending",
            "/v1/notifications/ack",
        }
        self.assertTrue(required.issubset(documented), f"missing docs: {sorted(required - documented)}")

    def test_key_schemas_exist(self) -> None:
        text = SPEC.read_text(encoding="utf-8")
        for name in ("ModelBacktest", "PushNotification", "PushRegisterRequest", "ModelCenter", "Prediction"):
            self.assertIn(f"    {name}:", text, f"schema {name} missing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
