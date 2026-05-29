import sqlite3
from datetime import datetime, timezone
from typing import Any


DB_SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS assets (
    ip TEXT PRIMARY KEY,
    hostname TEXT NOT NULL,
    ci_class TEXT NOT NULL DEFAULT '',
    ci_name TEXT NOT NULL DEFAULT '',
    first_seen TIMESTAMP NOT NULL,
    last_seen_splunk TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'GRAY',
    grace_start TIMESTAMP,
    alert_sent BOOLEAN NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS alert_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ip TEXT NOT NULL,
    hostname TEXT NOT NULL,
    triggered_at TIMESTAMP NOT NULL,
    resolved_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY
);

INSERT OR IGNORE INTO schema_version (version) VALUES (1);
"""


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self._conn: sqlite3.Connection | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode=WAL")
        return self._conn

    def initialize(self) -> None:
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    # ── Asset CRUD ──────────────────────────────────────────

    def upsert_asset(
        self,
        ip: str,
        hostname: str,
        ci_class: str = "",
        ci_name: str = "",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            """INSERT INTO assets (ip, hostname, ci_class, ci_name, first_seen)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(ip) DO UPDATE SET
                 hostname = excluded.hostname,
                 ci_class = excluded.ci_class,
                 ci_name = excluded.ci_name""",
            (ip, hostname, ci_class, ci_name, now),
        )
        self.conn.commit()

    def update_status(
        self,
        ip: str,
        status: str,
        last_seen_splunk: str | None = None,
        grace_start: str | None = None,
        alert_sent: bool = False,
    ) -> None:
        self.conn.execute(
            """UPDATE assets
               SET status = ?,
                   last_seen_splunk = COALESCE(?, last_seen_splunk),
                   grace_start = ?,
                   alert_sent = ?
               WHERE ip = ?""",
            (status, last_seen_splunk, grace_start, int(alert_sent), ip),
        )
        self.conn.commit()

    def clear_grace(self, ip: str) -> None:
        self.conn.execute(
            "UPDATE assets SET grace_start = NULL, alert_sent = 0 WHERE ip = ?",
            (ip,),
        )
        self.conn.commit()

    def get_asset(self, ip: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM assets WHERE ip = ?", (ip,)
        ).fetchone()
        return dict(row) if row else None

    def get_assets_by_status(self, status: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM assets WHERE status = ?", (status,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_all_assets(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM assets").fetchall()
        return [dict(r) for r in rows]

    def get_assets_by_ci_class(self, ci_class: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM assets WHERE ci_class = ?", (ci_class,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_distinct_ci_classes(self) -> list[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT ci_class FROM assets ORDER BY ci_class"
        ).fetchall()
        return [r["ci_class"] for r in rows]

    def asset_exists(self, ip: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM assets WHERE ip = ?", (ip,)
        ).fetchone()
        return row is not None

    def delete_asset(self, ip: str) -> None:
        self.conn.execute("DELETE FROM assets WHERE ip = ?", (ip,))
        self.conn.commit()

    # ── Alert log ───────────────────────────────────────────

    def insert_alert(self, ip: str, hostname: str) -> int:
        now = datetime.now(timezone.utc).isoformat()
        cur = self.conn.execute(
            "INSERT INTO alert_log (ip, hostname, triggered_at) VALUES (?, ?, ?)",
            (ip, hostname, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def mark_alert_resolved(self, alert_id: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            "UPDATE alert_log SET resolved_at = ? WHERE id = ?",
            (now, alert_id),
        )
        self.conn.commit()

    def get_alert_history(
        self,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM alert_log ORDER BY triggered_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Schema migration ────────────────────────────────────

    @property
    def current_schema_version(self) -> int:
        row = self.conn.execute(
            "SELECT MAX(version) FROM schema_version"
        ).fetchone()
        return row[0] if row and row[0] else 0

    def migrate(self) -> None:
        current = self.current_schema_version
        if current < DB_SCHEMA_VERSION:
            # Placeholder for future migrations
            self.conn.execute(
                "INSERT OR REPLACE INTO schema_version (version) VALUES (?)",
                (DB_SCHEMA_VERSION,),
            )
            self.conn.commit()

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
