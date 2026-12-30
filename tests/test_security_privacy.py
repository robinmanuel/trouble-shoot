"""Security and privacy tests for redaction, injection guards, and fail-closed repairs."""

import pytest

from troubleshoot.core import EventRecord, EventSource, redact_event, redact_sensitive_text
from troubleshoot.diagnostics import RepairAction, RepairExecutor
from troubleshoot.memory import Neo4jEventGraph, SQLiteEventLedger


def test_redact_sensitive_text_masks_secrets_and_paths() -> None:
    sample = (
        "Failed calling API with AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz123, "
        "Authorization: Bearer abcdefghijklmnop123456, "
        "password=supersecret, "
        r"path C:\Users\Alice\AppData\Local\app.log and /home/alice/.config/app"
    )
    redacted = redact_sensitive_text(sample)

    assert "AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz123" not in redacted
    assert "[REDACTED_API_KEY]" in redacted
    assert "abcdefghijklmnop123456" not in redacted
    assert "[REDACTED_TOKEN]" in redacted
    assert "supersecret" not in redacted
    assert "password=[REDACTED]" in redacted
    assert r"C:\Users\<USER>" in redacted
    assert "/home/<USER>" in redacted


def test_redact_event_returns_sanitized_copy_without_mutating_original() -> None:
    original = EventRecord(
        summary="Crash log in C:\\Users\\Robin\\game.log",
        category="error",
        source=EventSource.CONVERSATION,
        provenance="api_key=my_secret_value",
        details={"nested": {"token": "token=xyz123456", "notes": ["ok", "sk-1234567890abcdef"]}},
    )
    sanitized = redact_event(original)

    assert "Robin" not in sanitized.summary
    assert "my_secret_value" not in sanitized.provenance
    assert "sk-1234567890abcdef" not in str(sanitized.details)
    # Original remains untouched.
    assert "Robin" in original.summary


def test_repair_executor_is_fail_closed_by_default() -> None:
    ran = False

    def spy_runner(_: list[str]) -> tuple[int, str, str]:
        nonlocal ran
        ran = True
        return 0, "", ""

    action = RepairAction(title="Dangerous command", command=["cmd", "/c", "echo hi"], description="Test")
    result = RepairExecutor(runner=spy_runner).execute(action)

    assert result.approved is False
    assert result.executed is False
    assert ran is False


def test_sqlite_ledger_search_is_parameterized_against_sql_injection() -> None:
    with SQLiteEventLedger() as ledger:
        ledger.append(
            EventRecord(summary="Safe event", category="observation", source=EventSource.CONVERSATION)
        )
        results = ledger.query(search="' OR '1'='1")
        assert results == []
        assert ledger.count() == 1


def test_neo4j_link_events_blocks_cypher_injection() -> None:
    with Neo4jEventGraph(runner=lambda q, p: []) as graph:
        with pytest.raises(ValueError):
            graph.link_events("a", "b", "RELATED]->(n) DETACH DELETE n //")
