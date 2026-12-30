"""Unit tests for GraphBuilder and approval-based RepairExecutor."""

from datetime import datetime, timezone
from typing import Any

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.diagnostics import RepairAction, RepairExecutor
from troubleshoot.intelligence import GraphBuilder
from troubleshoot.memory import Neo4jEventGraph, SQLiteEventLedger


class RecordingCypherRunner:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, query: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        self.calls.append((query, params))
        return []


def test_graph_builder_syncs_events_and_creates_causal_links() -> None:
    pagefile_change = EventRecord(
        summary="Disabled Windows pagefile",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        occurred_at=datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc),
    )
    crash = EventRecord(
        summary="Game crashed due to Windows pagefile exhaustion",
        category="crash",
        source=EventSource.WINDOWS_EVENT_LOG,
        os_type=OSType.WINDOWS,
        severity=EventSeverity.ERROR,
        occurred_at=datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc),
    )

    cypher = RecordingCypherRunner()
    with SQLiteEventLedger() as ledger, Neo4jEventGraph(runner=cypher) as graph:
        ledger.append_many([pagefile_change, crash])
        report = GraphBuilder(ledger, graph, min_confidence=0.4).build()

    assert report.synced_events == 2
    assert report.links_created >= 1
    link_calls = [c for c in cypher.calls if "POTENTIALLY_CAUSED" in c[0]]
    assert len(link_calls) == report.links_created
    assert link_calls[0][1]["from_id"] == pagefile_change.event_id
    assert link_calls[0][1]["to_id"] == crash.event_id
    assert "pagefile" in link_calls[0][1]["props"]["shared_evidence"]


def test_repair_executor_denies_by_default_and_audits() -> None:
    executed: list[list[str]] = []
    action = RepairAction(
        title="Re-enable automatic pagefile",
        command=["powershell", "-Command", "Write-Output ok"],
        description="Restores system-managed virtual memory.",
    )

    with SQLiteEventLedger() as ledger:
        executor = RepairExecutor(
            runner=lambda cmd: (executed.append(cmd) or (0, "ok", "")),
            ledger=ledger,
        )
        result = executor.execute(action)

        assert result.approved is False
        assert result.executed is False
        assert executed == []

        audit_events = ledger.query(source=EventSource.REPAIR_ACTION)
        assert len(audit_events) == 1
        assert audit_events[0].details["status"] == "denied"


def test_repair_executor_runs_when_approved_and_records_outcome() -> None:
    action = RepairAction(
        title="Verify system files",
        command=["sfc", "/verifyonly"],
        description="Runs read-only Windows system file check.",
        risk_level="low",
    )

    with SQLiteEventLedger() as ledger:
        executor = RepairExecutor(
            approver=lambda _: True,
            runner=lambda cmd: (0, "no integrity violations", ""),
            ledger=ledger,
        )
        result = executor.execute(action)

        assert result.approved is True
        assert result.executed is True
        assert result.returncode == 0
        assert result.stdout == "no integrity violations"

        audit = ledger.query(source=EventSource.REPAIR_ACTION)
        assert len(audit) == 1
        assert audit[0].details["status"] == "succeeded"
        assert audit[0].severity == EventSeverity.INFO


def test_repair_executor_records_failure_outcome() -> None:
    action = RepairAction(
        title="Failing diagnostic",
        command=["false"],
        description="Simulates non-zero exit.",
    )

    with SQLiteEventLedger() as ledger:
        executor = RepairExecutor(
            approver=lambda _: True,
            runner=lambda cmd: (1, "", "permission denied"),
            ledger=ledger,
        )
        result = executor.execute(action)

        assert result.executed is True
        assert result.returncode == 1
        audit = ledger.query(source=EventSource.REPAIR_ACTION)
        assert audit[0].details["status"] == "failed"
        assert audit[0].severity == EventSeverity.ERROR
