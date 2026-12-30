"""Unit tests for entity extraction, historical retrieval, and causal reasoning."""

from datetime import datetime, timezone

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.intelligence import (
    CausalReasoner,
    IncidentRetriever,
    extract_entities,
    extract_event_entities,
)
from troubleshoot.memory import SQLiteEventLedger


def test_extract_entities_normalizes_terms_and_executables() -> None:
    entities = extract_entities(
        "Disabled Windows virtual memory (pagefile) before game.exe crashed with OOM."
    )
    by_name = {e.name: e.kind for e in entities}

    assert by_name["game.exe"] == "executable"
    assert by_name["pagefile"] == "subsystem"
    assert by_name["windows"] == "software"
    assert by_name["crash"] == "symptom"
    assert by_name["out of memory"] == "symptom"


def test_extract_event_entities_includes_details_message() -> None:
    event = EventRecord(
        summary="Application Error #1000",
        category="windows_event",
        source=EventSource.WINDOWS_EVENT_LOG,
        os_type=OSType.WINDOWS,
        severity=EventSeverity.ERROR,
        details={"message": "Faulting application: cyberpunk.exe, GPU driver reset"},
    )
    names = {e.name for e in extract_event_entities(event)}
    assert {"cyberpunk.exe", "gpu", "driver"} <= names


def test_retriever_ranks_relevant_historical_events_first() -> None:
    e_pagefile = EventRecord(
        summary="Disabled Windows pagefile for testing",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        occurred_at=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
    )
    e_audio = EventRecord(
        summary="Changed Bluetooth headset volume",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        occurred_at=datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc),
    )

    with SQLiteEventLedger() as ledger:
        ledger.append_many([e_pagefile, e_audio])
        retriever = IncidentRetriever(ledger)
        results = retriever.search("Windows pagefile issue")

    assert len(results) == 1
    assert results[0].event.event_id == e_pagefile.event_id
    assert "pagefile" in results[0].shared_entities


def test_mvp_scenario_reasoner_links_earlier_change_to_later_crash() -> None:
    t_install = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)
    t_pagefile = datetime(2026, 12, 19, 14, 0, tzinfo=timezone.utc)
    t_crash = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)

    install = EventRecord(
        summary="Installed CachyOS dual-boot alongside Windows 11",
        category="installation",
        source=EventSource.CONVERSATION,
        os_type=OSType.LINUX,
        occurred_at=t_install,
    )
    pagefile_change = EventRecord(
        summary="Disabled Windows pagefile to save disk space",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        occurred_at=t_pagefile,
    )
    crash = EventRecord(
        summary="Game crashed to desktop due to Windows pagefile / out of memory",
        category="crash",
        source=EventSource.WINDOWS_EVENT_LOG,
        os_type=OSType.WINDOWS,
        severity=EventSeverity.ERROR,
        occurred_at=t_crash,
    )

    with SQLiteEventLedger() as ledger:
        ledger.append_many([install, pagefile_change, crash])
        reasoner = CausalReasoner(ledger)
        hypotheses = reasoner.hypothesize(crash, limit=5)

    assert len(hypotheses) >= 2
    top = hypotheses[0]
    assert top.cause_event.event_id == pagefile_change.event_id
    assert top.confidence >= 0.5
    assert "pagefile" in top.shared_evidence
    assert any("pagefile" in check.lower() for check in top.recommended_checks)
