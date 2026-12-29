"""Unit tests for the SQLite event ledger."""

from datetime import datetime, timezone
from pathlib import Path

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.memory import SQLiteEventLedger


def _make_event(
    summary: str,
    *,
    category: str = "config_change",
    source: EventSource = EventSource.CONVERSATION,
    os_type: OSType = OSType.WINDOWS,
    severity: EventSeverity = EventSeverity.INFO,
    occurred_at: datetime | None = None,
    provenance: str = "user_chat",
    details: dict | None = None,
) -> EventRecord:
    return EventRecord(
        summary=summary,
        category=category,
        source=source,
        os_type=os_type,
        severity=severity,
        occurred_at=occurred_at,
        provenance=provenance,
        details=details or {},
    )


def test_append_and_persist_across_reopen(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "events.db"
    ts = datetime(2026, 12, 20, 14, 30, tzinfo=timezone.utc)
    event = _make_event(
        "Disabled Windows pagefile",
        occurred_at=ts,
        details={"previous": "system_managed", "current": "disabled"},
    )

    with SQLiteEventLedger(db_path) as ledger:
        assert ledger.append(event) is True
        assert ledger.count() == 1

    with SQLiteEventLedger(db_path) as ledger:
        loaded = ledger.get(event.event_id)
        assert loaded is not None
        assert loaded.summary == "Disabled Windows pagefile"
        assert loaded.occurred_at == ts
        assert loaded.details == {"previous": "system_managed", "current": "disabled"}


def test_deduplication_on_append_and_append_many() -> None:
    ts = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
    first = _make_event("Installed CachyOS dual-boot", occurred_at=ts)
    duplicate = _make_event("installed cachyos dual-boot ", occurred_at=ts)
    second = _make_event("Game crashed to desktop", category="crash", severity=EventSeverity.ERROR)

    with SQLiteEventLedger() as ledger:
        assert ledger.append(first) is True
        assert ledger.append(duplicate) is False
        assert ledger.count() == 1

        inserted = ledger.append_many([duplicate, second])
        assert inserted == 1
        assert ledger.count() == 2


def test_query_chronological_and_filters() -> None:
    t1 = datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 19, 8, 0, tzinfo=timezone.utc)
    t3 = datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc)

    e1 = _make_event("Installed CachyOS", os_type=OSType.LINUX, source=EventSource.LINUX_JOURNAL, occurred_at=t1)
    e2 = _make_event("Disabled Windows pagefile", occurred_at=t2)
    e3 = _make_event(
        "Game crash: out of memory",
        category="crash",
        source=EventSource.WINDOWS_EVENT_LOG,
        severity=EventSeverity.ERROR,
        occurred_at=t3,
    )

    with SQLiteEventLedger() as ledger:
        ledger.append_many([e3, e1, e2])

        all_events = ledger.query()
        assert [e.event_id for e in all_events] == [e1.event_id, e2.event_id, e3.event_id]

        crashes = ledger.query(category="crash", severity=EventSeverity.ERROR)
        assert [e.event_id for e in crashes] == [e3.event_id]

        since_t2 = ledger.query(since=t2, until=t2)
        assert [e.event_id for e in since_t2] == [e2.event_id]

        searched = ledger.query(search="pagefile")
        assert [e.event_id for e in searched] == [e2.event_id]

        linux_only = ledger.query(os_type=OSType.LINUX)
        assert [e.event_id for e in linux_only] == [e1.event_id]

        assert len(ledger.query(limit=2)) == 2


def test_delete_and_unknown_timestamp() -> None:
    event = _make_event("Driver updated recently", occurred_at=None)

    with SQLiteEventLedger() as ledger:
        assert ledger.append(event) is True
        loaded = ledger.get(event.event_id)
        assert loaded is not None
        assert loaded.occurred_at is None

        assert ledger.delete(event.event_id) is True
        assert ledger.delete(event.event_id) is False
        assert ledger.count() == 0
