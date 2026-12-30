"""Linux / CachyOS event collector reading systemd journal entries as JSON."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from typing import Any

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.ingestion.base import EventCollector

CommandRunner = Callable[[list[str]], str]

# Systemd / syslog priority mapping (0=emerg .. 7=debug).
_PRIORITY_TO_SEVERITY: dict[int, EventSeverity] = {
    0: EventSeverity.CRITICAL,
    1: EventSeverity.CRITICAL,
    2: EventSeverity.CRITICAL,
    3: EventSeverity.ERROR,
    4: EventSeverity.WARNING,
    5: EventSeverity.INFO,
    6: EventSeverity.INFO,
    7: EventSeverity.INFO,
}


def _default_command_runner(command: list[str]) -> str:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {result.returncode}): {result.stderr.strip()}"
        )
    return result.stdout


def _parse_realtime_timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        micros = int(str(value).strip())
        return datetime.fromtimestamp(micros / 1_000_000, tz=timezone.utc)
    except (ValueError, OSError, OverflowError):
        return None


class LinuxEventCollector(EventCollector):
    """Collects systemd journal warnings/errors/critical events for Linux / CachyOS."""

    def __init__(
        self,
        *,
        runner: CommandRunner | None = None,
        max_events: int = 50,
        since: str = "24 hours ago",
        min_priority: int = 4,
    ) -> None:
        self._runner = runner or _default_command_runner
        self.max_events = max_events
        self.since = since
        self.min_priority = min_priority

    @property
    def os_type(self) -> OSType:
        return OSType.LINUX

    def collect(self) -> Iterable[EventRecord]:
        yield from self.collect_journal()

    def collect_journal(self) -> list[EventRecord]:
        cmd = [
            "journalctl",
            "-o",
            "json",
            "-n",
            str(self.max_events),
            "--since",
            self.since,
            "-p",
            f"0..{self.min_priority}",
            "--no-pager",
        ]
        raw = self._runner(cmd)
        records: list[EventRecord] = []

        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict):
                continue

            try:
                priority = int(entry.get("PRIORITY", 6))
            except (TypeError, ValueError):
                priority = 6
            severity = _PRIORITY_TO_SEVERITY.get(priority, EventSeverity.INFO)

            unit = str(
                entry.get("_SYSTEMD_UNIT")
                or entry.get("SYSLOG_IDENTIFIER")
                or "system"
            ).strip()
            message = " ".join(str(entry.get("MESSAGE") or "").split())
            summary = f"[{unit}] {message[:220]}" if message else f"[{unit}] journal event"
            cursor = str(entry.get("__CURSOR") or entry.get("_PID") or "")

            records.append(
                EventRecord(
                    summary=summary,
                    category="linux_journal",
                    source=EventSource.LINUX_JOURNAL,
                    os_type=OSType.LINUX,
                    severity=severity,
                    occurred_at=_parse_realtime_timestamp(entry.get("__REALTIME_TIMESTAMP")),
                    provenance=f"journal:{unit}:{cursor}",
                    details={
                        "unit": unit,
                        "priority": priority,
                        "message": message,
                        "boot_id": entry.get("_BOOT_ID"),
                        "hostname": entry.get("_HOSTNAME"),
                    },
                )
            )

        return records
