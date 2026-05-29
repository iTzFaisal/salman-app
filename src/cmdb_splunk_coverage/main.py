import argparse
import logging
import sys

from apscheduler.schedulers.background import BackgroundScheduler

from cmdb_splunk_coverage.config import load_config
from cmdb_splunk_coverage.dashboard import Dashboard, app
from cmdb_splunk_coverage.db import Database
from cmdb_splunk_coverage.email_alerter import EmailAlerter
from cmdb_splunk_coverage.reconciler import Reconciler
from cmdb_splunk_coverage.servicenow import ServiceNowClient, ServiceNowError
from cmdb_splunk_coverage.splunk import SplunkClient, SplunkError


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CMDB-Splunk coverage reconciliation daemon"
    )
    parser.add_argument(
        "-c", "--config",
        default="/etc/cmdb-splunk-coverage/config.yaml",
        help="Path to configuration file (default: %(default)s)",
    )
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    config = load_config(args.config)

    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger(__name__)

    logger.info("Starting CMDB-Splunk Coverage daemon with config: %s", args.config)

    db = Database(config.db_path)
    db.initialize()
    db.migrate()

    try:
        sn_client = ServiceNowClient(
            base_url=config.servicenow.base_url,
            username=config.servicenow.username,
            password=config.servicenow.password,
        )
    except ServiceNowError as e:
        logger.warning("ServiceNow not configured: %s", e)
        sn_client = None

    try:
        splunk_client = SplunkClient(
            base_url=config.splunk.base_url,
            username=config.splunk.username,
            password=config.splunk.password,
            token=config.splunk.token,
        )
    except SplunkError as e:
        logger.warning("Splunk not configured: %s", e)
        splunk_client = None

    email_alerter = EmailAlerter(
        smtp_host=config.email.smtp_host,
        smtp_port=config.email.smtp_port,
        use_tls=config.email.smtp_use_tls,
        user=config.email.smtp_user,
        password=config.email.smtp_password,
        from_addr=config.email.from_addr,
        recipients=config.email.recipients,
    )

    reconciler = Reconciler(config, db, sn_client, splunk_client, email_alerter)

    scheduler = BackgroundScheduler()
    scheduler.add_job(
        reconciler.full_reconciliation,
        "interval",
        hours=config.schedule.reconciliation_interval_hours,
        id="full_reconciliation",
    )
    scheduler.add_job(
        reconciler.alert_sweep,
        "interval",
        minutes=config.schedule.alert_sweep_interval_minutes,
        id="alert_sweep",
    )
    scheduler.start()
    logger.info(
        "Scheduler started: reconciliation every %dh, alert sweep every %dmin",
        config.schedule.reconciliation_interval_hours,
        config.schedule.alert_sweep_interval_minutes,
    )

    dashboard = Dashboard(db)
    app.register_blueprint(dashboard.blueprint)

    logger.info(
        "Starting dashboard on %s:%d", config.dashboard_host, config.dashboard_port
    )
    app.run(
        host=config.dashboard_host,
        port=config.dashboard_port,
        debug=False,
        use_reloader=False,
    )


if __name__ == "__main__":
    main()
