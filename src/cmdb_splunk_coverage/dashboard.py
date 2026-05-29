from datetime import datetime, timezone

from flask import Flask, render_template_string, request

from cmdb_splunk_coverage.db import Database

app = Flask(__name__)

DASHBOARD_HTML = """\
<!DOCTYPE html>
<html>
<head><title>CMDB-Splunk Coverage Dashboard</title>
<style>
body { font-family: -apple-system, sans-serif; margin: 20px; background: #f5f5f5; }
h1 { color: #333; }
.summary { display: flex; gap: 16px; margin: 16px 0; }
.summary-card { padding: 16px 24px; border-radius: 8px; color: #fff; min-width: 100px; text-align: center; }
.green { background: #4caf50; }
.yellow { background: #ff9800; }
.red { background: #f44336; }
.gray { background: #9e9e9e; }
table { width: 100%; border-collapse: collapse; background: #fff; }
th, td { padding: 8px 12px; text-align: left; border-bottom: 1px solid #ddd; }
th { background: #333; color: #fff; }
tr:hover { background: #f0f0f0; }
.status-GREEN { background: #c8e6c9 !important; }
.status-YELLOW { background: #ffe0b2 !important; }
.status-RED { background: #ffcdd2 !important; }
.status-GRAY { background: #e0e0e0 !important; }
.filters { margin: 16px 0; display: flex; gap: 12px; align-items: center; }
.filters select, .filters a { padding: 6px 12px; border: 1px solid #ccc; background: #fff; border-radius: 4px; text-decoration: none; color: #333; }
.filters a:hover { background: #e0e0e0; }
a.button { display: inline-block; padding: 6px 12px; margin: 4px; border: 1px solid #ccc; background: #fff; border-radius: 4px; text-decoration: none; color: #333; }
a.button:hover { background: #e0e0e0; }
</style></head>
<body>
<h1>CMDB-Splunk Coverage Dashboard</h1>

<div class="summary">
  <div class="summary-card green">{{ green_pct }}%<br><small>GREEN ({{ green_count }})</small></div>
  <div class="summary-card yellow">{{ yellow_pct }}%<br><small>YELLOW ({{ yellow_count }})</small></div>
  <div class="summary-card red">{{ red_pct }}%<br><small>RED ({{ red_count }})</small></div>
  <div class="summary-card gray">{{ gray_pct }}%<br><small>GRAY ({{ gray_count }})</small></div>
</div>
<p><strong>Total assets:</strong> {{ total_count }}</p>

<div class="filters">
  <form method="get" action="/" style="display:flex;gap:8px;align-items:center">
    <label>Status:</label>
    <select name="status" onchange="this.form.submit()">
      <option value="">All</option>
      <option value="GREEN" {{ 'selected' if filter_status == 'GREEN' else '' }}>GREEN</option>
      <option value="YELLOW" {{ 'selected' if filter_status == 'YELLOW' else '' }}>YELLOW</option>
      <option value="RED" {{ 'selected' if filter_status == 'RED' else '' }}>RED</option>
      <option value="GRAY" {{ 'selected' if filter_status == 'GRAY' else '' }}>GRAY</option>
    </select>
    <label>CI Class:</label>
    <select name="ci_class" onchange="this.form.submit()">
      <option value="">All</option>
      {% for cls in ci_classes %}<option value="{{ cls }}" {{ 'selected' if filter_ci_class == cls else '' }}>{{ cls }}</option>{% endfor %}
    </select>
    <a href="/" class="button">Clear filters</a>
  </form>
  <a href="/alerts" class="button" style="margin-left:auto">Alert History</a>
</div>

<table>
<tr><th>IP</th><th>Hostname</th><th>CI Class</th><th>CI Name</th><th>Status</th><th>Last Seen</th></tr>
{% for asset in assets %}
<tr class="status-{{ asset.status }}">
  <td>{{ asset.ip }}</td>
  <td>{{ asset.hostname }}</td>
  <td>{{ asset.ci_class }}</td>
  <td>{{ asset.ci_name }}</td>
  <td><strong>{{ asset.status }}</strong></td>
  <td>{{ asset.last_seen_splunk or '—' }}</td>
</tr>
{% endfor %}
</table>
</body></html>"""

ALERTS_HTML = """\
<!DOCTYPE html>
<html>
<head><title>Alert History</title>
<style>
body { font-family: -apple-system, sans-serif; margin: 20px; background: #f5f5f5; }
h1 { color: #333; }
table { width: 100%; border-collapse: collapse; background: #fff; }
th, td { padding: 8px 12px; text-align: left; border-bottom: 1px solid #ddd; }
th { background: #333; color: #fff; }
tr:hover { background: #f0f0f0; }
a { color: #1976d2; }
</style></head>
<body>
<h1>Alert History</h1>
<a href="/">&larr; Back to Dashboard</a>
<table>
<tr><th>ID</th><th>IP</th><th>Hostname</th><th>Triggered</th><th>Resolved</th></tr>
{% for alert in alerts %}
<tr>
  <td>{{ alert.id }}</td>
  <td>{{ alert.ip }}</td>
  <td>{{ alert.hostname }}</td>
  <td>{{ alert.triggered_at }}</td>
  <td>{{ alert.resolved_at or '—' }}</td>
</tr>
{% endfor %}
</table>
</body></html>"""


def _pct(part: int, total: int) -> str:
    if total == 0:
        return "0.0"
    return f"{(part / total) * 100:.1f}"


class Dashboard:
    def __init__(self, db: Database) -> None:
        self.db = db

    @property
    def blueprint(self):
        return self._create_blueprint()

    def _create_blueprint(self):
        from flask import Blueprint

        bp = Blueprint("dashboard", __name__, url_prefix="/")

        @bp.route("/")
        def index():
            all_assets = self.db.get_all_assets()
            total = len(all_assets)
            counts = {"GREEN": 0, "YELLOW": 0, "RED": 0, "GRAY": 0}
            for a in all_assets:
                s = a.get("status", "GRAY")
                if s in counts:
                    counts[s] += 1

            filter_status = request.args.get("status", "")
            filter_ci_class = request.args.get("ci_class", "")

            assets = all_assets
            if filter_status:
                assets = [a for a in assets if a.get("status") == filter_status]
            if filter_ci_class:
                assets = [
                    a for a in assets
                    if a.get("ci_class", "") == filter_ci_class
                ]

            ci_classes = self.db.get_distinct_ci_classes()

            return render_template_string(
                DASHBOARD_HTML,
                green_count=counts["GREEN"],
                yellow_count=counts["YELLOW"],
                red_count=counts["RED"],
                gray_count=counts["GRAY"],
                green_pct=_pct(counts["GREEN"], total),
                yellow_pct=_pct(counts["YELLOW"], total),
                red_pct=_pct(counts["RED"], total),
                gray_pct=_pct(counts["GRAY"], total),
                total_count=total,
                assets=assets,
                ci_classes=ci_classes,
                filter_status=filter_status,
                filter_ci_class=filter_ci_class,
            )

        @bp.route("/alerts")
        def alert_history():
            alerts = self.db.get_alert_history(limit=200)
            return render_template_string(ALERTS_HTML, alerts=alerts)

        return bp
