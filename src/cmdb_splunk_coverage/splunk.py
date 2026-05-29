import logging
import time
import xml.etree.ElementTree as ET
from typing import Any

import requests

logger = logging.getLogger(__name__)


class SplunkError(Exception):
    pass


class SplunkClient:
    def __init__(
        self,
        base_url: str,
        username: str = "",
        password: str = "",
        token: str = "",
        timeout: int = 120,
        max_retries: int = 2,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

        if token:
            self.session.headers.update({"Authorization": f"Bearer {token}"})
        elif username and password:
            self.session.auth = (username, password)
        else:
            raise SplunkError(
                "Either token or username/password must be provided"
            )

    def _search(self, search_query: str) -> list[dict[str, Any]]:
        """Run a search job and return results."""
        sid = self._create_job(search_query)
        self._wait_for_job(sid)
        results = self._get_results(sid)
        self._delete_job(sid)
        return results

    def _create_job(self, search_query: str) -> str:
        url = f"{self.base_url}/services/search/jobs"
        data = {
            "search": search_query,
            "output_mode": "json",
            "max_count": 100000,
        }

        for attempt in range(self.max_retries):
            try:
                resp = self.session.post(
                    url, data=data, timeout=self.timeout
                )
                if resp.status_code == 401:
                    raise SplunkError("Authentication failed (401)")
                resp.raise_for_status()
                root = ET.fromstring(resp.text)
                ns = {"s": "http://dev.splunk.com/ns/rest"}
                sid = root.find(".//s:key[@name='sid']", ns)
                if sid is not None and sid.text:
                    return sid.text
                raise SplunkError("No sid in job creation response")
            except (requests.ConnectionError, requests.Timeout) as e:
                logger.warning(
                    "Attempt %d/%d failed: %s",
                    attempt + 1,
                    self.max_retries,
                    e,
                )
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)
                else:
                    raise SplunkError(f"Search job creation failed: {e}")

        raise SplunkError("Search job creation failed after retries")

    def _wait_for_job(self, sid: str) -> None:
        url = f"{self.base_url}/services/search/jobs/{sid}"
        for _ in range(60):
            resp = self.session.get(
                url, params={"output_mode": "json"}, timeout=self.timeout
            )
            resp.raise_for_status()
            data = resp.json()
            entry = data.get("entry", [{}])[0]
            content = entry.get("content", {})
            dispatch_state = content.get("dispatchState", "")
            if dispatch_state == "DONE":
                return
            if dispatch_state in ("FAILED", "CANCELED"):
                raise SplunkError(
                    f"Search job {sid} ended with state: {dispatch_state}"
                )
            time.sleep(1)
        raise SplunkError(f"Search job {sid} did not complete in 60s")

    def _get_results(self, sid: str) -> list[dict[str, Any]]:
        url = f"{self.base_url}/services/search/jobs/{sid}/results"
        params = {"output_mode": "json", "count": 100000}
        resp = self.session.get(
            url, params=params, timeout=self.timeout
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("results", [])

    def _delete_job(self, sid: str) -> None:
        url = f"{self.base_url}/services/search/jobs/{sid}"
        try:
            self.session.delete(url, timeout=30)
        except requests.RequestException:
            pass

    def check_by_hostname(self, hostname: str) -> bool:
        """Check if a hostname appears in tstats over last 7 days."""
        query = (
            f'| tstats count where index=* by host '
            f'| where host="{hostname}" '
            f'| fields host'
        )
        results = self._search(query)
        return len(results) > 0

    def check_by_ip(self, ip: str) -> bool:
        """Check if an IP appears in tstats (fallback)."""
        query = (
            f'| tstats count where index=* by host '
            f'| where host="{ip}" '
            f'| fields host'
        )
        results = self._search(query)
        return len(results) > 0

    def check_heartbeat(self, hostname: str) -> bool:
        """Check forwarder heartbeat via _internal index."""
        query = (
            f'search index=_internal source=*metrics.log '
            f'group=tcpin_connections host="{hostname}" '
            f'| head 1'
        )
        results = self._search(query)
        return len(results) > 0

    def determine_coverage(self, hostname: str, ip: str) -> str:
        """Full decision tree: hostname → IP → heartbeat → RED."""
        if self.check_by_hostname(hostname):
            return "GREEN"
        if ip and self.check_by_ip(ip):
            return "GREEN"
        if hostname and self.check_heartbeat(hostname):
            return "YELLOW"
        return "RED"
