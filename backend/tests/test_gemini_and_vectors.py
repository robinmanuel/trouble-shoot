"""Unit tests for GeminiAdvisor and LocalVectorIndex."""

from pathlib import Path

import pytest

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.intelligence import GeminiAdvisor, Hypothesis
from troubleshoot.memory import LocalVectorIndex, SQLiteEventLedger


def test_gemini_advisor_redacts_secrets_before_calling_generator() -> None:
    captured: list[str] = []

    def fake_gen(prompt: str) -> str:
        captured.append(prompt)
        return "Re-enable the Windows pagefile and monitor commit charge."

    cause = EventRecord(
        summary="Disabled Windows pagefile with key AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz123",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
    )
    incident = EventRecord(
        summary=r"Game crashed from C:\Users\Robin\Games\game.exe",
        category="crash",
        source=EventSource.WINDOWS_EVENT_LOG,
        os_type=OSType.WINDOWS,
        severity=EventSeverity.ERROR,
    )
    hyp = Hypothesis(
        cause_event=cause,
        confidence=0.82,
        rationale="Preceded crash",
        shared_evidence=("pagefile",),
        recommended_checks=("Check pagefile",),
    )

    advisor = GeminiAdvisor(generator=fake_gen)
    answer = advisor.explain_incident(incident, [hyp])

    assert "pagefile" in answer.lower()
    assert len(captured) == 1
    assert "AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz123" not in captured[0]
    assert "[REDACTED_API_KEY]" in captured[0]
    assert "Robin" not in captured[0]
    assert r"C:\Users\<USER>" in captured[0]


def test_gemini_advisor_extract_entities_parses_fenced_json() -> None:
    advisor = GeminiAdvisor(
        generator=lambda _: '```json\n[{"name": "pagefile", "kind": "subsystem"}]\n```'
    )
    entities = advisor.extract_entities("Disabled pagefile")
    assert entities == [{"name": "pagefile", "kind": "subsystem"}]


def test_gemini_advisor_requires_api_key_without_generator() -> None:
    with pytest.raises(ValueError):
        GeminiAdvisor(api_key=None)


def test_local_vector_index_ranks_and_persists(tmp_path: Path) -> None:
    e1 = EventRecord(
        summary="Disabled Windows pagefile virtual memory",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
    )
    e2 = EventRecord(
        summary="Updated Wi-Fi Bluetooth audio firmware",
        category="installation",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
    )

    with SQLiteEventLedger() as ledger:
        ledger.append_many([e1, e2])
        index = LocalVectorIndex()
        assert index.index_ledger(ledger) == 2

    hits = index.search("pagefile virtual memory issue", limit=2)
    assert hits
    assert hits[0].event_id == e1.event_id

    save_path = tmp_path / "vectors.json"
    index.save(save_path)
    loaded = LocalVectorIndex.load(save_path)
    assert len(loaded) == 2
    assert loaded.search("pagefile virtual memory", limit=1)[0].event_id == e1.event_id
