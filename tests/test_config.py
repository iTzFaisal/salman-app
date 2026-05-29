import os
import tempfile
from pathlib import Path

import pytest
import yaml

from cmdb_splunk_coverage.config import load_config, Config


SAMPLE_YAML = """
db_path: /var/lib/coverage.db
dashboard_host: "127.0.0.1"
dashboard_port: 8080
log_level: DEBUG

servicenow:
  base_url: "https://test.service-now.com"
  username: "admin"
  password: "secret"

splunk:
  base_url: "https://splunk:8089"
  token: "splunk-token"

email:
  smtp_host: "smtp.test.com"
  smtp_port: 465
  smtp_use_tls: false
  smtp_user: "user"
  smtp_password: "pass"
  from_addr: "monitor@test.com"
  recipients:
    - "me@test.com"
    - "ops@test.com"

schedule:
  reconciliation_interval_hours: 12
  alert_sweep_interval_minutes: 30
  grace_period_hours: 2

exclusion_list:
  - "10.0.0.1"
  - "10.0.0.2"
"""


@pytest.fixture
def config_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(SAMPLE_YAML)
        path = f.name
    yield path
    os.unlink(path)


class TestLoadConfig:
    def test_load_full_config(self, config_file):
        cfg = load_config(config_file)
        assert cfg.db_path == "/var/lib/coverage.db"
        assert cfg.dashboard_host == "127.0.0.1"
        assert cfg.dashboard_port == 8080
        assert cfg.log_level == "DEBUG"

    def test_servicenow_config(self, config_file):
        cfg = load_config(config_file)
        assert cfg.servicenow.base_url == "https://test.service-now.com"
        assert cfg.servicenow.username == "admin"
        assert cfg.servicenow.password == "secret"

    def test_splunk_config(self, config_file):
        cfg = load_config(config_file)
        assert cfg.splunk.base_url == "https://splunk:8089"
        assert cfg.splunk.token == "splunk-token"

    def test_email_config(self, config_file):
        cfg = load_config(config_file)
        assert cfg.email.smtp_host == "smtp.test.com"
        assert cfg.email.smtp_port == 465
        assert cfg.email.smtp_use_tls is False
        assert cfg.email.smtp_user == "user"
        assert cfg.email.from_addr == "monitor@test.com"
        assert cfg.email.recipients == ["me@test.com", "ops@test.com"]

    def test_schedule_config(self, config_file):
        cfg = load_config(config_file)
        assert cfg.schedule.reconciliation_interval_hours == 12
        assert cfg.schedule.alert_sweep_interval_minutes == 30
        assert cfg.schedule.grace_period_hours == 2

    def test_exclusion_list(self, config_file):
        cfg = load_config(config_file)
        assert cfg.exclusion_list == ["10.0.0.1", "10.0.0.2"]

    def test_defaults_when_file_missing(self):
        cfg = load_config("/nonexistent/config.yaml")
        assert cfg.db_path == "coverage.db"
        assert cfg.dashboard_host == "0.0.0.0"
        assert cfg.dashboard_port == 5000
        assert cfg.log_level == "INFO"
        assert cfg.schedule.grace_period_hours == 6
        assert cfg.exclusion_list == []

    def test_empty_yaml(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write("")
            path = f.name
        try:
            cfg = load_config(path)
            assert cfg.db_path == "coverage.db"
        finally:
            os.unlink(path)

    def test_env_override(self, config_file):
        os.environ["SERVICENOW_BASE_URL"] = "https://env-override.com"
        os.environ["GRACE_PERIOD_HOURS"] = "48"
        try:
            cfg = load_config(config_file)
            assert cfg.servicenow.base_url == "https://env-override.com"
            assert cfg.schedule.grace_period_hours == 48
        finally:
            del os.environ["SERVICENOW_BASE_URL"]
            del os.environ["GRACE_PERIOD_HOURS"]

    def test_recipients_from_env(self, config_file):
        os.environ["SMTP_FROM"] = "env@test.com"
        try:
            cfg = load_config(config_file)
            assert cfg.email.from_addr == "env@test.com"
        finally:
            del os.environ["SMTP_FROM"]

    def test_config_dataclass_defaults(self):
        cfg = Config()
        assert cfg.db_path == "coverage.db"
        assert cfg.dashboard_host == "0.0.0.0"
        assert cfg.dashboard_port == 5000
        assert cfg.email.smtp_port == 587
        assert cfg.email.smtp_use_tls is True
        assert cfg.schedule.reconciliation_interval_hours == 24
        assert cfg.schedule.alert_sweep_interval_minutes == 15
        assert cfg.schedule.grace_period_hours == 6
