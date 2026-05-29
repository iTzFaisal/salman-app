from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta, timezone

import pytest

from cmdb_splunk_coverage.config import Config, ScheduleConfig
from cmdb_splunk_coverage.reconciler import Reconciler


@pytest.fixture
def config():
    c = Config()
    c.schedule = ScheduleConfig(
        reconciliation_interval_hours=24,
        alert_sweep_interval_minutes=15,
        grace_period_hours=6,
    )
    return c


@pytest.fixture
def db():
    return MagicMock()


@pytest.fixture
def sn_client():
    client = MagicMock()
    client.map_ci.side_effect = lambda r: {
        "ip": r.get("ip_address", ""),
        "hostname": r.get("name", ""),
        "ci_class": r.get("sys_class_name", ""),
        "ci_name": r.get("name", ""),
    }
    return client


@pytest.fixture
def splunk_client():
    return MagicMock()


@pytest.fixture
def email_alerter():
    return MagicMock()


@pytest.fixture
def reconciler(config, db, sn_client, splunk_client, email_alerter):
    return Reconciler(config, db, sn_client, splunk_client, email_alerter)


class TestFullReconciliation:
    def test_reconcile_empty_cmdb_skips(self, reconciler, sn_client):
        sn_client.fetch_all_cis.return_value = []
        reconciler.full_reconciliation()
        # Should not process anything
        reconciler.db.upsert_asset.assert_not_called()

    def test_reconcile_new_asset_green(self, reconciler, sn_client, splunk_client):
        sn_client.fetch_all_cis.return_value = [
            {
                "ip_address": "10.0.0.1",
                "name": "web-01",
                "sys_class_name": "cmdb_ci_server",
            }
        ]
        reconciler.db.asset_exists.return_value = False
        reconciler.db.get_asset.return_value = {"status": "GRAY", "grace_start": None, "alert_sent": False}
        splunk_client.determine_coverage.return_value = "GREEN"

        reconciler.full_reconciliation()

        reconciler.db.upsert_asset.assert_called_once_with(
            ip="10.0.0.1", hostname="web-01", ci_class="cmdb_ci_server", ci_name="web-01"
        )
        reconciler.db.update_status.assert_called_once()
        call_kwargs = reconciler.db.update_status.call_args[1]
        assert call_kwargs["status"] == "GREEN"
        assert call_kwargs["ip"] == "10.0.0.1"

    def test_reconcile_new_asset_red_starts_grace(self, reconciler, sn_client, splunk_client):
        sn_client.fetch_all_cis.return_value = [
            {
                "ip_address": "10.0.0.1",
                "name": "web-01",
                "sys_class_name": "cmdb_ci_server",
            }
        ]
        reconciler.db.asset_exists.return_value = False
        reconciler.db.get_asset.return_value = {"status": "GRAY", "grace_start": None, "alert_sent": False}
        splunk_client.determine_coverage.return_value = "RED"

        reconciler.full_reconciliation()

        call_kwargs = reconciler.db.update_status.call_args[1]
        assert call_kwargs["status"] == "RED"
        assert call_kwargs["grace_start"] is not None
        assert call_kwargs["alert_sent"] is False

    def test_reconcile_asset_stays_red_preserves_grace(self, reconciler, sn_client, splunk_client):
        sn_client.fetch_all_cis.return_value = [
            {
                "ip_address": "10.0.0.1",
                "name": "web-01",
                "sys_class_name": "cmdb_ci_server",
            }
        ]
        reconciler.db.asset_exists.return_value = True
        reconciler.db.get_asset.return_value = {
            "status": "RED",
            "grace_start": "2025-01-01T00:00:00",
            "alert_sent": True,
        }
        splunk_client.determine_coverage.return_value = "RED"

        reconciler.full_reconciliation()

        call_kwargs = reconciler.db.update_status.call_args[1]
        assert call_kwargs["status"] == "RED"
        assert call_kwargs["grace_start"] == "2025-01-01T00:00:00"
        assert call_kwargs["alert_sent"] is True

    def test_reconcile_asset_recovers_clears_grace(self, reconciler, sn_client, splunk_client):
        sn_client.fetch_all_cis.return_value = [
            {
                "ip_address": "10.0.0.1",
                "name": "web-01",
                "sys_class_name": "cmdb_ci_server",
            }
        ]
        reconciler.db.asset_exists.return_value = True
        reconciler.db.get_asset.return_value = {
            "status": "RED",
            "grace_start": "2025-01-01T00:00:00",
            "alert_sent": True,
        }
        splunk_client.determine_coverage.return_value = "GREEN"

        reconciler.full_reconciliation()

        reconciler.db.clear_grace.assert_called_once_with("10.0.0.1")
        call_kwargs = reconciler.db.update_status.call_args[1]
        assert call_kwargs["status"] == "GREEN"

    def test_reconcile_skips_excluded_asset(self, reconciler, sn_client, splunk_client, config):
        config.exclusion_list = ["10.0.0.1"]
        sn_client.fetch_all_cis.return_value = [
            {
                "ip_address": "10.0.0.1",
                "name": "excluded-host",
                "sys_class_name": "cmdb_ci_server",
            }
        ]
        splunk_client.determine_coverage.return_value = "GREEN"

        reconciler.full_reconciliation()

        reconciler.db.upsert_asset.assert_called_once()
        splunk_client.determine_coverage.assert_not_called()

    def test_reconcile_asset_no_ip_skipped(self, reconciler, sn_client):
        sn_client.fetch_all_cis.return_value = [
            {
                "ip_address": "",
                "name": "no-ip-host",
                "sys_class_name": "cmdb_ci_server",
            }
        ]
        reconciler.full_reconciliation()

        reconciler.db.upsert_asset.assert_not_called()

    def test_reconcile_resolves_alerts_on_recovery(self, reconciler, sn_client, splunk_client):
        sn_client.fetch_all_cis.return_value = [
            {"ip_address": "10.0.0.1", "name": "web-01", "sys_class_name": "cmdb_ci_server"}
        ]
        reconciler.db.asset_exists.return_value = True
        reconciler.db.get_asset.return_value = {"status": "RED", "grace_start": None, "alert_sent": False}
        splunk_client.determine_coverage.return_value = "GREEN"
        reconciler.db.get_alert_history.return_value = [
            {"id": 1, "ip": "10.0.0.1", "resolved_at": None},
            {"id": 2, "ip": "10.0.0.2", "resolved_at": None},
        ]

        reconciler.full_reconciliation()

        reconciler.db.mark_alert_resolved.assert_called_once_with(1)


class TestAlertSweep:
    def test_no_red_assets(self, reconciler, db):
        db.get_assets_by_status.return_value = []
        reconciler.alert_sweep()
        reconciler.email_alerter.send_alert.assert_not_called()

    def test_no_new_gaps_all_already_sent(self, reconciler, db):
        db.get_assets_by_status.return_value = [
            {"ip": "10.0.0.1", "hostname": "h1", "status": "RED",
             "grace_start": "2020-01-01T00:00:00", "alert_sent": True, "ci_class": "", "ci_name": ""},
        ]
        reconciler.alert_sweep()
        reconciler.email_alerter.send_alert.assert_not_called()

    def test_no_gaps_grace_still_active(self, reconciler, db):
        recent = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        db.get_assets_by_status.return_value = [
            {"ip": "10.0.0.1", "hostname": "h1", "status": "RED",
             "grace_start": recent, "alert_sent": False, "ci_class": "", "ci_name": ""},
        ]
        reconciler.alert_sweep()
        reconciler.email_alerter.send_alert.assert_not_called()

    def test_sends_alert_for_expired_grace(self, reconciler, db):
        old = (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat()
        db.get_assets_by_status.return_value = [
            {"ip": "10.0.0.1", "hostname": "h1", "status": "RED",
             "grace_start": old, "alert_sent": False, "ci_class": "cmdb_ci_server", "ci_name": "Srv1"},
        ]
        reconciler.alert_sweep()

        db.insert_alert.assert_called_once_with("10.0.0.1", "h1")
        reconciler.email_alerter.send_alert.assert_called_once()
        gaps = reconciler.email_alerter.send_alert.call_args[0][0]
        assert len(gaps) == 1
        assert gaps[0]["ip"] == "10.0.0.1"

    def test_batch_alert_multiple_gaps(self, reconciler, db):
        old = (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat()
        db.get_assets_by_status.return_value = [
            {"ip": "10.0.0.1", "hostname": "h1", "status": "RED",
             "grace_start": old, "alert_sent": False, "ci_class": "", "ci_name": ""},
            {"ip": "10.0.0.2", "hostname": "h2", "status": "RED",
             "grace_start": old, "alert_sent": False, "ci_class": "", "ci_name": ""},
        ]
        reconciler.alert_sweep()

        assert db.insert_alert.call_count == 2
        reconciler.email_alerter.send_alert.assert_called_once()
        gaps = reconciler.email_alerter.send_alert.call_args[0][0]
        assert len(gaps) == 2

    def test_no_grace_start_skipped(self, reconciler, db):
        db.get_assets_by_status.return_value = [
            {"ip": "10.0.0.1", "hostname": "h1", "status": "RED",
             "grace_start": None, "alert_sent": False, "ci_class": "", "ci_name": ""},
        ]
        reconciler.alert_sweep()
        reconciler.email_alerter.send_alert.assert_not_called()

    def test_invalid_grace_start_skipped(self, reconciler, db):
        db.get_assets_by_status.return_value = [
            {"ip": "10.0.0.1", "hostname": "h1", "status": "RED",
             "grace_start": "not-a-date", "alert_sent": False, "ci_class": "", "ci_name": ""},
        ]
        reconciler.alert_sweep()
        reconciler.email_alerter.send_alert.assert_not_called()
