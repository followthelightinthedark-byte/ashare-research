"""AlphaLens MVP 本地后端（Python 标准库，无第三方依赖）。

运行：
    python backend/server.py --port 8000

说明：
- 这是 MOCK 数据 MVP，用于打通 Android/原型/接口契约；
- 生产环境需接入授权行情/财务/新闻数据与真实模型服务；
- 鉴权为演示级：无 Bearer token 时使用 demo 用户，不用于生产。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import logging
import os
import re
import struct
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from market_data import MockMarketProvider, now_iso
from model_service import load_backtest
from push_sender import FcmHttpV1Sender, PushDispatcher, WebhookPushSender

log = logging.getLogger("alphalens.backend")

PROVIDER: MockMarketProvider | None = None
PUSH_DISPATCHER: PushDispatcher | None = None
API_TOKEN: str = os.environ.get("ALPHALENS_API_TOKEN", "").strip()


class AlphaLensHandler(BaseHTTPRequestHandler):
    server_version = "AlphaLensMock/1.0"
    protocol_version = "HTTP/1.1"
    WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    # ---------- 基础设施 ----------
    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")

    def _send_json(self, obj: Any, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, code: str, message: str) -> None:
        self._send_json({"code": code, "message": message, "traceId": uuid.uuid4().hex[:12]}, status)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 1_000_000))
        try:
            obj = json.loads(raw.decode("utf-8"))
            return obj if isinstance(obj, dict) else {}
        except (ValueError, UnicodeDecodeError):
            return {}

    def _token(self) -> str:
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
            if token:
                return token
        return "demo"

    def _provider(self) -> MockMarketProvider:
        assert PROVIDER is not None
        return PROVIDER

    def _authorized(self) -> bool:
        if not API_TOKEN:
            return True
        return self._token() == API_TOKEN

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        log.info("%s - %s", self.address_string(), fmt % args)

    # ---------- HTTP 方法 ----------
    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        q = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
        p = self._provider()

        if path == "/":
            return self._send_json({"name": "AlphaLens Mock API", "version": "0.1.0", "docs": "/v1/health", "note": "MOCK_DEMO data; not investment advice"})
        if path == "/v1/health":
            return self._send_json({"status": "ok", "asOf": now_iso(), "source": "MOCK_DEMO"})
        if not self._authorized():
            return self._error(401, "UNAUTHORIZED", "invalid or missing personal access token")
        if path == "/v1/market/overview":
            return self._send_json(p.overview())
        if path == "/v1/stocks/search":
            return self._send_json(p.search(q.get("q", ""), int(q.get("limit", 20))))
        if path == "/v1/rankings":
            try:
                limit = max(1, min(200, int(q.get("limit", 50))))
                min_conf = max(0, min(100, int(q.get("minConfidence", 0))))
            except ValueError:
                return self._error(400, "BAD_REQUEST", "limit/minConfidence must be integer")
            return self._send_json(p.rankings(q.get("horizon", "1d"), limit, q.get("board", "all"), min_conf))
        if path == "/v1/models/status":
            return self._send_json(p.models())
        if path == "/v1/models/backtest":
            artifact = load_backtest()
            return self._send_json(artifact if artifact is not None else {"error": "no backtest artifact; run backend/train_model.py"})
        if path == "/v1/watchlist":
            return self._send_json(p.watchlist(self._token()))
        if path == "/v1/alerts":
            return self._send_json(p.alerts(self._token()))
        if path == "/v1/notifications/pending":
            token = self._token()
            notes = p.pending_notifications(token)
            if PUSH_DISPATCHER is not None and notes:
                PUSH_DISPATCHER.dispatch(token, p, notes)
                notes = p.pending_notifications(token)
            return self._send_json(notes)
        if path == "/v1/stream/sse":
            return self._sse()
        if path == "/v1/stream":
            return self._ws()

        m = re.fullmatch(r"/v1/stocks/(\d{6})/(snapshot|bars|prediction)", path)
        if m:
            code, action = m.group(1), m.group(2)
            if action == "snapshot":
                obj = p.snapshot(code)
                return self._send_json(obj) if obj else self._error(404, "NOT_FOUND", f"stock {code} not found")
            if action == "bars":
                try:
                    limit = max(1, min(1000, int(q.get("limit", 240))))
                except ValueError:
                    return self._error(400, "BAD_REQUEST", "limit must be integer")
                obj = p.bars(code, q.get("interval", "1m"), limit)
                return self._send_json(obj) if obj is not None else self._error(404, "NOT_FOUND", f"stock {code} not found")
            if action == "prediction":
                obj = p.prediction(code, q.get("horizon", "1d"))
                return self._send_json(obj) if obj else self._error(404, "NOT_FOUND", f"stock {code} not found")

        return self._error(404, "NOT_FOUND", f"unknown path: {path}")

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        body = self._read_json()
        p = self._provider()
        token = self._token()

        if not self._authorized():
            return self._error(401, "UNAUTHORIZED", "invalid or missing personal access token")

        if path == "/v1/auth/device":
            return self._send_json({
                "accessToken": "demo." + uuid.uuid4().hex,
                "refreshToken": "demo-refresh." + uuid.uuid4().hex,
                "expiresIn": 3600,
                "userId": "demo-" + uuid.uuid4().hex[:8],
            })
        if path == "/v1/stream/ticket":
            host = self.headers.get("Host", "127.0.0.1:8000")
            ticket = uuid.uuid4().hex
            return self._send_json({
                "ticket": ticket,
                "wsUrl": f"ws://{host}/v1/stream?ticket={ticket}",
                "sseUrl": f"http://{host}/v1/stream/sse",
                "expiresIn": 60,
                "topics": ["market", "rankings", "quotes"],
            })
        if path == "/v1/watchlist":
            code = str(body.get("code", "")).zfill(6)
            obj = p.add_watch(token, code, str(body.get("group", "默认")))
            return self._send_json(obj, 201) if obj else self._error(404, "NOT_FOUND", f"stock {code} not found")
        if path == "/v1/alerts":
            code = str(body.get("code", "")).zfill(6)
            alert_type = str(body.get("type", "price_above"))
            threshold = body.get("threshold")
            if p.snapshot(code) is None:
                return self._error(404, "NOT_FOUND", f"stock {code} not found")
            return self._send_json(p.add_alert(token, code, alert_type, threshold), 201)
        if path == "/v1/push/register":
            return self._send_json(p.register_push(token, str(body.get("deviceId", "")), str(body.get("pushToken", "")), str(body.get("provider", ""))))
        if path == "/v1/notifications/ack":
            p.ack_notification(token, str(body.get("id", "")))
            return self._send_json({"acked": True})

        return self._error(404, "NOT_FOUND", f"unknown path: {path}")

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        p = self._provider()
        token = self._token()
        if not self._authorized():
            return self._error(401, "UNAUTHORIZED", "invalid or missing personal access token")
        m = re.fullmatch(r"/v1/watchlist/(\d{6})", path)
        if m:
            p.remove_watch(token, m.group(1))
            self.send_response(204)
            self._cors()
            self.end_headers()
            return
        m = re.fullmatch(r"/v1/alerts/([^/]+)", path)
        if m:
            p.remove_alert(token, m.group(1))
            self.send_response(204)
            self._cors()
            self.end_headers()
            return
        return self._error(404, "NOT_FOUND", f"unknown path: {path}")

    # ---------- SSE ----------
    def _tick_payload(self, seq: int) -> dict[str, Any]:
        p = self._provider()
        return {
            "type": "tick",
            "seq": seq,
            "asOf": now_iso(),
            "market": p.overview(),
            "top": p.rankings("1d", 5, "all", 0)["items"],
            "quotes": p.quotes(),
        }

    def _sse(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self._cors()
        self.end_headers()
        try:
            for i in range(120):
                payload = self._tick_payload(i)
                msg = "event: tick\ndata: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
                self.wfile.write(msg.encode("utf-8"))
                self.wfile.flush()
                time.sleep(3)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    # ---------- WebSocket（标准库最小实现，仅服务端推送文本帧） ----------
    @staticmethod
    def _ws_frame(text: str) -> bytes:
        data = text.encode("utf-8")
        header = bytearray([0x81])  # FIN + text frame
        n = len(data)
        if n < 126:
            header.append(n)
        elif n < 65536:
            header.append(126)
            header.extend(struct.pack(">H", n))
        else:
            header.append(127)
            header.extend(struct.pack(">Q", n))
        return bytes(header) + data

    def _ws(self) -> None:
        key = self.headers.get("Sec-WebSocket-Key")
        upgrade = self.headers.get("Upgrade", "").lower()
        if upgrade != "websocket" or not key:
            self.send_response(426)
            self.send_header("Upgrade", "websocket")
            self.send_header("Content-Length", "0")
            self._cors()
            self.end_headers()
            return
        accept = base64.b64encode(hashlib.sha1((key + self.WS_GUID).encode("ascii")).digest()).decode("ascii")
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.close_connection = True
        try:
            for i in range(120):
                payload = self._tick_payload(i)
                self.connection.sendall(self._ws_frame(json.dumps(payload, ensure_ascii=False)))
                time.sleep(3)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return


def run(
    host: str = "127.0.0.1",
    port: int = 8000,
    force_trading: bool = True,
    provider: str = "mock",
    push_gateway: str = "",
    push_token: str = "",
    fcm_service_account: str = "",
    fcm_project_id: str = "",
    state_db: str = "",
) -> None:
    global PROVIDER, PUSH_DISPATCHER
    if provider == "eastmoney":
        from live_provider import LiveEastMoneyProvider

        PROVIDER = LiveEastMoneyProvider(force_trading=force_trading, state_db=state_db or None)
        log.info("provider=EASTMONEY_LIVE (public snapshot adapter; mock predictions with live price adjustment)")
    elif provider == "quant":
        from quant_provider import QuantMarketProvider

        PROVIDER = QuantMarketProvider(force_trading=force_trading, state_db=state_db or None)
        log.info("provider=QUANT (real features + Ridge/momentum on history; fallback to mock if unavailable)")
    else:
        PROVIDER = MockMarketProvider(force_trading=force_trading, state_db=state_db or None)
    if fcm_service_account and fcm_project_id:
        PUSH_DISPATCHER = PushDispatcher(FcmHttpV1Sender(fcm_service_account, fcm_project_id))
        log.info("push sender=FCM HTTP v1 (project=%s)", fcm_project_id)
    elif push_gateway:
        PUSH_DISPATCHER = PushDispatcher(WebhookPushSender(push_gateway, push_token))
        log.info("push sender=Webhook gateway")
    else:
        PUSH_DISPATCHER = None
        log.info("push sender=disabled (outbox polling fallback)")
    httpd = ThreadingHTTPServer((host, port), AlphaLensHandler)
    httpd.daemon_threads = True
    log.info("AlphaLens Mock API listening on http://%s:%d (source=MOCK_DEMO)", host, port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log.info("shutting down")
    finally:
        httpd.server_close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--real-clock", action="store_true", help="使用真实北京时间判断市场状态（默认演示模式为交易中）")
    parser.add_argument("--provider", choices=["mock", "eastmoney", "quant"], default="mock", help="行情提供器：mock / eastmoney 公开快照 / quant 真实特征+Ridge/动量（不可用时自动降级）")
    parser.add_argument("--push-gateway", default="", help="推送网关 URL；设置后 outbox 会尝试 HTTP 推送，成功则不再由轮询返回")
    parser.add_argument("--push-token", default="", help="推送网关 Bearer token")
    parser.add_argument("--fcm-service-account", default="", help="可选：FCM HTTP v1 service account JSON 文件")
    parser.add_argument("--fcm-project-id", default="", help="可选：FCM project id")
    parser.add_argument("--state-db", default="", help="可选：SQLite 路径（持久化自选/提醒/通知 outbox/推送 token）")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    run(
        args.host, args.port, force_trading=not args.real_clock, provider=args.provider,
        push_gateway=args.push_gateway, push_token=args.push_token,
        fcm_service_account=args.fcm_service_account, fcm_project_id=args.fcm_project_id,
        state_db=args.state_db,
    )


if __name__ == "__main__":
    main()
