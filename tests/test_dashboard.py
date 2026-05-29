import pytest
from flask import Flask

from cmdb_splunk_coverage.dashboard import Dashboard


@pytest.fixture
def db():
    """A real in-memory Database populated with test data."""
    from cmdb_splunk_coverage.db import Database
    d = Database(":memory:")
    d.initialize()

    # Insert some assets of varying statuses
    assets = [
        ("10.0.0.1", "web-01", "cmdb_ci_server", "Web 01", "GREEN", "2025-01-01T00:00:00"),
        ("10.0.0.2", "web-02", "cmdb_ci_server", "Web 02", "YELLOW", "2025-01-02T00:00:00"),
        ("10.0.0.3", "db-01", "cmdb_ci_database", "DB 01", "RED", None),
        ("10.0.0.4", "net-01", "cmdb_ci_network", "Net 01", "GRAY", None),
        ("10.0.0.5", "web-03", "cmdb_ci_server", "Web 03", "GREEN", "2025-01-03T00:00:00"),
    ]
    for ip, hostname, ci_class, ci_name, status, last_seen in assets:
        d.upsert_asset(ip, hostname, ci_class, ci_name)
        d.update_status(ip, status, last_seen)

    # Insert some alerts
    d.insert_alert("10.0.0.3", "db-01")
    d.insert_alert("10.0.0.4", "net-01")

    return d


@pytest.fixture
def client(db):
    app = Flask(__name__)
    dashboard = Dashboard(db)
    app.register_blueprint(dashboard.blueprint)
    app.config["TESTING"] = True
    return app.test_client()


class TestDashboardSummary:
    def test_summary_shows_counts(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        text = resp.data.decode()

        # Our 5 assets: 2 GREEN, 1 YELLOW, 1 RED, 1 GRAY
        assert "2" in text  # green count
        assert "1" in text  # yellow count
        assert "1" in text  # red count
        assert "1" in text  # gray count
        assert "40.0" in text or "40.0%" in text  # 2/5 = 40% green
        assert "Total assets:" in text

    def test_summary_shows_table(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.data.decode()
        assert "web-01" in html
        assert "db-01" in html
        assert "net-01" in html
        assert "10.0.0.1" in html
        assert "cmdb_ci_server" in html
        assert "cmdb_ci_database" in html


class TestDashboardFilters:
    def test_filter_by_status(self, client):
        resp = client.get("/?status=GREEN")
        html = resp.data.decode()
        assert "web-01" in html
        assert "web-03" in html
        assert "db-01" not in html
        assert "net-01" not in html

    def test_filter_by_status_red(self, client):
        resp = client.get("/?status=RED")
        html = resp.data.decode()
        assert "db-01" in html
        assert "web-01" not in html
        assert "web-03" not in html

    def test_filter_by_ci_class(self, client):
        resp = client.get("/?ci_class=cmdb_ci_server")
        html = resp.data.decode()
        assert "web-01" in html
        assert "web-02" in html
        assert "web-03" in html
        assert "db-01" not in html
        assert "net-01" not in html

    def test_filter_by_status_and_ci_class(self, client):
        resp = client.get("/?status=GREEN&ci_class=cmdb_ci_server")
        html = resp.data.decode()
        assert "web-01" in html
        assert "web-03" in html
        assert "web-02" not in html  # YELLOW
        assert "db-01" not in html  # RED, different class

    def test_clear_filter_link_present(self, client):
        resp = client.get("/?status=RED")
        html = resp.data.decode()
        assert 'href="/"' in html


class TestAlertHistory:
    def test_alert_history_page(self, client):
        resp = client.get("/alerts")
        assert resp.status_code == 200
        html = resp.data.decode()
        assert "Alert History" in html
        assert "10.0.0.3" in html
        assert "db-01" in html
        assert "10.0.0.4" in html
        assert "net-01" in html

    def test_alert_history_back_link(self, client):
        resp = client.get("/alerts")
        assert 'href="/"' in resp.data.decode()


class TestEmptyDashboard:
    @pytest.fixture
    def empty_db(self):
        from cmdb_splunk_coverage.db import Database
        d = Database(":memory:")
        d.initialize()
        return d

    @pytest.fixture
    def empty_client(self, empty_db):
        app = Flask(__name__)
        dashboard = Dashboard(empty_db)
        app.register_blueprint(dashboard.blueprint)
        app.config["TESTING"] = True
        return app.test_client()

    def test_empty_dashboard(self, empty_client):
        resp = empty_client.get("/")
        assert resp.status_code == 200
        html = resp.data.decode()
        assert "0" in html  # All counts zero
        assert "Total assets:" in html

    def test_empty_alert_history(self, empty_client):
        resp = empty_client.get("/alerts")
        assert resp.status_code == 200
        assert "Alert History" in resp.data.decode()
