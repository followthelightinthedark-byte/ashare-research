"""服务端推送发送器抽象与适配器。

推荐生产拓扑：
    AlphaLens outbox -> PushDispatcher -> WebhookPushSender -> 自建推送网关
    推送网关再按 provider 路由到 FCM / 华为 Push / 小米 / OPPO / vivo / 个推等。

这样 Android 端只依赖统一的通知协议，供应商 SDK/密钥不进入业务服务。
"""
from __future__ import annotations

import json
import logging
import urllib.request
from typing import Any, Protocol

log = logging.getLogger("alphalens.push")


class PushSender(Protocol):
    def send(self, token: str, provider: str, title: str, text: str, data: dict[str, Any]) -> bool: ...


class WebhookPushSender:
    """把推送请求转发给自建/第三方推送网关（HTTP JSON，Bearer 鉴权）。"""

    def __init__(self, url: str, auth_token: str = "", timeout: float = 3.0):
        self.url = url
        self.auth_token = auth_token
        self.timeout = timeout

    def send(self, token: str, provider: str, title: str, text: str, data: dict[str, Any]) -> bool:
        if not self.url or not token:
            return False
        body = json.dumps(
            {"token": token, "provider": provider, "title": title, "text": text, "data": data},
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, method="POST")
        req.add_header("Content-Type", "application/json; charset=utf-8")
        if self.auth_token:
            req.add_header("Authorization", "Bearer " + self.auth_token)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                ok = 200 <= resp.status < 300
                if not ok:
                    log.warning("push gateway returned HTTP %s", resp.status)
                return ok
        except Exception as exc:  # noqa: BLE001
            log.warning("push gateway send failed: %s", exc)
            return False


class FcmHttpV1Sender:
    """可选：直接用 FCM HTTP v1 发送（需要 google-auth + requests 与 service account）。

    未安装依赖或未配置 project_id 时返回 False，由 outbox/轮询兜底。
    """

    def __init__(self, service_account_file: str, project_id: str, timeout: float = 3.0):
        self.service_account_file = service_account_file
        self.project_id = project_id
        self.timeout = timeout
        self._session: Any = None

    def _get_session(self) -> Any:
        if self._session is not None:
            return self._session
        from google.auth.transport.requests import AuthorizedSession  # type: ignore
        from google.oauth2 import service_account  # type: ignore

        creds = service_account.Credentials.from_service_account_file(
            self.service_account_file,
            scopes=["https://www.googleapis.com/auth/firebase.messaging"],
        )
        self._session = AuthorizedSession(creds)
        return self._session

    def send(self, token: str, provider: str, title: str, text: str, data: dict[str, Any]) -> bool:
        if not token or not self.project_id:
            return False
        try:
            session = self._get_session()
            url = f"https://fcm.googleapis.com/v1/projects/{self.project_id}/messages:send"
            payload = {
                "message": {
                    "token": token,
                    "notification": {"title": title, "body": text},
                    "data": {k: str(v) for k, v in data.items()},
                }
            }
            resp = session.post(url, json=payload, timeout=self.timeout)
            return 200 <= resp.status_code < 300
        except Exception as exc:  # noqa: BLE001
            log.warning("FCM send failed: %s", exc)
            return False


class NoopPushSender:
    def send(self, token: str, provider: str, title: str, text: str, data: dict[str, Any]) -> bool:
        return False


class PushDispatcher:
    """从 outbox 取通知，调用 sender；成功则标记 pushed，避免轮询重复通知。"""

    def __init__(self, sender: PushSender):
        self.sender = sender

    def dispatch(self, token: str, provider: Any, notes: list[dict[str, Any]]) -> int:
        push_token, push_provider = provider.push_target(token)
        if not push_token:
            return 0
        sent = 0
        for note in notes:
            ok = self.sender.send(
                push_token,
                push_provider,
                note.get("title", ""),
                note.get("text", ""),
                {"notificationId": note.get("id", ""), "alertId": note.get("alertId", ""), "code": note.get("code", "")},
            )
            if ok:
                provider.mark_pushed(token, note["id"])
                sent += 1
        return sent
