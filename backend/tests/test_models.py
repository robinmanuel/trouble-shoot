"""Basic unit tests for core models and configuration."""

from datetime import datetime, timezone
from pathlib import Path

from _pytest.monkeypatch import MonkeyPatch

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


def test_settings_from_env_defaults(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    settings = Settings.from_env(env_path=None)
    assert settings.sqlite_path.name == "events.db"
    assert settings.gemini_model == "gemini-2.5-flash"


def test_settings_loads_dotenv_without_overriding_env(
    tmp_path: Path,
    monkeypatch: MonkeyPatch,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\nGEMINI_API_KEY=from_file\nGEMINI_MODEL=gemini-test\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "from_env")

    settings = Settings.from_env(env_path=env_file)
    assert settings.gemini_api_key == "from_file"
    assert settings.gemini_model == "from_env"
