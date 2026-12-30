"""Basic unit tests for core models and configuration."""

from datetime import datetime, timezone

from troubleshoot.core.config import Settings
from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType


def test_event_record_dedup_key_is_deterministic() -> None:
    ts = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)
    a = EventRecord(
        summary="Disabled Windows pagefile",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        severity=EventSeverity.INFO,
        occurred_at=ts,
        provenance="user_chat",
    )
    b = EventRecord(
        summary="disabled windows pagefile ",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        severity=EventSeverity.INFO,
        occurred_at=ts,
        provenance="user_chat",
    )
    assert a.dedup_key() == b.dedup_key()


def test_event_record_allows_unknown_timestamp() -> None:
    event = EventRecord(
        summary="Game crashed to desktop",
        category="crash",
        source=EventSource.CONVERSATION,
    )
    assert event.occurred_at is None
    assert len(event.dedup_key()) == 64


def test_settings_from_env_defaults() -> None:
    settings = Settings.from_env()
    assert settings.sqlite_path.name == "events.db"
    assert settings.gemini_model == "gemini-2.5-flash"
