"""OS-agnostic event data models designed for Windows and future Linux support."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


class OSType(str, Enum):
    WINDOWS = "windows"
    LINUX = "linux"
    UNKNOWN = "unknown"


class EventSource(str, Enum):
    WINDOWS_EVENT_LOG = "windows_event_log"
    WINDOWS_INVENTORY = "windows_inventory"
    LINUX_JOURNAL = "linux_journal"
    CONVERSATION = "conversation"
    DIAGNOSTIC = "diagnostic"
    REPAIR_ACTION = "repair_action"


class EventSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class EventRecord:
    """Normalized record stored in the local event ledger and projected to the graph."""

    summary: str
    category: str
    source: EventSource
    os_type: OSType = OSType.UNKNOWN
    severity: EventSeverity = EventSeverity.INFO
    # Nullable to explicitly track events with unknown timestamps (plan risk mitigation).
    occurred_at: datetime | None = None
    recorded_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    event_id: str = field(default_factory=lambda: uuid4().hex)
    provenance: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def dedup_key(self) -> str:
        """Deterministic key used to detect duplicate events during ingestion."""
        payload = {
            "os_type": self.os_type.value,
            "source": self.source.value,
            "category": self.category,
            "summary": self.summary.strip().lower(),
            "occurred_at": self.occurred_at.isoformat() if self.occurred_at else None,
            "provenance": self.provenance,
        }
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        return digest
