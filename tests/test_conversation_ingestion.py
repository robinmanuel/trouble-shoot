"""Unit tests for conversational event parsing and ingestion pipeline."""

from datetime import datetime, timezone

from troubleshoot.core.models import EventSeverity, EventSource, OSType
from troubleshoot.ingestion import ConversationEventParser, ConversationIngestionPipeline
from troubleshoot.memory import SQLiteEventLedger


def test_parser_extracts_multi_clause_dual_boot_scenario() -> None:
    parser = ConversationEventParser(default_os_type=OSType.WINDOWS)
    message = (
        "Installed CachyOS alongside Windows 11. "
        "Disabled the Windows pagefile, and game crashed to desktop."
    )
    events = parser.parse(message, provenance="chat_session_1")

    assert len(events) == 3

    install, config, crash = events
    assert install.category == "installation"
    assert install.os_type == OSType.WINDOWS or install.os_type == OSType.LINUX
    assert install.source == EventSource.CONVERSATION
    assert install.provenance == "chat_session_1"

    assert config.category == "config_change"
    assert config.os_type == OSType.WINDOWS
    assert config.severity == EventSeverity.INFO

    assert crash.category == "crash"
    assert crash.severity == EventSeverity.ERROR
    assert crash.occurred_at is None
    assert crash.details["extractor"] == "rule_based_v1"


def test_parser_infers_linux_and_windows_os_hints() -> None:
    parser = ConversationEventParser(default_os_type=OSType.UNKNOWN)
    events = parser.parse(
        "Updated CachyOS kernel. BSOD occurred after registry edit."
    )
    assert [e.os_type for e in events] == [OSType.LINUX, OSType.WINDOWS]
    assert [e.category for e in events] == ["installation", "crash"]


def test_parser_ignores_empty_text() -> None:
    parser = ConversationEventParser()
    assert parser.parse("   \n  ") == []


def test_pipeline_persists_and_deduplicates_events() -> None:
    ts = datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc)
    message = "Disabled Windows pagefile. Game crashed later."

    with SQLiteEventLedger() as ledger:
        pipeline = ConversationIngestionPipeline(ledger)

        first = pipeline.ingest(message, occurred_at=ts, provenance="chat_1")
        assert len(first.parsed) == 2
        assert first.inserted_count == 2
        assert ledger.count() == 2

        second = pipeline.ingest(message, occurred_at=ts, provenance="chat_1")
        assert len(second.parsed) == 2
        assert second.inserted_count == 0
        assert ledger.count() == 2

        stored = ledger.query(category="config_change")
        assert len(stored) == 1
        assert "pagefile" in stored[0].summary.lower()
