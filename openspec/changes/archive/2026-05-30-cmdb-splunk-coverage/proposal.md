## Why

On-prem assets are tracked in ServiceNow CMDB but there's no systematic way to verify they're sending logs to Splunk. Security blind spots emerge when assets exist in CMDB but aren't covered by Splunk — and there's no automated process to detect those gaps. We need continuous visibility into which known assets are actually being monitored.

## What Changes

- Build a standalone Python daemon that periodically reconciles CMDB assets against Splunk coverage
- Pull all CI classes from ServiceNow CMDB via REST API
- Query Splunk via tstats to determine if each asset has sent logs in the last 7 days
- Match by hostname first, then by IP as fallback
- Track coverage state in SQLite with a 6-hour grace period before alerting
- Provide an embedded Flask dashboard showing real-time coverage status
- Send email alerts when new coverage gaps are detected

## Capabilities

### New Capabilities
- `asset-coverage-reconciliation`: Periodically fetch all CI classes from ServiceNow CMDB, match against Splunk log presence by hostname then IP, and persist coverage state to SQLite
- `coverage-dashboard`: Embedded Flask web UI showing coverage percentage, per-asset status table with filters, and alert history
- `gap-alerting`: Email notifications for newly detected coverage gaps after a configurable grace period (default 6 hours)

### Modified Capabilities

None — this is a new tool, not modifying existing capabilities.

## Impact

New Python project with dependencies on:
- `requests` for ServiceNow and Splunk REST APIs
- `APScheduler` for continuous scheduling of reconciliation and alert sweeps
- `Flask` for embedded web dashboard
- `sqlite3` (stdlib) for persistent state
- `smtplib` (stdlib) for email alerts

No changes to existing infrastructure. The tool runs standalone alongside Splunk.
