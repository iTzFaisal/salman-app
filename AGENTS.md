# CMDB-Splunk Coverage — Agent Guide

## Python management

Always use `uv`. Venv is at `.venv/`.

```bash
uv venv --python 3.12.13
uv sync
```

## Run the daemon

```bash
uv run python -m cmdb_splunk_coverage.main --config config.yaml
```

## Run tests

```bash
uv run python -m pytest
uv run python -m pytest tests/test_something.py -v
```

No linters, formatters, or type-checkers are configured. No CI.

## Package structure

Standard `src/` layout. Package name: `cmdb_splunk_coverage`. Built with `hatchling`.

```

src/cmdb_splunk_coverage/
  main.py          — entrypoint: arg parse → config → DB → clients → scheduler → dashboard
  config.py        — YAML config with per-field env var overrides
  db.py            — SQLite (WAL mode, row factory), 3 tables: assets, alert_log, schema_version
  servicenow.py    — paginated REST client for ServiceNow CMDB
  splunk.py        — REST client for Splunk search jobs (create → poll → results → delete)
  email_alerter.py — SMTP alert sender (HTML table, optional TLS)
  dashboard.py     — Flask blueprint (inline HTML templates, no template files)
  reconciler.py    — orchestrates full_reconciliation + alert_sweep
```

## Config

`config.yaml` with env var overrides. See `config.py:149` for all env var names. Every field has a sensible default — missing file is not an error.

## Testing quirks

- Splunk tests use `requests-mock` with XML job creation + JSON status/results.
- DB tests use `:memory:` SQLite. WAL pragma is harmless in-memory.
- Dashboard tests create a fresh Flask app + blueprint per fixture.
- Reconciler tests are fully mocked via `MagicMock`.
- Email tests patch `smtplib.SMTP`.
- No integration tests — every test is unit-level.

## Important architecture details

- **Logging**: configured in `main()` via `logging.basicConfig` (not in `__init__.py`).
- **Conditional migration**: `db.migrate()` compares `current_schema_version` to `DB_SCHEMA_VERSION`; no real migrations exist yet (schema version is always 1).
- **Coverage decision tree** (in `splunk.py:151`): hostname tstats → IP tstats → forwarder heartbeat → RED.
- **Grace period logic** (in `reconciler.py`): full_reconciliation tracks state, alert_sweep uses UTC timestamps to find expired entries.
- **Dashboard**: registered as a Blueprint on a module-level `Flask` instance in `dashboard.py:7`. No templates directory — all HTML is inline strings.

## OpenSpec

The repo uses OpenSpec with schema `spec-driven`. Changes live in `openspec/changes/` (archived), specs in `openspec/specs/`.

## What is NOT in this repo

- No CI/CD config
- No Dockerfile or compose file
- No Makefile, justfile, or task runner
- No pre-commit hooks
- No linter/formatter config
- No type checking
