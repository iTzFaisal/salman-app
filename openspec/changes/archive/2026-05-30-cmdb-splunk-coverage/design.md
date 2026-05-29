## Context

On-premises environment with static IPs. ServiceNow CMDB holds all CI classes (servers, network gear, databases, VMs, etc.). Splunk receives logs from assets with forwarders installed. Currently no automated process correlates the two.

The tool is a standalone Python daemon co-located with network access to both ServiceNow and Splunk APIs. No cloud dependencies. All state persists in local SQLite. Python 3.12.13 via `uv` for environment management.

## Goals / Non-Goals

**Goals:**
- Periodically fetch all CI classes from ServiceNow CMDB
- Determine log coverage for each asset by querying Splunk tstats (hostname match first, IP fallback)
- Track coverage state persistently with a 6-hour grace period before alerting
- Provide an embedded Flask dashboard for real-time visibility
- Send email alerts for newly confirmed coverage gaps

**Non-Goals:**
- Not modifying ServiceNow or Splunk configurations
- No auto-remediation (e.g., installing forwarders)
- No cloud support in v1
- No application-log-level coverage (only machine-level: is the host sending any logs?)

## Decisions

**Single-process daemon with APScheduler**
Rather than separate scheduler and web processes, embed APScheduler in the Flask app. Simpler deployment (one process), no process manager needed. The dev server or a production WSGI server (waitress/gunicorn) runs both.

**SQLite for state**
Assets, last-seen timestamps, grace timers, and alert history all in one local SQLite database. No external database dependency. The schema:

```
assets:
  ip TEXT PK
  hostname TEXT
  ci_class TEXT
  ci_name TEXT
  first_seen TIMESTAMP
  last_seen_splunk TIMESTAMP NULL
  status TEXT  -- green/yellow/red/gray
  grace_start TIMESTAMP NULL
  alert_sent BOOL

alert_log:
  id INTEGER PK
  ip TEXT
  hostname TEXT
  triggered_at TIMESTAMP
  resolved_at TIMESTAMP NULL
```

**Two scheduled rhythms**
- `full_reconciliation` (every 24h): Pull CMDB, query Splunk tstats over 7d window, diff, update state, detect new gaps
- `alert_sweep` (every 15min): Check grace timers that have expired, send email for gaps still unresolved

**Decision tree for coverage status**

```
host=hostname in tstats (7d)       → GREEN
  else host=IP in tstats (7d)      → GREEN
    else _internal UF heartbeat    → YELLOW
      else                         → RED
```

**Email alerts via smtplib**
HTML table format, one summary email per sweep with all newly confirmed gaps. No external email service dependency.

## Risks / Trade-offs

| Risk | Mitigation |
|------|------------|
| CMDB contains stale/decommissioned assets | Detect via alert, allow manual exclusion list or auto-expunge after N days of no Splunk data |
| Grace period + 24h cycle means up to 30h delay from asset creation to alert | Acceptable for v1 — continuous monitoring catches it within the next cycle |
| All CI classes includes logical CIs (databases, clusters) that share IPs with their host | Coverage is at machine level; logical CIs on a covered host show as green. Document as intentional scope |
| Splunk tstats over all indexes may be expensive | Scope to specific index list, or use indexed fields. Consider summary/acceleration if needed |
