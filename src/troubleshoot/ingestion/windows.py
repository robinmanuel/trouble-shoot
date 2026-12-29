"""Windows system inventory and Event Log collector using PowerShell/CIM."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from typing import Any

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.ingestion.base import EventCollector

PowerShellRunner = Callable[[str], str]

_LEVEL_TO_SEVERITY: dict[int, EventSeverity] = {
    1: EventSeverity.CRITICAL,
    2: EventSeverity.ERROR,
    3: EventSeverity.WARNING,
    4: EventSeverity.INFO,
}


def _default_powershell_runner(script: str) -> str:
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"PowerShell command failed (exit {result.returncode}): {result.stderr.strip()}"
        )
    return result.stdout.strip()


def _parse_json_list(raw: str) -> list[dict[str, Any]]:
    text = raw.strip()
    if not text:
        return []
    parsed = json.loads(text)
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    if isinstance(parsed, dict):
        return [parsed]
    return []


def _parse_windows_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _build_inventory_script() -> str:
    return (
        "$os = Get-CimInstance Win32_OperatingSystem | "
        "Select-Object Caption, Version, BuildNumber, LastBootUpTime; "
        "$cs = Get-CimInstance Win32_ComputerSystem | "
        "Select-Object Manufacturer, Model, TotalPhysicalMemory; "
        "$cpu = Get-CimInstance Win32_Processor | "
        "Select-Object -First 1 Name, NumberOfCores, NumberOfLogicalProcessors; "
        "$gpus = @(Get-CimInstance Win32_VideoController | "
        "Select-Object Name, DriverVersion); "
        "[PSCustomObject]@{ os = $os; system = $cs; cpu = $cpu; gpus = $gpus } | "
        "ConvertTo-Json -Depth 4 -Compress"
    )


def _build_event_log_script(log_name: str, lookback_hours: int, max_events: int) -> str:
    safe_log = log_name.replace("'", "''")
    return (
        f"$start = (Get-Date).AddHours(-{int(lookback_hours)}); "
        f"$events = Get-WinEvent -FilterHashtable @{{ "
        f"LogName = '{safe_log}'; Level = 1,2,3; StartTime = $start }} "
        f"-MaxEvents {int(max_events)} -ErrorAction SilentlyContinue | "
        "Select-Object Id, Level, ProviderName, RecordId, "
        "@{Name='TimeCreated';Expression={$_.TimeCreated.ToUniversalTime().ToString('o')}}, "
        "@{Name='Message';Expression={if ($_.Message) { $_.Message.Substring(0, [Math]::Min($_.Message.Length, 500)) } else { '' }}}; "
        "if ($events) { $events | ConvertTo-Json -Depth 3 -Compress }"
    )


class WindowsEventCollector(EventCollector):
    """Collects Windows hardware/OS inventory and recent Event Log errors/warnings."""

    def __init__(
        self,
        *,
        runner: PowerShellRunner | None = None,
        max_events: int = 25,
        lookback_hours: int = 24,
        log_names: tuple[str, ...] = ("System", "Application"),
        include_inventory: bool = True,
        include_event_logs: bool = True,
    ) -> None:
        self._runner = runner or _default_powershell_runner
        self.max_events = max_events
        self.lookback_hours = lookback_hours
        self.log_names = log_names
        self.include_inventory = include_inventory
        self.include_event_logs = include_event_logs

    @property
    def os_type(self) -> OSType:
        return OSType.WINDOWS

    def collect(self) -> Iterable[EventRecord]:
        if self.include_inventory:
            yield from self.collect_system_inventory()
        if self.include_event_logs:
            yield from self.collect_event_logs()

    def collect_system_inventory(self) -> list[EventRecord]:
        raw = self._runner(_build_inventory_script())
        items = _parse_json_list(raw)
        if not items:
            return []

        snapshot = items[0]
        os_info = snapshot.get("os") or {}
        sys_info = snapshot.get("system") or {}
        cpu_info = snapshot.get("cpu") or {}
        gpus = snapshot.get("gpus") or []

        os_caption = os_info.get("Caption") or "Windows"
        os_version = os_info.get("Version") or ""
        cpu_name = cpu_info.get("Name") or "Unknown CPU"
        total_bytes = sys_info.get("TotalPhysicalMemory")
        ram_gb = round(total_bytes / (1024**3), 1) if isinstance(total_bytes, (int, float)) else None

        summary_parts = [f"{os_caption.strip()} ({os_version})" if os_version else os_caption.strip()]
        summary_parts.append(cpu_name.strip())
        if ram_gb is not None:
            summary_parts.append(f"{ram_gb} GB RAM")

        return [
            EventRecord(
                summary=" | ".join(summary_parts),
                category="system_inventory",
                source=EventSource.WINDOWS_INVENTORY,
                os_type=OSType.WINDOWS,
                severity=EventSeverity.INFO,
                occurred_at=_parse_windows_timestamp(os_info.get("LastBootUpTime")),
                provenance="powershell_cim",
                details={
                    "os": os_info,
                    "system": sys_info,
                    "cpu": cpu_info,
                    "gpus": gpus,
                },
            )
        ]

    def collect_event_logs(self) -> list[EventRecord]:
        records: list[EventRecord] = []
        for log_name in self.log_names:
            raw = self._runner(
                _build_event_log_script(log_name, self.lookback_hours, self.max_events)
            )
            for entry in _parse_json_list(raw):
                level = int(entry.get("Level") or 4)
                severity = _LEVEL_TO_SEVERITY.get(level, EventSeverity.INFO)
                event_id = entry.get("Id")
                provider = str(entry.get("ProviderName") or "Unknown").strip()
                message = " ".join(str(entry.get("Message") or "").split())
                headline = f"[{log_name} #{event_id}] {provider}"
                summary = f"{headline}: {message[:220]}" if message else headline

                records.append(
                    EventRecord(
                        summary=summary,
                        category="windows_event",
                        source=EventSource.WINDOWS_EVENT_LOG,
                        os_type=OSType.WINDOWS,
                        severity=severity,
                        occurred_at=_parse_windows_timestamp(entry.get("TimeCreated")),
                        provenance=f"win_event:{log_name}:{entry.get('RecordId', '')}",
                        details={
                            "log_name": log_name,
                            "event_id": event_id,
                            "provider": provider,
                            "level": level,
                            "record_id": entry.get("RecordId"),
                            "message": message,
                        },
                    )
                )
        return records
