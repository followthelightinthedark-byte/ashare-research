from __future__ import annotations

import sys
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from market_data import MockMarketProvider  # noqa: E402
from push_sender import PushDispatcher, WebhookPushSender  # noqa: E402


class RecordingSender:
    def __init__(self, ok: bool = True):
        self.ok = ok
        self.calls = []

    def send(self, token, provider, title, text, data):
        self.calls.append((token, provider, title, text, data))
        return self.ok


class TestPushDispatcher(unittest.TestCase):
    def _provider(self):
        p = MockMarketProvider(force_trading=True, seed=7)
        p.register_push("device-1", "d1", "push-token-1", "fcm")
        p.add_alert("device-1", "600519", "price_above", 1.0)
        return p

    def test_success_marks_pushed(self) -> None:
        p = self._provider()
        notes = p.pending_notifications("device-1")
        self.assertTrue(notes)
        sender = RecordingSender(ok=True)
        sent = PushDispatcher(sender).dispatch("device-1", p, notes)
        self.assertEqual(sent, len(notes))
        self.assertEqual(sender.calls[0][0], "push-token-1")
        self.assertEqual(sender.calls[0][1], "fcm")
        self.assertEqual(p.pending_notifications("device-1"), [])

    def test_failure_keeps_for_polling(self) -> None:
        p = self._provider()
        notes = p.pending_notifications("device-1")
        self.assertTrue(notes)
        sender = RecordingSender(ok=False)
        sent = PushDispatcher(sender).dispatch("device-1", p, notes)
        self.assertEqual(sent, 0)
        remaining = p.pending_notifications("device-1")
        self.assertTrue(any(n["id"] == notes[0]["id"] for n in remaining))

    def test_webhook_sender_payload(self) -> None:
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                received.append(json.loads(self.rfile.read(length).decode("utf-8")))
                self.send_response(200)
                self.end_headers()

            def log_message(self, fmt, *args):
                return

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            sender = WebhookPushSender(f"http://127.0.0.1:{httpd.server_address[1]}/send", "secret")
            ok = sender.send("push-token", "fcm", "标题", "正文", {"code": "600519"})
            self.assertTrue(ok)
            self.assertEqual(received[0]["token"], "push-token")
            self.assertEqual(received[0]["provider"], "fcm")
            self.assertEqual(received[0]["title"], "标题")
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
