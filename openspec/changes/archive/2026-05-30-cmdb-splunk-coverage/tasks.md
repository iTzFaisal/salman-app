## 1. Project Setup

- [x] 1.1 Initialize Python project with pyproject.toml and `uv venv --python 3.12.13`
- [x] 1.2 Add dependencies via `uv add`: requests, APScheduler, Flask (gunicorn/waitress optional)
- [x] 1.3 Create main entry point with CLI argument parsing (config path)

## 2. SQLite State Layer

- [x] 2.1 Create database module with schema initialization (assets + alert_log tables)
- [x] 2.2 Implement asset CRUD: upsert asset, update status, query by status
- [x] 2.3 Implement alert log: insert alert, mark resolved, query history
- [x] 2.4 Implement database migration support (if schema changes in future)

## 3. ServiceNow CMDB Integration

- [x] 3.1 Create ServiceNow client with configurable base URL, username, password
- [x] 3.2 Implement paginated fetch of all CI classes from /api/now/cmdb/instances
- [x] 3.3 Map CMDB response to asset model (ip, hostname, ci_class, ci_name)
- [x] 3.4 Handle error cases: unreachable API, auth failure, rate limiting

## 4. Splunk Coverage Check

- [x] 4.1 Create Splunk client with auth support (basic or token) to search/jobs endpoint
- [x] 4.2 Implement tstats query by hostname: | tstats count where index=* by host
- [x] 4.3 Implement tstats fallback query by IP
- [x] 4.4 Implement forwarder heartbeat check via _internal index
- [x] 4.5 Implement the full coverage decision tree (hostname → IP → heartbeat → RED)

## 5. Reconciliation Scheduler

- [x] 5.1 Implement full_reconciliation job: fetch CMDB → query Splunk → diff → update DB
- [x] 5.2 Handle new assets (insert), removed assets (graceful handling), status changes
- [x] 5.3 Implement grace timer logic: set grace_start on RED, clear if coverage restored
- [x] 5.4 Implement alert_sweep job: check expired grace timers → send email

## 6. Email Alerting

- [x] 6.1 Create email module with smtplib, configurable SMTP server and credentials
- [x] 6.2 Build HTML email template with table of unresolved gaps
- [x] 6.3 Implement batch alerting: one email per sweep with all new gaps
- [x] 6.4 Ensure no duplicate alerts for same asset (guard by alert_sent flag)

## 7. Embedded Flask Dashboard

- [x] 7.1 Create Flask app with dashboard route showing coverage summary (counts, percentages)
- [x] 7.2 Implement per-asset status table with color-coded rows
- [x] 7.3 Add filters: by status (GREEN/YELLOW/RED/GRAY), by CI class
- [x] 7.4 Add alert history page showing past alerts with timestamps
- [x] 7.5 Integrate APScheduler alongside Flask (single process)

## 8. Configuration and Packaging

- [x] 8.1 Create configuration file format (YAML or env-based) with all settings
- [x] 8.2 Support configurable: CMDB/Splunk endpoints, schedule intervals, grace period, email settings
- [x] 8.3 Add startup script and README with setup instructions
- [x] 8.4 Add manual exclusion list for known false-positive assets
