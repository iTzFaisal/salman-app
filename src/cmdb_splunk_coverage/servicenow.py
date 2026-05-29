import logging
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)


class ServiceNowError(Exception):
    pass


class ServiceNowClient:
    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        timeout: int = 60,
        max_retries: int = 3,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.auth = (username, password)
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.auth = self.auth
        self.session.headers.update({"Accept": "application/json"})

    def _request(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        last_error: Exception | None = None

        for attempt in range(self.max_retries):
            try:
                resp = self.session.get(
                    url, params=params, timeout=self.timeout
                )
                if resp.status_code == 401:
                    raise ServiceNowError("Authentication failed (401)")
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After", "30"))
                    logger.warning(
                        "Rate limited, retrying after %ds", retry_after
                    )
                    time.sleep(retry_after)
                    last_error = ServiceNowError(
                        f"Rate limited after {self.max_retries} retries"
                    )
                    continue
                resp.raise_for_status()
                return resp.json()
            except requests.ConnectionError as e:
                last_error = ServiceNowError(
                    f"Unreachable API at {url}: {e}"
                )
            except requests.Timeout as e:
                last_error = ServiceNowError(
                    f"Request timed out ({self.timeout}s): {e}"
                )
            except requests.HTTPError as e:
                last_error = ServiceNowError(
                    f"HTTP error {e.response.status_code}: {e}"
                )
            logger.warning(
                "Attempt %d/%d failed: %s", attempt + 1, self.max_retries, last_error
            )
            if attempt < self.max_retries - 1:
                time.sleep(2 ** attempt)

        raise last_error  # type: ignore[misc]

    def fetch_all_cis(self) -> list[dict[str, Any]]:
        """Paginated fetch of all CI classes from CMDB instances."""
        all_records: list[dict[str, Any]] = []
        offset = 0
        limit = 1000

        while True:
            data = self._request("/api/now/cmdb/instances", {
                "sysparm_limit": limit,
                "sysparm_offset": offset,
            })
            result = data.get("result", {})
            records = result if isinstance(result, list) else result.get("records", result.get("items", []))
            if not records:
                break
            all_records.extend(records)
            if len(records) < limit:
                break
            offset += limit

        logger.info("Fetched %d CI records from ServiceNow", len(all_records))
        return all_records

    @staticmethod
    def map_ci(record: dict[str, Any]) -> dict[str, str]:
        """Map a CMDB record to our asset model."""
        return {
            "ip": (record.get("ip_address") or record.get("ip") or "").strip(),
            "hostname": (
                record.get("name")
                or record.get("host_name")
                or record.get("fqdn")
                or ""
            ).strip(),
            "ci_class": (record.get("sys_class_name") or "").strip(),
            "ci_name": (record.get("name") or record.get("ci_name") or "").strip(),
        }
