import logging
import time
from typing import Any

import requests

logger = logging.getLogger("econpulse.collectors")


class HTTPClient:
    def __init__(self, timeout: float = 15.0, max_retries: int = 3):
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()

    def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self.timeout,
                )
                if response.status_code == 429:
                    raise requests.HTTPError("API request quota exceeded", response=response)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise ValueError("API response must be a JSON object")
                return payload
            except (requests.Timeout, requests.ConnectionError):
                if attempt == self.max_retries:
                    logger.exception("HTTP request failed after %s attempts: %s", attempt, url)
                    raise
                delay = 2 ** (attempt - 1)
                logger.warning("Request retry %s/%s in %ss: %s", attempt, self.max_retries, delay, url)
                time.sleep(delay)
            except requests.HTTPError:
                raise
            except ValueError:
                raise
        raise RuntimeError("Unreachable retry loop")
