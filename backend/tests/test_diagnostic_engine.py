"""Unit tests for DiagnosticEngine and the CLI entry point."""

from datetime import datetime, timezone
from pathlib import Path

from _pytest.capture import CaptureFixture
from _pytest.monkeypatch import MonkeyPatch

from troubleshoot.__main__ import main
from troubleshoot.core.models import EventRecord, EventSource, OSType
from troubleshoot.diagnostics import DiagnosticEngine
from troubleshoot.intelligence import GeminiAdvisor
from troubleshoot.memory import SQLiteEventLedger


def test_diagnostic_engine_links_pagefile_change_and_suggests_check() -> None:
    pagefile_change = EventRecord(
        summary="Disabled Windows pagefile",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        occurred_at=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
    )

    with SQLiteEventLedger() as ledger:
        ledger.append(pagefile_change)
        engine = DiagnosticEngine(ledger)
        report = engine.diagnose_text("Game crashed with out of memory after pagefile change.")

    assert report.hypotheses
    assert report.hypotheses[0].cause_event.event_id == pagefile_change.event_id
    assert any("pagefile" in a.title.lower() for a in report.recommended_actions)
    assert "Top hypotheses:" in report.summary_text


def test_cli_log_timeline_and_diagnose_workflow(
    tmp_path: Path,
    monkeypatch: MonkeyPatch,
    capsys: CaptureFixture[str],
) -> None:
    db_path = tmp_path / "events.db"
    monkeypatch.setenv("TROUBLESHOOT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TROUBLESHOOT_SQLITE_PATH", str(db_path))

    assert main(["log", "Disabled Windows pagefile."]) == 0
    out = capsys.readouterr().out
    assert "inserted 1" in out

    assert main(["timeline"]) == 0
    out = capsys.readouterr().out
    assert "Disabled Windows pagefile" in out

    assert main(["diagnose", "Game crashed due to pagefile exhaustion."]) == 0
    out = capsys.readouterr().out
    assert "Top hypotheses:" in out
    assert "Inspect Windows pagefile configuration" in out


def test_diagnostic_engine_includes_optional_gemini_explanation() -> None:
    pagefile_change = EventRecord(
        summary="Disabled Windows pagefile",
        category="config_change",
        source=EventSource.CONVERSATION,
        os_type=OSType.WINDOWS,
        occurred_at=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
    )
    advisor = GeminiAdvisor(generator=lambda _: "Re-enable the pagefile and retest.")

    with SQLiteEventLedger() as ledger:
        ledger.append(pagefile_change)
        report = DiagnosticEngine(ledger, advisor=advisor).diagnose_text(
            "Game crashed due to pagefile exhaustion."
        )

    assert report.ai_explanation == "Re-enable the pagefile and retest."
    assert "Gemini explanation:" in report.summary_text
