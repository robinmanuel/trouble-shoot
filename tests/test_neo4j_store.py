"""Unit tests for Neo4jEventGraph using a recording Cypher runner."""

from datetime import datetime, timezone
from typing import Any

import pytest

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.memory import Neo4jEventGraph, SQLiteEventLedger


class RecordingRunner:
    def __init__(self, responses: list[dict[str, Any]] | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.responses = responses or []

    def __call__(self, query: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        self.calls.append((query, params))
        return list(self.responses)


def test_ensure_constraints_runs_idempotent_queries() -> None:
    runner = RecordingRunner()
    with Neo4jEventGraph(runner=runner) as graph:
        graph.ensure_constraints()

    assert len(runner.calls) == 4
    assert all("IF NOT EXISTS" in q for q, _ in runner.calls)


def test_sync_from_ledger_upserts_all_events() -> None:
    ts = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    e1 = EventRecord(
        summary="Disabled Windows pagefile",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        occurred_at=ts,
        details={"previous": "auto"},
    )
    e2 = EventRecord(
        summary="Game crashed to desktop",
        category="crash",
        source=EventSource.WINDOWS_EVENT_LOG,
        os_type=OSType.WINDOWS,
        severity=EventSeverity.ERROR,
    )

    runner = RecordingRunner()
    with SQLiteEventLedger() as ledger, Neo4jEventGraph(runner=runner) as graph:
        ledger.append_many([e1, e2])
        synced = graph.sync_from_ledger(ledger)

    assert synced == 2
    assert len(runner.calls) == 2
    summaries = {params["summary"] for _, params in runner.calls}
    assert summaries == {"Disabled Windows pagefile", "Game crashed to desktop"}
    first_params = runner.calls[0][1]
    assert first_params["dedup_key"] == e1.dedup_key()
    assert first_params["occurred_at"] == ts.isoformat()


def test_link_events_validates_relationship_type() -> None:
    runner = RecordingRunner()
    with Neo4jEventGraph(runner=runner) as graph:
        graph.link_events("ev1", "ev2", "PRECEDED_CRASH", properties={"confidence": 0.7})
        assert len(runner.calls) == 1
        query, params = runner.calls[0]
        assert "MERGE (a)-[r:PRECEDED_CRASH]->(b)" in query
        assert params == {"from_id": "ev1", "to_id": "ev2", "props": {"confidence": 0.7}}

        with pytest.raises(ValueError):
            graph.link_events("ev1", "ev2", "BAD_REL]->(x) DELETE x //")


def test_find_related_events_returns_rows() -> None:
    expected = [{"event_id": "ev1", "summary": "Disabled pagefile", "relationship": "PRECEDED"}]
    runner = RecordingRunner(responses=expected)
    with Neo4jEventGraph(runner=runner) as graph:
        rows = graph.find_related_events("ev2", limit=5)

    assert rows == expected
    assert runner.calls[0][1] == {"event_id": "ev2", "limit": 5}


def test_missing_password_without_runner_raises() -> None:
    with pytest.raises(ValueError):
        Neo4jEventGraph(password=None)
