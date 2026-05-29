# CMDB-Splunk Coverage

A standalone Python daemon that periodically reconciles ServiceNow CMDB assets against Splunk coverage and alerts on gaps.

## Architecture

- Fetches all CI classes from ServiceNow CMDB via REST API
- Checks Splunk coverage via tstats (hostname match first, IP fallback, forwarder heartbeat)
- Tracks coverage state in SQLite with a configurable grace period before alerting
- Embedded Flask dashboard for real-time visibility
- Email alerts for confirmed coverage gaps

## Quick Start

### Prerequisites

- Python 3.12+ (via `uv`)
- Network access to ServiceNow and Splunk APIs

### Setup

```bash
uv venv --python 3.12.13
source .venv/bin/activate
uv sync
```

### Configuration

Copy and edit the example config:

```bash
cp config.yaml /etc/cmdb-splunk-coverage/config.yaml
# Edit with your ServiceNow, Splunk, and email settings
```

All settings can be overridden via environment variables (see `config.py`).

### Running

```bash
python -m cmdb_splunk_coverage.main --config /etc/cmdb-splunk-coverage/config.yaml
```

Or use the startup script:

```bash
CONFIG_PATH=/etc/cmdb-splunk-coverage/config.yaml ./run.sh
```

The dashboard is available at `http://<host>:5000`.

## Scheduled Rhythms

- **Full reconciliation** (default: every 24h): Pull CMDB, query Splunk tstats, diff, update state
- **Alert sweep** (default: every 15min): Check expired grace timers, send email alerts

## Coverage Status

| Status | Meaning |
|--------|---------|
| GREEN  | Asset found in Splunk tstats (by hostname or IP) |
| YELLOW | No tstats match, but forwarder heartbeat detected |
| RED    | No coverage detected, grace timer may be running |
| GRAY   | Asset in DB but not yet checked |

## Grace Period

When an asset first becomes RED, a 6-hour grace timer starts. If coverage is restored within the grace period, no alert is sent. If the timer expires with the asset still RED, an email alert is dispatched.

## Exclusion List

Add known false-positive assets to the `exclusion_list` in config.yaml to skip coverage checks for them.
