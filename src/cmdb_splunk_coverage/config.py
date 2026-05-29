import os
from dataclasses import dataclass, field
from typing import Any

import yaml


@dataclass
class ServiceNowConfig:
    base_url: str = ""
    username: str = ""
    password: str = ""


@dataclass
class SplunkConfig:
    base_url: str = ""
    username: str = ""
    password: str = ""
    token: str = ""


@dataclass
class EmailConfig:
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_use_tls: bool = True
    smtp_user: str = ""
    smtp_password: str = ""
    from_addr: str = ""
    recipients: list[str] = field(default_factory=list)


@dataclass
class ScheduleConfig:
    reconciliation_interval_hours: int = 24
    alert_sweep_interval_minutes: int = 15
    grace_period_hours: int = 6


@dataclass
class Config:
    db_path: str = "coverage.db"
    servicenow: ServiceNowConfig = field(default_factory=ServiceNowConfig)
    splunk: SplunkConfig = field(default_factory=SplunkConfig)
    email: EmailConfig = field(default_factory=EmailConfig)
    schedule: ScheduleConfig = field(default_factory=ScheduleConfig)
    exclusion_list: list[str] = field(default_factory=list)
    dashboard_host: str = "0.0.0.0"
    dashboard_port: int = 5000
    log_level: str = "INFO"


def _env_or_val(val: Any, env_var: str) -> Any:
    env = os.environ.get(env_var)
    if env is not None:
        return env
    return val


def load_config(path: str) -> Config:
    raw: dict[str, Any] = {}
    if os.path.exists(path):
        with open(path) as f:
            raw = yaml.safe_load(f) or {}

    cfg = Config()
    cfg.db_path = _env_or_val(raw.get("db_path", cfg.db_path), "DB_PATH")
    cfg.dashboard_host = _env_or_val(
        raw.get("dashboard_host", cfg.dashboard_host), "DASHBOARD_HOST"
    )
    cfg.dashboard_port = int(
        _env_or_val(raw.get("dashboard_port", cfg.dashboard_port), "DASHBOARD_PORT")
    )
    cfg.log_level = _env_or_val(
        raw.get("log_level", cfg.log_level), "LOG_LEVEL"
    )

    sn = raw.get("servicenow", {})
    cfg.servicenow.base_url = _env_or_val(
        sn.get("base_url", ""), "SERVICENOW_BASE_URL"
    )
    cfg.servicenow.username = _env_or_val(
        sn.get("username", ""), "SERVICENOW_USERNAME"
    )
    cfg.servicenow.password = _env_or_val(
        sn.get("password", ""), "SERVICENOW_PASSWORD"
    )

    sp = raw.get("splunk", {})
    cfg.splunk.base_url = _env_or_val(
        sp.get("base_url", ""), "SPLUNK_BASE_URL"
    )
    cfg.splunk.username = _env_or_val(
        sp.get("username", ""), "SPLUNK_USERNAME"
    )
    cfg.splunk.password = _env_or_val(
        sp.get("password", ""), "SPLUNK_PASSWORD"
    )
    cfg.splunk.token = _env_or_val(sp.get("token", ""), "SPLUNK_TOKEN")

    em = raw.get("email", {})
    cfg.email.smtp_host = _env_or_val(
        em.get("smtp_host", ""), "SMTP_HOST"
    )
    cfg.email.smtp_port = int(
        _env_or_val(em.get("smtp_port", cfg.email.smtp_port), "SMTP_PORT")
    )
    cfg.email.smtp_use_tls = bool(
        _env_or_val(em.get("smtp_use_tls", cfg.email.smtp_use_tls), "SMTP_USE_TLS")
    )
    cfg.email.smtp_user = _env_or_val(
        em.get("smtp_user", ""), "SMTP_USER"
    )
    cfg.email.smtp_password = _env_or_val(
        em.get("smtp_password", ""), "SMTP_PASSWORD"
    )
    cfg.email.from_addr = _env_or_val(
        em.get("from_addr", ""), "SMTP_FROM"
    )
    cfg.email.recipients = _env_or_val(
        em.get("recipients", cfg.email.recipients), ""
    )
    if isinstance(cfg.email.recipients, str):
        cfg.email.recipients = [r.strip() for r in cfg.email.recipients.split(",") if r.strip()]

    sc = raw.get("schedule", {})
    cfg.schedule.reconciliation_interval_hours = int(
        _env_or_val(
            sc.get("reconciliation_interval_hours", cfg.schedule.reconciliation_interval_hours),
            "RECONCILIATION_INTERVAL_HOURS",
        )
    )
    cfg.schedule.alert_sweep_interval_minutes = int(
        _env_or_val(
            sc.get("alert_sweep_interval_minutes", cfg.schedule.alert_sweep_interval_minutes),
            "ALERT_SWEEP_INTERVAL_MINUTES",
        )
    )
    cfg.schedule.grace_period_hours = int(
        _env_or_val(
            sc.get("grace_period_hours", cfg.schedule.grace_period_hours),
            "GRACE_PERIOD_HOURS",
        )
    )

    cfg.exclusion_list = raw.get("exclusion_list", cfg.exclusion_list)

    return cfg
