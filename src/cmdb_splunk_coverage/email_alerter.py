import logging
import smtplib
from email.mime.text import MIMEText
from typing import Any

logger = logging.getLogger(__name__)


HTML_TEMPLATE = """\
<html><body>
<h2>CMDB-Splunk Coverage Gap Alert</h2>
<p>The following assets have confirmed coverage gaps (grace period expired):</p>
<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse">
<tr style="background:#f44336;color:white">
<th>IP</th><th>Hostname</th><th>CI Class</th><th>CI Name</th><th>Since</th>
</tr>
{rows}
</table>
</body></html>"""

ROW_TEMPLATE = """\
<tr>
<td>{ip}</td><td>{hostname}</td><td>{ci_class}</td><td>{ci_name}</td><td>{since}</td>
</tr>"""


class EmailAlerter:
    def __init__(
        self,
        smtp_host: str,
        smtp_port: int = 587,
        use_tls: bool = True,
        user: str = "",
        password: str = "",
        from_addr: str = "",
        recipients: list[str] | None = None,
    ) -> None:
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.use_tls = use_tls
        self.user = user
        self.password = password
        self.from_addr = from_addr
        self.recipients = recipients or []

    def send_alert(self, gaps: list[dict[str, Any]]) -> bool:
        if not self.recipients:
            logger.warning("No email recipients configured, skipping alert")
            return False
        if not gaps:
            logger.info("No gaps to alert on")
            return False

        rows = "\n".join(
            ROW_TEMPLATE.format(
                ip=g.get("ip", ""),
                hostname=g.get("hostname", ""),
                ci_class=g.get("ci_class", ""),
                ci_name=g.get("ci_name", ""),
                since=g.get("since", ""),
            )
            for g in gaps
        )

        html = HTML_TEMPLATE.format(rows=rows)
        subject = f"[CMDB-Splunk Coverage] {len(gaps)} new coverage gap(s) detected"
        msg = MIMEText(html, "html")
        msg["Subject"] = subject
        msg["From"] = self.from_addr
        msg["To"] = ", ".join(self.recipients)

        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                if self.use_tls:
                    server.starttls()
                if self.user:
                    server.login(self.user, self.password)
                server.sendmail(
                    self.from_addr, self.recipients, msg.as_string()
                )
            logger.info(
                "Sent alert email to %d recipients: %s",
                len(self.recipients),
                subject,
            )
            return True
        except smtplib.SMTPException as e:
            logger.error("Failed to send alert email: %s", e)
            return False
