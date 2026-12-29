"""Rule-based conversational event ingestion with SQLite persistence.

Designed to work offline without an API key; an LLM-backed extractor can later
implement the same EventRecord output contract.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger

_CLAUSE_SPLIT_RE = re.compile(r"(?:[.!?;\n]+|,\s+and\s+|\s+and\s+then\s+)", re.IGNORECASE)

# Ordered by priority so more specific/severe signals win.
_CATEGORY_RULES: list[tuple[str, EventSeverity, tuple[str, ...]]] = [
    (
        "crash",
        EventSeverity.ERROR,
        ("crash", "crashed", "crashing", "bsod", "blue screen", "freeze", "frozen", "shut down", "shutdown", "reboot"),
    ),
    (
        "error",
        EventSeverity.ERROR,
        ("error", "failed", "failure", "exception", "timeout", "corrupt", "broken"),
    ),
    (
        "warning",
        EventSeverity.WARNING,
        ("slow", "lag", "stutter", "overheat", "overheating", "high cpu", "high memory", "memory leak", "warning"),
    ),
    (
        "config_change",
        EventSeverity.INFO,
        ("disabled", "enabled", "turned off", "turned on", "changed", "configured", "modified", "tweaked", "edited", "pagefile", "registry", "bios", "undervolt", "overclock"),
    ),
    (
        "installation",
        EventSeverity.INFO,
        ("installed", "uninstalled", "updated", "upgraded", "downgraded", "dual-boot", "dual boot"),
    ),
]

_WINDOWS_HINTS = ("windows", "win11", "win10", "pagefile", "registry", "powershell", "bsod", "wmi")
_LINUX_HINTS = ("linux", "cachyos", "arch", "systemd", "journalctl", "wayland", "pacman")


def _match_keywords(text_lower: str, keywords: tuple[str, ...]) -> list[str]:
    matched: list[str] = []
    for kw in keywords:
        if " " in kw or "-" in kw:
            if kw in text_lower:
                matched.append(kw)
        elif re.search(rf"\b{re.escape(kw)}\b", text_lower):
            matched.append(kw)
    return matched


def _infer_os_type(text_lower: str, default: OSType) -> OSType:
    has_win = bool(_match_keywords(text_lower, _WINDOWS_HINTS))
    has_lin = bool(_match_keywords(text_lower, _LINUX_HINTS))
    if has_win and not has_lin:
        return OSType.WINDOWS
    if has_lin and not has_win:
        return OSType.LINUX
    return default


def _classify(text_lower: str) -> tuple[str, EventSeverity, list[str]]:
    for category, severity, keywords in _CATEGORY_RULES:
        hits = _match_keywords(text_lower, keywords)
        if hits:
            return category, severity, hits
    return "observation", EventSeverity.INFO, []


class ConversationEventParser:
    """Extracts normalized EventRecord objects from user-entered text."""

    def __init__(self, default_os_type: OSType = OSType.WINDOWS) -> None:
        self.default_os_type = default_os_type

    def parse(
        self,
        text: str,
        *,
        occurred_at: datetime | None = None,
        provenance: str = "user_chat",
        os_type: OSType | None = None,
    ) -> list[EventRecord]:
        cleaned = text.strip()
        if not cleaned:
            return []

        fallback_os = os_type if os_type is not None else self.default_os_type
        events: list[EventRecord] = []

        for raw_clause in _CLAUSE_SPLIT_RE.split(cleaned):
            clause = raw_clause.strip(" \t,-")
            if len(clause) < 3:
                continue

            lower = clause.lower()
            category, severity, hits = _classify(lower)
            detected_os = _infer_os_type(lower, fallback_os)

            events.append(
                EventRecord(
                    summary=clause,
                    category=category,
                    source=EventSource.CONVERSATION,
                    os_type=detected_os,
                    severity=severity,
                    occurred_at=occurred_at,
                    provenance=provenance,
                    details={
                        "raw_message": cleaned,
                        "matched_keywords": hits,
                        "extractor": "rule_based_v1",
                    },
                )
            )

        return events


@dataclass(frozen=True)
class IngestionResult:
    parsed: list[EventRecord]
    inserted_count: int


class ConversationIngestionPipeline:
    """Parses conversational messages and persists extracted events into SQLite."""

    def __init__(
        self,
        ledger: SQLiteEventLedger,
        parser: ConversationEventParser | None = None,
    ) -> None:
        self.ledger = ledger
        self.parser = parser or ConversationEventParser()

    def ingest(
        self,
        text: str,
        *,
        occurred_at: datetime | None = None,
        provenance: str = "user_chat",
        os_type: OSType | None = None,
    ) -> IngestionResult:
        events = self.parser.parse(
            text,
            occurred_at=occurred_at,
            provenance=provenance,
            os_type=os_type,
        )
        inserted = self.ledger.append_many(events)
        return IngestionResult(parsed=events, inserted_count=inserted)
