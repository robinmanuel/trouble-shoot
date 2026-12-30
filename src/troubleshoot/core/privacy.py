"""Local-first privacy helpers for redacting secrets and user paths."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from troubleshoot.core.models import EventRecord

_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._\-]{16,}"), r"\1[REDACTED_TOKEN]"),
    (
        re.compile(r"(?i)\b(password|passwd|secret|api_key|token)\s*[:=]\s*['\"]?[^\s'\"]+"),
        r"\1=[REDACTED]",
    ),
    (re.compile(r"(?i)(C:\\Users\\)[^\\/\s]+"), r"\1<USER>"),
    (re.compile(r"(/home/)[^/\s]+"), r"\1<USER>"),
)


def redact_sensitive_text(text: str) -> str:
    """Redact common credentials, API keys, and usernames from paths."""
    redacted = text
    for pattern, replacement in _REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, dict):
        return {k: _redact_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    return value


def redact_event(event: EventRecord) -> EventRecord:
    """Return a copy of an EventRecord with sensitive values redacted."""
    return replace(
        event,
        summary=redact_sensitive_text(event.summary),
        provenance=redact_sensitive_text(event.provenance),
        details=_redact_value(event.details),
    )
