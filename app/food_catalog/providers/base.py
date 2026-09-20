"""Small provider contract and bounded HTTP retry behavior."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Iterator
import time
from typing import Any

import httpx

from app.food_catalog.schemas import NormalizedFood


class CatalogProvider(ABC):
    name: str

    @abstractmethod
    def fetch(self, *, limit: int, **options: Any) -> Iterable[NormalizedFood]:
        """Yield at most ``limit`` normalized records."""


class RetryingHTTPProvider(CatalogProvider):
    retry_statuses = {429, 500, 502, 503, 504}

    def __init__(
        self,
        *,
        timeout_seconds: int = 15,
        max_attempts: int = 3,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max(1, max_attempts)
        self.transport = transport
        self.sleep = sleep
        self.errors: list[str] = []
        self.fetched_count = 0

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        with httpx.Client(timeout=self.timeout_seconds, transport=self.transport) as client:
            for attempt in range(self.max_attempts):
                try:
                    response = client.request(method, url, **kwargs)
                    if response.status_code not in self.retry_statuses:
                        response.raise_for_status()
                        return response
                    response.raise_for_status()
                except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError):
                    if attempt + 1 == self.max_attempts:
                        raise
                    retry_after = response.headers.get("Retry-After") if "response" in locals() else None
                    delay = min(float(retry_after), 30.0) if retry_after and retry_after.isdigit() else min(0.5 * 2**attempt, 4.0)
                    self.sleep(delay)
        raise RuntimeError("HTTP retry loop exited unexpectedly")


def bounded(items: Iterable[NormalizedFood], limit: int) -> Iterator[NormalizedFood]:
    for index, item in enumerate(items):
        if index >= limit:
            break
        yield item
