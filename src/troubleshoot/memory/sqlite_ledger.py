"""Local SQLite event ledger with deduplication and chronological queries."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS events (
    event_id     TEXT PRIMARY KEY,
    dedup_key    TEXT NOT NULL UNIQUE,
    summary      TEXT NOT NULL,
    category     TEXT NOT NULL,
    source       TEXT NOT NULL,
    os_type      TEXT NOT NULL,
    severity     TEXT NOT NULL,
    occurred_at  TEXT,
    recorded_at  TEXT NOT NULL,
    provenance   TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_events_occurred_at ON events (occurred_at);
CREATE INDEX IF NOT EXISTS idx_events_recorded_at ON events (recorded_at);
CREATE INDEX IF NOT EXISTS idx_events_category ON events (category);
CREATE INDEX IF NOT EXISTS idx_events_source ON events (source);
CREATE INDEX IF NOT EXISTS idx_events_os_type ON events (os_type);
"""


def _dt_to_iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _iso_to_dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value is not None else None


class SQLiteEventLedger:
    """Persistent, local-first ledger storing normalized EventRecord entries."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        if self.db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> SQLiteEventLedger:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def append(self, event: EventRecord) -> bool:
        """Insert an event. Returns False if a duplicate (by dedup_key) already exists."""
        cursor = self._conn.execute(
            """
            INSERT OR IGNORE INTO events (
                event_id, dedup_key, summary, category, source, os_type,
                severity, occurred_at, recorded_at, provenance, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.event_id,
                event.dedup_key(),
                event.summary,
                event.category,
                event.source.value,
                event.os_type.value,
                event.severity.value,
                _dt_to_iso(event.occurred_at),
                event.recorded_at.isoformat(),
                event.provenance,
                json.dumps(event.details, sort_keys=True),
            ),
        )
        self._conn.commit()
        return cursor.rowcount == 1

    def append_many(self, events: Iterable[EventRecord]) -> int:
        """Insert multiple events in one transaction. Returns count of newly inserted rows."""
        rows = [
            (
                event.event_id,
                event.dedup_key(),
                event.summary,
                event.category,
                event.source.value,
                event.os_type.value,
                event.severity.value,
                _dt_to_iso(event.occurred_at),
                event.recorded_at.isoformat(),
                event.provenance,
                json.dumps(event.details, sort_keys=True),
            )
            for event in events
        ]
        if not rows:
            return 0
        cursor = self._conn.executemany(
            """
            INSERT OR IGNORE INTO events (
                event_id, dedup_key, summary, category, source, os_type,
                severity, occurred_at, recorded_at, provenance, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self._conn.commit()
        return max(cursor.rowcount, 0)

    def get(self, event_id: str) -> EventRecord | None:
        row = self._conn.execute(
            "SELECT * FROM events WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        return self._row_to_event(row) if row is not None else None

    def query(
        self,
        *,
        source: EventSource | None = None,
        os_type: OSType | None = None,
        category: str | None = None,
        severity: EventSeverity | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        search: str | None = None,
        limit: int = 100,
    ) -> list[EventRecord]:
        """Query events ordered chronologically by COALESCE(occurred_at, recorded_at)."""
        clauses: list[str] = []
        params: list[Any] = []

        if source is not None:
            clauses.append("source = ?")
            params.append(source.value)
        if os_type is not None:
            clauses.append("os_type = ?")
            params.append(os_type.value)
        if category is not None:
            clauses.append("category = ?")
            params.append(category)
        if severity is not None:
            clauses.append("severity = ?")
            params.append(severity.value)
        if since is not None:
            clauses.append("COALESCE(occurred_at, recorded_at) >= ?")
            params.append(since.isoformat())
        if until is not None:
            clauses.append("COALESCE(occurred_at, recorded_at) <= ?")
            params.append(until.isoformat())
        if search:
            clauses.append("(LOWER(summary) LIKE ? OR LOWER(provenance) LIKE ?)")
            pattern = f"%{search.strip().lower()}%"
            params.extend([pattern, pattern])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT * FROM events
            {where}
            ORDER BY COALESCE(occurred_at, recorded_at) ASC, recorded_at ASC
            LIMIT ?
        """
        params.append(limit)
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_event(row) for row in rows]

    def delete(self, event_id: str) -> bool:
        """Delete an event by ID. Returns True if a row was removed."""
        cursor = self._conn.execute("DELETE FROM events WHERE event_id = ?", (event_id,))
        self._conn.commit()
        return cursor.rowcount == 1

    def count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM events").fetchone()
        return int(row[0])

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> EventRecord:
        return EventRecord(
            event_id=row["event_id"],
            summary=row["summary"],
            category=row["category"],
            source=EventSource(row["source"]),
            os_type=OSType(row["os_type"]),
            severity=EventSeverity(row["severity"]),
            occurred_at=_iso_to_dt(row["occurred_at"]),
            recorded_at=datetime.fromisoformat(row["recorded_at"]),
            provenance=row["provenance"],
            details=json.loads(row["details_json"]),
        )
