import pytest
from cmdb_splunk_coverage.db import Database


@pytest.fixture
def db():
    d = Database(":memory:")
    d.initialize()
    return d


class TestDatabaseInit:
    def test_initialize_creates_tables(self, db):
        tables = db.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        names = [r["name"] for r in tables]
        assert "assets" in names
        assert "alert_log" in names
        assert "schema_version" in names

    def test_schema_version(self, db):
        assert db.current_schema_version == 1

    def test_migrate_noop(self, db):
        db.migrate()
        assert db.current_schema_version == 1


class TestAssetCRUD:
    def test_upsert_asset_creates_row(self, db):
        db.upsert_asset("10.0.0.1", "host-01", "cmdb_ci_server", "Server 01")
        asset = db.get_asset("10.0.0.1")
        assert asset is not None
        assert asset["ip"] == "10.0.0.1"
        assert asset["hostname"] == "host-01"
        assert asset["ci_class"] == "cmdb_ci_server"
        assert asset["ci_name"] == "Server 01"
        assert asset["status"] == "GRAY"

    def test_upsert_asset_updates_existing(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        db.upsert_asset("10.0.0.1", "host-01-updated", "cmdb_ci_server")
        asset = db.get_asset("10.0.0.1")
        assert asset["hostname"] == "host-01-updated"
        assert asset["ci_class"] == "cmdb_ci_server"

    def test_upsert_asset_preserves_status_on_update(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        db.update_status("10.0.0.1", "GREEN", "2025-01-01T00:00:00")
        db.upsert_asset("10.0.0.1", "host-01-new")
        asset = db.get_asset("10.0.0.1")
        assert asset["status"] == "GREEN"

    def test_update_status(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        db.update_status("10.0.0.1", "GREEN", "2025-01-01T00:00:00")
        asset = db.get_asset("10.0.0.1")
        assert asset["status"] == "GREEN"
        assert asset["last_seen_splunk"] == "2025-01-01T00:00:00"

    def test_update_status_with_grace(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        db.update_status("10.0.0.1", "RED", grace_start="2025-01-01T00:00:00", alert_sent=True)
        asset = db.get_asset("10.0.0.1")
        assert asset["status"] == "RED"
        assert asset["grace_start"] == "2025-01-01T00:00:00"
        assert asset["alert_sent"] == 1

    def test_clear_grace(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        db.update_status("10.0.0.1", "RED", grace_start="2025-01-01T00:00:00", alert_sent=True)
        db.clear_grace("10.0.0.1")
        asset = db.get_asset("10.0.0.1")
        assert asset["grace_start"] is None
        assert asset["alert_sent"] == 0

    def test_get_asset_not_found(self, db):
        assert db.get_asset("10.0.0.99") is None

    def test_get_assets_by_status(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        db.upsert_asset("10.0.0.2", "host-02")
        db.update_status("10.0.0.1", "GREEN", "2025-01-01T00:00:00")
        db.update_status("10.0.0.2", "RED")
        green = db.get_assets_by_status("GREEN")
        red = db.get_assets_by_status("RED")
        assert len(green) == 1
        assert green[0]["ip"] == "10.0.0.1"
        assert len(red) == 1
        assert red[0]["ip"] == "10.0.0.2"

    def test_get_all_assets(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        db.upsert_asset("10.0.0.2", "host-02")
        all_assets = db.get_all_assets()
        assert len(all_assets) == 2

    def test_get_assets_by_ci_class(self, db):
        db.upsert_asset("10.0.0.1", "host-01", "cmdb_ci_server", "Srv1")
        db.upsert_asset("10.0.0.2", "host-02", "cmdb_ci_network", "Net1")
        servers = db.get_assets_by_ci_class("cmdb_ci_server")
        assert len(servers) == 1
        assert servers[0]["ip"] == "10.0.0.1"

    def test_get_distinct_ci_classes(self, db):
        db.upsert_asset("10.0.0.1", "host-01", "cmdb_ci_server")
        db.upsert_asset("10.0.0.2", "host-02", "cmdb_ci_network")
        classes = db.get_distinct_ci_classes()
        assert "cmdb_ci_server" in classes
        assert "cmdb_ci_network" in classes

    def test_asset_exists(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        assert db.asset_exists("10.0.0.1") is True
        assert db.asset_exists("10.0.0.99") is False

    def test_delete_asset(self, db):
        db.upsert_asset("10.0.0.1", "host-01")
        db.delete_asset("10.0.0.1")
        assert db.get_asset("10.0.0.1") is None


class TestAlertLog:
    def test_insert_alert(self, db):
        alert_id = db.insert_alert("10.0.0.1", "host-01")
        assert alert_id is not None
        assert alert_id > 0

    def test_get_alert_history(self, db):
        db.insert_alert("10.0.0.1", "host-01")
        db.insert_alert("10.0.0.2", "host-02")
        history = db.get_alert_history()
        assert len(history) == 2

    def test_mark_alert_resolved(self, db):
        alert_id = db.insert_alert("10.0.0.1", "host-01")
        db.mark_alert_resolved(alert_id)
        history = db.get_alert_history()
        assert history[0]["resolved_at"] is not None

    def test_get_alert_history_limit_offset(self, db):
        for i in range(5):
            db.insert_alert(f"10.0.0.{i}", f"host-{i}")
        page = db.get_alert_history(limit=2, offset=0)
        assert len(page) == 2

    def test_get_alert_history_order(self, db):
        import time
        ids = []
        for i in range(3):
            ids.append(db.insert_alert(f"10.0.0.{i}", f"host-{i}"))
            time.sleep(0.01)
        history = db.get_alert_history()
        assert history[0]["id"] > history[1]["id"]


class TestClose:
    def test_close(self, db):
        db.close()
        assert db._conn is None
