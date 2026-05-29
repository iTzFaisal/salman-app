import smtplib
from unittest.mock import patch, MagicMock

import pytest

from cmdb_splunk_coverage.email_alerter import EmailAlerter


@pytest.fixture
def alerter():
    return EmailAlerter(
        smtp_host="smtp.test.com",
        smtp_port=587,
        use_tls=True,
        user="user",
        password="pass",
        from_addr="monitor@test.com",
        recipients=["admin@test.com", "ops@test.com"],
    )


@pytest.fixture
def alerter_no_tls():
    return EmailAlerter(
        smtp_host="smtp.test.com",
        smtp_port=25,
        use_tls=False,
        user="",
        password="",
        from_addr="monitor@test.com",
        recipients=["admin@test.com"],
    )


class TestInit:
    def test_alerter_initialization(self, alerter):
        assert alerter.smtp_host == "smtp.test.com"
        assert alerter.smtp_port == 587
        assert alerter.use_tls is True
        assert alerter.user == "user"
        assert alerter.recipients == ["admin@test.com", "ops@test.com"]

    def test_no_recipients_default(self):
        a = EmailAlerter(smtp_host="smtp.test.com")
        assert a.recipients == []


class TestSendAlert:
    def test_no_recipients_skips(self):
        a = EmailAlerter(smtp_host="smtp.test.com")
        result = a.send_alert([{"ip": "10.0.0.1", "hostname": "host-01"}])
        assert result is False

    def test_no_gaps_skips(self, alerter):
        result = alerter.send_alert([])
        assert result is False

    @patch("smtplib.SMTP")
    def test_sends_email_with_tls(self, mock_smtp, alerter):
        mock_instance = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_instance

        gaps = [
            {
                "ip": "10.0.0.1",
                "hostname": "host-01",
                "ci_class": "cmdb_ci_server",
                "ci_name": "Server 01",
                "since": "2025-01-01T00:00:00",
            },
            {
                "ip": "10.0.0.2",
                "hostname": "host-02",
                "ci_class": "cmdb_ci_network",
                "ci_name": "Switch 02",
                "since": "2025-01-01T01:00:00",
            },
        ]

        result = alerter.send_alert(gaps)
        assert result is True

        mock_smtp.assert_called_once_with("smtp.test.com", 587)
        mock_instance.starttls.assert_called_once()
        mock_instance.login.assert_called_once_with("user", "pass")
        assert mock_instance.sendmail.called

        args, _ = mock_instance.sendmail.call_args
        assert args[0] == "monitor@test.com"
        assert args[1] == ["admin@test.com", "ops@test.com"]
        msg = args[2]
        assert "2 new coverage gap" in msg
        assert "10.0.0.1" in msg
        assert "host-01" in msg
        assert "10.0.0.2" in msg
        assert "host-02" in msg

    @patch("smtplib.SMTP")
    def test_sends_email_without_tls(self, mock_smtp, alerter_no_tls):
        mock_instance = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_instance

        result = alerter_no_tls.send_alert([
            {"ip": "10.0.0.1", "hostname": "host-01", "since": "2025-01-01T00:00:00"},
        ])
        assert result is True

        mock_smtp.assert_called_once_with("smtp.test.com", 25)
        mock_instance.starttls.assert_not_called()
        mock_instance.login.assert_not_called()

    @patch("smtplib.SMTP")
    def test_smtp_failure_returns_false(self, mock_smtp, alerter):
        mock_instance = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_instance
        mock_instance.sendmail.side_effect = smtplib.SMTPException("Connection failed")

        result = alerter.send_alert([
            {"ip": "10.0.0.1", "hostname": "host-01", "since": "2025-01-01T00:00:00"},
        ])
        assert result is False

    def test_subject_line_includes_gap_count(self, alerter):
        from email.mime.text import MIMEText
        import smtplib
        with patch("smtplib.SMTP") as mock_smtp:
            mock_instance = MagicMock()
            mock_smtp.return_value.__enter__.return_value = mock_instance

            alerter.send_alert([
                {"ip": "10.0.0.1", "hostname": "h1", "since": "2025-01-01T00:00:00"},
                {"ip": "10.0.0.2", "hostname": "h2", "since": "2025-01-01T00:00:00"},
                {"ip": "10.0.0.3", "hostname": "h3", "since": "2025-01-01T00:00:00"},
            ])

            args, _ = mock_instance.sendmail.call_args
            msg_body = args[2]
            assert "3 new coverage gap" in msg_body
