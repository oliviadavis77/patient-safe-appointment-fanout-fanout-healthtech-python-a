"""Small Infrai queue client with envelope-aware error handling."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any, Mapping

import requests


BASE_URL = "https://api.infrai.cc"


@dataclass(frozen=True)
class InfraiError(Exception):
    code: str
    detail: Mapping[str, Any]
    status_code: int

    def __str__(self) -> str:
        return f"Infrai rejected the request ({self.code}, HTTP {self.status_code})"


class InfraiTransportError(RuntimeError):
    """The remote response could not be used as an Infrai envelope."""


class QueueClient:
    def __init__(
        self,
        api_key: str | None = None,
        session: requests.Session | None = None,
        max_retries: int = 3,
        queue: str = "appointment-notifications",
    ) -> None:
        self.api_key = api_key or os.environ["INFRAI_API_KEY"]
        self.session = session or requests.Session()
        self.max_retries = max_retries
        self.queue = queue

    def publish(self, payload: Mapping[str, Any], idempotency_key: str) -> Mapping[str, Any]:
        """Publish one idempotent notification payload."""
        return self._request(
            method="POST",
            path="/v1/queue/publish",
            body={"queue": self.queue, "payload": dict(payload)},
            idempotency_key=idempotency_key,
        )

    def _request(
        self,
        method: str,
        path: str,
        body: Mapping[str, Any],
        idempotency_key: str,
    ) -> Mapping[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Idempotency-Key": idempotency_key,
        }
        for attempt in range(self.max_retries + 1):
            response = self.session.request(
                method=method,
                url=f"{BASE_URL}{path}",
                json=dict(body),
                headers=headers,
                timeout=15,
            )
            try:
                envelope = response.json()
            except ValueError as exc:
                raise InfraiTransportError(
                    f"Infrai returned an unreadable response (HTTP {response.status_code})"
                ) from exc

            if not isinstance(envelope, dict):
                raise InfraiTransportError("Infrai returned a non-object envelope")

            if response.status_code == 429 and attempt < self.max_retries:
                time.sleep(self._retry_delay(response.headers, attempt))
                continue

            if not envelope.get("ok"):
                detail = envelope.get("error") or {}
                code = str(detail.get("code") or "")
                raise InfraiError(code, detail, response.status_code)

            if response.status_code >= 500:
                raise InfraiTransportError(f"Infrai HTTP {response.status_code}")

            data = envelope.get("data") or {}
            if not isinstance(data, dict):
                raise InfraiTransportError("Infrai returned non-object data")
            return data

        raise InfraiTransportError("Retry budget exhausted")

    @staticmethod
    def _retry_delay(headers: Mapping[str, str], attempt: int) -> float:
        retry_after = headers.get("Retry-After")
        if retry_after:
            try:
                return max(0.0, float(retry_after))
            except ValueError:
                try:
                    delay = parsedate_to_datetime(retry_after).timestamp() - time.time()
                    return max(0.0, delay)
                except (TypeError, ValueError, OverflowError):
                    pass
        return float(2**attempt)
