"""Unit tests for LinuxEventCollector using fake journalctl JSON output."""

import json
from datetime import datetime, timezone

from troubleshoot.core.models import EventSeverity, EventSource, OSType
from troubleshoot.ingestion import LinuxEventCollector
from troubleshoot.memory import SQLiteEventLedger


def test_collect_journal_parses_ndjson_and_priorities() -> None:
    lines = [
        json.dumps(
            {
                "__REALTIME_TIMESTAMP": "1735466400000000",
                "PRIORITY": "2",
                "_SYSTEMD_UNIT": "systemd-oomd.service",
                "MESSAGE": "Killed process game.bin due to memory pressure",
                "__CURSOR": "c1",
                "_BOOT_ID": "boot-abc",
            }
        ),
        json.dumps(
            {
                "__REALTIME_TIMESTAMP": "not-valid",
                "PRIORITY": "3",
                "SYSLOG_IDENTIFIER": "kernel",
                "MESSAGE": "amdgpu: ring gfx timeout",
                "_PID": "123",
            }
        ),
        "not-json-at-all",
        json.dumps(
            {
                "PRIORITY": "4",
                "_SYSTEMD_UNIT": "NetworkManager.service",
                "MESSAGE": "Wi-Fi signal degraded",
            }
        ),
    ]
    collector = LinuxEventCollector(runner=lambda cmd: "\n".join(lines))
    events = list(collector.collect())

    assert len(events) == 3

    crit, err, warn = events
    assert crit.os_type == OSType.LINUX
    assert crit.source == EventSource.LINUX_JOURNAL
    assert crit.severity == EventSeverity.CRITICAL
    assert crit.provenance == "journal:systemd-oomd.service:c1"
    assert crit.occurred_at == datetime(2024, 12, 29, 10, 0, tzinfo=timezone.utc)

    assert err.severity == EventSeverity.ERROR
    assert err.occurred_at is None
    assert "amdgpu" in err.summary

    assert warn.severity == EventSeverity.WARNING

    with SQLiteEventLedger() as ledger:
        assert ledger.append_many(events) == 3
        assert ledger.append_many(events) == 0


def test_empty_journal_output_returns_empty_list() -> None:
    collector = LinuxEventCollector(runner=lambda cmd: "   \n")
    assert collector.collect_journal() == []
