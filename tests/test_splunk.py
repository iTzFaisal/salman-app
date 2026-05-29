import pytest
import requests
import xml.etree.ElementTree as ET

from cmdb_splunk_coverage.splunk import SplunkClient, SplunkError


SID = "1234567890.1"


def _job_creation_response():
    return """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>SearchJob</title>
    <content type="text/xml">
      <s:key name="sid" xmlns:s="http://dev.splunk.com/ns/rest">{}</s:key>
    </content>
  </entry>
</feed>""".format(SID)


def _job_status_response(state="DONE"):
    return {
        "entry": [{"content": {"dispatchState": state}}],
    }


def _results_response(results_data):
    return {"results": results_data}


@pytest.fixture
def token_client():
    return SplunkClient(
        base_url="https://splunk:8089",
        token="test-token",
        timeout=5,
        max_retries=1,
    )


@pytest.fixture
def basic_client():
    return SplunkClient(
        base_url="https://splunk:8089",
        username="admin",
        password="pass",
        timeout=5,
        max_retries=1,
    )


class TestInit:
    def test_token_auth(self, token_client):
        assert token_client.session.headers["Authorization"] == "Bearer test-token"

    def test_basic_auth(self, basic_client):
        assert basic_client.session.auth == ("admin", "pass")

    def test_no_auth_raises(self):
        with pytest.raises(SplunkError, match="token or username"):
            SplunkClient(base_url="https://splunk:8089")


class TestCheckByHostname:
    def test_hostname_found(self, token_client, requests_mock):
        # Job creation
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        # Job status
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        # Results
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_response([{"host": "web-01"}]),
        )
        # Job delete
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.check_by_hostname("web-01") is True

    def test_hostname_not_found(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_response([]),
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.check_by_hostname("unknown") is False


class TestCheckByIP:
    def test_ip_found(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_response([{"host": "10.0.0.1"}]),
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.check_by_ip("10.0.0.1") is True

    def test_ip_not_found(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_response([]),
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.check_by_ip("10.0.0.99") is False


class TestCheckHeartbeat:
    def test_heartbeat_detected(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_response([{"host": "web-01"}]),
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.check_heartbeat("web-01") is True

    def test_heartbeat_not_detected(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_response([]),
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.check_heartbeat("dead-host") is False


class TestDetermineCoverage:
    def test_green_by_hostname(self, token_client, requests_mock):
        # check_by_hostname succeeds
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_response([{"host": "web-01"}]),
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.determine_coverage("web-01", "10.0.0.1") == "GREEN"

    def test_green_by_ip_fallback(self, token_client, requests_mock):
        calls = 0

        def _post_matcher(request, context):
            nonlocal calls
            calls += 1
            return _job_creation_response()

        def _results_matcher(request, context):
            nonlocal calls
            if calls == 1:
                return _results_response([])
            return _results_response([{"host": "10.0.0.1"}])

        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_post_matcher,
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_matcher,
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.determine_coverage("web-01", "10.0.0.1") == "GREEN"

    def test_yellow_by_heartbeat(self, token_client, requests_mock):
        calls = 0

        def _post_matcher(request, context):
            nonlocal calls
            calls += 1
            return _job_creation_response()

        def _results_matcher(request, context):
            nonlocal calls
            if calls <= 2:
                return _results_response([])
            return _results_response([{"host": "web-01"}])

        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_post_matcher,
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_matcher,
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.determine_coverage("web-01", "10.0.0.1") == "YELLOW"

    def test_red_no_coverage(self, token_client, requests_mock):
        def _results_matcher(request, context):
            return _results_response([])

        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("DONE"),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}/results",
            json=_results_matcher,
        )
        requests_mock.delete(
            f"https://splunk:8089/services/search/jobs/{SID}",
            status_code=204,
        )

        assert token_client.determine_coverage("web-01", "10.0.0.1") == "RED"


class TestJobErrors:
    def test_auth_failure(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            status_code=401,
        )
        with pytest.raises(SplunkError, match="Authentication failed"):
            token_client.check_by_hostname("web-01")

    def test_connection_error(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            exc=requests.ConnectionError("Connection refused"),
        )
        with pytest.raises(SplunkError, match="Search job creation failed"):
            token_client.check_by_hostname("web-01")

    def test_job_failed_state(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json=_job_status_response("FAILED"),
        )
        with pytest.raises(SplunkError, match="FAILED"):
            token_client.check_by_hostname("web-01")

    def test_job_timeout(self, token_client, requests_mock):
        requests_mock.post(
            "https://splunk:8089/services/search/jobs",
            text=_job_creation_response(),
        )
        requests_mock.get(
            f"https://splunk:8089/services/search/jobs/{SID}",
            json={"entry": [{"content": {"dispatchState": "QUEUED"}}]},
        )
        with pytest.raises(SplunkError, match="did not complete"):
            token_client.check_by_hostname("web-01")
