from __future__ import annotations

import json
import socket
import struct
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import server  # noqa: E402
from market_data import MockMarketProvider  # noqa: E402


class TestAlphaLensApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        server.PROVIDER = MockMarketProvider(force_trading=True, seed=1)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.AlphaLensHandler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, method: str, path: str, body: dict | None = None, token: str | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read()
                return resp.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return exc.code, json.loads(raw) if raw else None

    def test_health_and_overview(self) -> None:
        status, health = self.request("GET", "/v1/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        status, ov = self.request("GET", "/v1/market/overview")
        self.assertEqual(status, 200)
        self.assertEqual(ov["marketStatus"], "trading")
        self.assertEqual(len(ov["indices"]), 5)
        self.assertEqual(ov["modelSummary"]["activeModels"], 3)
        self.assertEqual(ov["source"], "MOCK_DEMO")
        self.assertFalse(ov["stale"])

    def test_search_snapshot_bars(self) -> None:
        status, rows = self.request("GET", "/v1/stocks/search?q=%E8%8C%85%E5%8F%B0")
        self.assertEqual(status, 200)
        self.assertEqual(rows[0]["code"], "600519")
        status, snap = self.request("GET", "/v1/stocks/600519/snapshot")
        self.assertEqual(status, 200)
        self.assertGreater(snap["limitUpPrice"], snap["price"])
        self.assertLess(snap["limitDownPrice"], snap["price"])
        status, bars = self.request("GET", "/v1/stocks/600519/bars?interval=1m&limit=30")
        self.assertEqual(status, 200)
        self.assertEqual(len(bars), 30)
        self.assertIn("close", bars[0])

    def test_prediction_horizons(self) -> None:
        status, p1 = self.request("GET", "/v1/stocks/600519/prediction?horizon=1d")
        self.assertEqual(status, 200)
        self.assertEqual(p1["horizon"], "1d")
        self.assertEqual(p1["confidenceLabel"], "高")
        self.assertTrue(p1["modelVotes"])
        self.assertTrue(p1["drivers"])
        status, p5 = self.request("GET", "/v1/stocks/600519/prediction?horizon=5d")
        self.assertEqual(status, 200)
        self.assertGreater(p5["expectedReturn"]["point"], p1["expectedReturn"]["point"])
        self.assertLessEqual(p5["score"], p1["score"])
        status, missing = self.request("GET", "/v1/stocks/999999/prediction")
        self.assertEqual(status, 404)
        self.assertEqual(missing["code"], "NOT_FOUND")

    def test_rankings_filters(self) -> None:
        status, r = self.request("GET", "/v1/rankings?horizon=1d&limit=3")
        self.assertEqual(status, 200)
        self.assertEqual(len(r["items"]), 3)
        scores = [x["score"] for x in r["items"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        status, r2 = self.request("GET", "/v1/rankings?horizon=1d&board=%E7%A7%91%E5%88%9B%E6%9D%BF")
        self.assertEqual(status, 200)
        self.assertTrue(all(x["board"] == "科创板" for x in r2["items"]))
        status, r3 = self.request("GET", "/v1/rankings?horizon=1d&minConfidence=70")
        self.assertTrue(all(x["confidence"] >= 70 for x in r3["items"]))

    def test_watchlist_and_alerts(self) -> None:
        token = "test-device"
        status, w = self.request("GET", "/v1/watchlist", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(len(w), 3)
        status, added = self.request("POST", "/v1/watchlist", {"code": "688981", "group": "观察"}, token)
        self.assertEqual(status, 201)
        self.assertEqual(added["code"], "688981")
        status, w2 = self.request("GET", "/v1/watchlist", token=token)
        self.assertIn("688981", [x["code"] for x in w2])
        status, _ = self.request("DELETE", "/v1/watchlist/688981", token=token)
        self.assertEqual(status, 204)
        status, w3 = self.request("GET", "/v1/watchlist", token=token)
        self.assertNotIn("688981", [x["code"] for x in w3])
        status, alert = self.request("POST", "/v1/alerts", {"code": "600519", "type": "score_above", "threshold": 85}, token)
        self.assertEqual(status, 201)
        self.assertTrue(alert["id"])
        status, alerts = self.request("GET", "/v1/alerts", token=token)
        self.assertIn(alert["id"], [a["id"] for a in alerts])
        status, _ = self.request("DELETE", f"/v1/alerts/{alert['id']}", token=token)
        self.assertEqual(status, 204)

    def test_models_auth_ticket(self) -> None:
        status, models = self.request("GET", "/v1/models/status")
        self.assertEqual(status, 200)
        self.assertEqual(models["ensembleMethod"], "dynamic_icir_weighted_rank")
        self.assertEqual(len(models["models"]), 6)
        self.assertIn("registry", models)
        self.assertTrue(models["registry"]["models"])
        status, auth = self.request("POST", "/v1/auth/device", {"deviceId": "d1", "platform": "android"})
        self.assertEqual(status, 200)
        self.assertIn("accessToken", auth)
        status, ticket = self.request("POST", "/v1/stream/ticket", {})
        self.assertEqual(status, 200)
        self.assertIn("/v1/stream/sse", ticket["sseUrl"])

    def test_model_backtest_artifact(self) -> None:
        status, bt = self.request("GET", "/v1/models/backtest")
        self.assertEqual(status, 200)
        self.assertEqual(bt["data_source"], "SYNTHETIC_DEMO")
        self.assertIn("ridge", bt["models"])
        self.assertIn("momentum", bt["models"])
        self.assertIn("mean_ic", bt["models"]["ridge"]["ic"])

    def test_push_register_and_notification_outbox(self) -> None:
        token = "notify-device"
        status, reg = self.request("POST", "/v1/push/register", {"deviceId": "d1", "pushToken": "tok", "provider": "fcm"}, token)
        self.assertEqual(status, 200)
        self.assertTrue(reg["registered"])
        status, alert = self.request("POST", "/v1/alerts", {"code": "600519", "type": "price_above", "threshold": 1.0}, token)
        self.assertEqual(status, 201)
        status, pending = self.request("GET", "/v1/notifications/pending", token=token)
        self.assertEqual(status, 200)
        mine = [n for n in pending if n["alertId"] == alert["id"]]
        self.assertTrue(mine)
        self.assertIn("价格上破", mine[0]["title"])
        status, ack = self.request("POST", "/v1/notifications/ack", {"id": mine[0]["id"]}, token)
        self.assertEqual(status, 200)
        self.assertTrue(ack["acked"])
        status, pending2 = self.request("GET", "/v1/notifications/pending", token=token)
        self.assertNotIn(mine[0]["id"], [n["id"] for n in pending2])

    def test_personal_access_token_auth(self) -> None:
        old = server.API_TOKEN
        try:
            server.API_TOKEN = "secret-personal-token"
            status, _ = self.request("GET", "/v1/health")
            self.assertEqual(status, 200)
            status, _ = self.request("GET", "/v1/rankings?limit=1")
            self.assertEqual(status, 401)
            status, data = self.request("GET", "/v1/rankings?limit=1", token="secret-personal-token")
            self.assertEqual(status, 200)
            self.assertEqual(len(data["items"]), 1)
        finally:
            server.API_TOKEN = old

    def test_sse_first_event(self) -> None:
        with urllib.request.urlopen(self.base + "/v1/stream/sse", timeout=10) as resp:
            first = resp.readline().decode("utf-8").strip()
            second = resp.readline().decode("utf-8").strip()
        self.assertEqual(first, "event: tick")
        self.assertTrue(second.startswith("data: "))

    def test_websocket_handshake_and_first_frame(self) -> None:
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        key = "dGhlIHNhbXBsZSBub25jZQ=="
        request = (
            "GET /v1/stream HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{self.port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        sock.sendall(request.encode("ascii"))
        data = b""
        while b"\r\n\r\n" not in data:
            data += sock.recv(4096)
        head, buf = data.split(b"\r\n\r\n", 1)
        head_text = head.decode("ascii")
        self.assertIn("101", head_text.splitlines()[0])
        self.assertIn("Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", head_text)

        def read_exact(n: int) -> bytes:
            nonlocal buf
            while len(buf) < n:
                buf += sock.recv(4096)
            out, buf = buf[:n], buf[n:]
            return out

        first = read_exact(2)
        self.assertEqual(first[0] & 0x0F, 1)  # text frame
        length = first[1] & 0x7F
        if length == 126:
            length = struct.unpack(">H", read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", read_exact(8))[0]
        payload = json.loads(read_exact(length).decode("utf-8"))
        self.assertEqual(payload["type"], "tick")
        self.assertEqual(len(payload["top"]), 5)
        self.assertEqual(len(payload["quotes"]), 6)
        sock.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
