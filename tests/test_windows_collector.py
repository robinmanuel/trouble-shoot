"""Unit tests for WindowsEventCollector using fake PowerShell runners."""

import json
from datetime import datetime, timezone

from troubleshoot.core.models import EventSeverity, EventSource, OSType
from troubleshoot.ingestion import WindowsEventCollector
from troubleshoot.memory import SQLiteEventLedger


def test_collect_system_inventory_parses_snapshot() -> None:
    payload = {
        "os": {
            "Caption": "Microsoft Windows 11 Pro",
            "Version": "10.0.22631",
            "BuildNumber": "22631",
            "LastBootUpTime": "2026-12-29T08:00:00Z",
        },
        "system": {
            "Manufacturer": "ASUS",
            "Model": "ROG",
            "TotalPhysicalMemory": 34359738368,  # 32 GiB
        },
        "cpu": {
            "Name": "AMD Ryzen 7 7800X3D",
            "NumberOfCores": 8,
            "NumberOfLogicalProcessors": 16,
        },
        "gpus": [{"Name": "NVIDIA GeForce RTX 4080", "DriverVersion": "32.0.15.6000"}],
    }
    collector = WindowsEventCollector(
        runner=lambda _: json.dumps(payload),
        include_event_logs=False,
    )

    records = list(collector.collect())
    assert len(records) == 1
    rec = records[0]
    assert rec.source == EventSource.WINDOWS_INVENTORY
    assert rec.os_type == OSType.WINDOWS
    assert rec.category == "system_inventory"
    assert rec.severity == EventSeverity.INFO
    assert "Windows 11 Pro" in rec.summary
    assert "32.0 GB RAM" in rec.summary
    assert rec.occurred_at == datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)
    assert rec.details["gpus"][0]["Name"] == "NVIDIA GeForce RTX 4080"


def test_collect_event_logs_handles_single_and_array_json() -> None:
    responses = {
        "System": json.dumps(
            {
                "Id": 41,
                "Level": 1,
                "ProviderName": "Microsoft-Windows-Kernel-Power",
                "RecordId": 9001,
                "TimeCreated": "2026-12-29T10:15:30Z",
                "Message": "The system has rebooted without cleanly shutting down first.",
            }
        ),
        "Application": json.dumps(
            [
                {
                    "Id": 1000,
                    "Level": 2,
                    "ProviderName": "Application Error",
                    "RecordId": 42,
                    "TimeCreated": "not-a-timestamp",
                    "Message": "Faulting application name: game.exe",
                },
                {
                    "Id": 1001,
                    "Level": 3,
                    "ProviderName": "Windows Error Reporting",
                    "RecordId": 43,
                    "TimeCreated": "2026-12-29T11:00:00Z",
                    "Message": "Warning details",
                },
            ]
        ),
    }

    def fake_runner(script: str) -> str:
        for log_name, body in responses.items():
            if f"LogName = '{log_name}'" in script:
                return body
        return ""

    collector = WindowsEventCollector(
        runner=fake_runner,
        include_inventory=False,
        include_event_logs=True,
    )

    events = collector.collect_event_logs()
    assert len(events) == 3

    critical, error, warning = events
    assert critical.severity == EventSeverity.CRITICAL
    assert critical.provenance == "win_event:System:9001"
    assert critical.occurred_at == datetime(2026, 12, 29, 10, 15, 30, tzinfo=timezone.utc)

    assert error.severity == EventSeverity.ERROR
    assert error.occurred_at is None
    assert "game.exe" in error.summary

    assert warning.severity == EventSeverity.WARNING

    with SQLiteEventLedger() as ledger:
        assert ledger.append_many(events) == 3
        assert ledger.append_many(events) == 0


def test_empty_powershell_output_returns_empty_list() -> None:
    collector = WindowsEventCollector(runner=lambda _: "   \n")
    assert list(collector.collect()) == []
