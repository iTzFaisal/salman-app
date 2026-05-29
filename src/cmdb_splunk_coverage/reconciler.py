import logging
from datetime import datetime, timedelta, timezone

from cmdb_splunk_coverage.config import Config
from cmdb_splunk_coverage.db import Database
from cmdb_splunk_coverage.email_alerter import EmailAlerter
from cmdb_splunk_coverage.servicenow import ServiceNowClient
from cmdb_splunk_coverage.splunk import SplunkClient

logger = logging.getLogger(__name__)


class Reconciler:
    def __init__(
        self,
        config: Config,
        db: Database,
        sn_client: ServiceNowClient,
        splunk_client: SplunkClient,
        email_alerter: EmailAlerter,
    ) -> None:
        self.config = config
        self.db = db
        self.sn_client = sn_client
        self.splunk_client = splunk_client
        self.email_alerter = email_alerter

    # ── Task 5.1: Full reconciliation ───────────────────────

    def full_reconciliation(self) -> None:
        """Fetch CMDB → query Splunk → diff → update DB."""
        if not self.sn_client or not self.splunk_client:
            logger.warning("Skipping reconciliation: ServiceNow or Splunk not configured")
            return
        logger.info("Starting full reconciliation cycle")

        cis = self.sn_client.fetch_all_cis()
        if not cis:
            logger.warning("CMDB returned no CI records, skipping cycle")
            return

        cmdb_ips = set()
        for ci in cis:
            mapped = self.sn_client.map_ci(ci)
            ip = mapped["ip"]
            hostname = mapped["hostname"]
            if not ip and not hostname:
                continue

            # Use hostname as ip if ip is empty (but still need a key)
            if not ip:
                continue

            cmdb_ips.add(ip)

            exists = self.db.asset_exists(ip)
            if not exists:
                logger.info("New asset detected: %s (%s)", hostname, ip)
            self.db.upsert_asset(
                ip=ip,
                hostname=hostname,
                ci_class=mapped["ci_class"],
                ci_name=mapped["ci_name"],
            )

            if ip in self.config.exclusion_list:
                logger.info(
                    "Skipping coverage check for excluded asset: %s", ip
                )
                continue

            status = self.splunk_client.determine_coverage(hostname, ip)

            asset = self.db.get_asset(ip)
            previous_status = asset["status"] if asset else None

            last_seen = None
            grace_start = None
            alert_sent = False

            if status == "GREEN":
                last_seen = datetime.now(timezone.utc).isoformat()
                if previous_status == "RED":
                    self.db.clear_grace(ip)
                    self._resolve_alerts(ip)
            elif status == "RED":
                if previous_status == "RED":
                    asset_data = self.db.get_asset(ip)
                    if asset_data and asset_data.get("grace_start"):
                        grace_start = asset_data["grace_start"]
                    else:
                        grace_start = datetime.now(timezone.utc).isoformat()
                else:
                    grace_start = datetime.now(timezone.utc).isoformat()
                alert_sent = bool(
                    asset and asset.get("alert_sent")
                )

            self.db.update_status(
                ip=ip,
                status=status,
                last_seen_splunk=last_seen,
                grace_start=grace_start,
                alert_sent=alert_sent,
            )

        logger.info("Full reconciliation cycle complete (%d assets processed)", len(cis))

    # ── Task 5.4: Alert sweep ────────────────────────────────

    def alert_sweep(self) -> None:
        """Check expired grace timers and send alerts."""
        logger.info("Starting alert sweep")
        grace_hours = self.config.schedule.grace_period_hours
        cutoff = datetime.now(timezone.utc) - timedelta(hours=grace_hours)

        red_assets = self.db.get_assets_by_status("RED")
        new_gaps: list[dict] = []

        for asset in red_assets:
            if asset["alert_sent"]:
                continue
            grace_start = asset.get("grace_start")
            if not grace_start:
                continue
            try:
                grace_time = datetime.fromisoformat(grace_start)
            except (ValueError, TypeError):
                continue

            if grace_time < cutoff:
                new_gaps.append(asset)

        if new_gaps:
            gaps_for_email = []
            for g in new_gaps:
                self.db.insert_alert(g["ip"], g["hostname"])
                self.db.update_status(
                    ip=g["ip"],
                    status="RED",
                    alert_sent=True,
                )
                gaps_for_email.append({
                    "ip": g["ip"],
                    "hostname": g["hostname"],
                    "ci_class": g.get("ci_class", ""),
                    "ci_name": g.get("ci_name", ""),
                    "since": g.get("grace_start", ""),
                })

            self.email_alerter.send_alert(gaps_for_email)
            logger.info("Sent alert for %d new gap(s)", len(new_gaps))
        else:
            logger.info("No new coverage gaps to alert")

    # ── Helpers ──────────────────────────────────────────────

    def _resolve_alerts(self, ip: str) -> None:
        alerts = self.db.get_alert_history(limit=1000)
        for alert in alerts:
            if alert["ip"] == ip and alert["resolved_at"] is None:
                self.db.mark_alert_resolved(alert["id"])
