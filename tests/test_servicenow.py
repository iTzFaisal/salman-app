import pytest
import requests

from cmdb_splunk_coverage.servicenow import ServiceNowClient, ServiceNowError


@pytest.fixture
def client():
    return ServiceNowClient(
        base_url="https://test.service-now.com",
        username="admin",
        password="pass",
        max_retries=1,
        timeout=5,
    )


def single_page_response():
    return {
        "result": [
            {
                "ip_address": "10.0.0.1",
                "name": "host-01",
                "sys_class_name": "cmdb_ci_server",
            },
            {
                "ip_address": "10.0.0.2",
                "name": "host-02",
                "sys_class_name": "cmdb_ci_network",
            },
        ]
    }


def multi_page_responses():
    return [
        {
            "result": [
                {"ip_address": "10.0.0.1", "name": "host-01", "sys_class_name": "cmdb_ci_server"}
            ]
        },
        {
            "result": [
                {"ip_address": "10.0.0.2", "name": "host-02", "sys_class_name": "cmdb_ci_network"}
            ]
        },
    ]


class TestInit:
    def test_client_initialization(self, client):
        assert client.base_url == "https://test.service-now.com"
        assert client.auth == ("admin", "pass")
        assert client.max_retries == 1


class TestFetchAllCIs:
    def test_fetch_all_cis_single_page(self, client, requests_mock):
        requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            json=single_page_response(),
        )
        cis = client.fetch_all_cis()
        assert len(cis) == 2
        assert cis[0]["ip_address"] == "10.0.0.1"

    def test_fetch_all_cis_multi_page(self, client, requests_mock):
        call_count = 0

        def callback(request, context):
            nonlocal call_count
            call_count += 1
            context.status_code = 200
            if call_count == 1:
                # Return full page to trigger next request
                return {"result": [{"ip_address": f"10.0.0.{i}", "name": f"h{i}"} for i in range(1000)]}
            return {"result": [{"ip_address": "10.0.0.1000", "name": "h1000"}]}

        requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            json=callback,
        )
        cis = client.fetch_all_cis()
        assert len(cis) == 1001
        assert call_count == 2

    def test_fetch_all_cis_empty_result(self, client, requests_mock):
        requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            json={"result": []},
        )
        cis = client.fetch_all_cis()
        assert cis == []

    def test_fetch_all_cis_no_result_key(self, client, requests_mock):
        requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            json={},
        )
        cis = client.fetch_all_cis()
        assert cis == []


class TestErrors:
    def test_401_authentication_error(self, client, requests_mock):
        requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            status_code=401,
        )
        with pytest.raises(ServiceNowError, match="Authentication failed"):
            client.fetch_all_cis()

    def test_429_rate_limiting(self, client, requests_mock):
        adapter = requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            status_code=429,
            headers={"Retry-After": "1"},
        )

        with pytest.raises(ServiceNowError):
            client.fetch_all_cis()
        assert adapter.call_count >= 1

    def test_connection_error(self, client, requests_mock):
        requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            exc=requests.ConnectionError("Connection refused"),
        )
        with pytest.raises(ServiceNowError, match="Unreachable"):
            client.fetch_all_cis()

    def test_timeout(self, client, requests_mock):
        requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            exc=requests.Timeout("Timed out"),
        )
        with pytest.raises(ServiceNowError, match="timed out"):
            client.fetch_all_cis()

    def test_http_500(self, client, requests_mock):
        requests_mock.get(
            "https://test.service-now.com/api/now/cmdb/instances",
            status_code=500,
        )
        with pytest.raises(ServiceNowError, match="HTTP error 500"):
            client.fetch_all_cis()


class TestMapCI:
    def test_map_standard_ci(self):
        record = {
            "ip_address": "10.0.0.1",
            "name": "host-01.example.com",
            "sys_class_name": "cmdb_ci_server",
        }
        mapped = ServiceNowClient.map_ci(record)
        assert mapped["ip"] == "10.0.0.1"
        assert mapped["hostname"] == "host-01.example.com"
        assert mapped["ci_class"] == "cmdb_ci_server"
        assert mapped["ci_name"] == "host-01.example.com"

    def test_map_ci_with_alternate_fields(self):
        record = {
            "ip": "10.0.0.2",
            "host_name": "host-02",
            "sys_class_name": "cmdb_ci_network",
            "ci_name": "Net Switch 02",
        }
        mapped = ServiceNowClient.map_ci(record)
        assert mapped["ip"] == "10.0.0.2"
        assert mapped["hostname"] == "host-02"
        assert mapped["ci_class"] == "cmdb_ci_network"
        assert mapped["ci_name"] == "Net Switch 02"

    def test_map_ci_empty_fields(self):
        record = {}
        mapped = ServiceNowClient.map_ci(record)
        assert mapped["ip"] == ""
        assert mapped["hostname"] == ""
        assert mapped["ci_class"] == ""
        assert mapped["ci_name"] == ""

    def test_map_ci_strips_whitespace(self):
        record = {
            "ip_address": "  10.0.0.1  ",
            "name": "  host-01  ",
            "sys_class_name": "  cmdb_ci_server  ",
        }
        mapped = ServiceNowClient.map_ci(record)
        assert mapped["ip"] == "10.0.0.1"
        assert mapped["hostname"] == "host-01"
        assert mapped["ci_class"] == "cmdb_ci_server"
