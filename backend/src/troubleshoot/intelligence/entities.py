"""Rule-based technical entity extraction from EventRecord text and details.

Provides deterministic offline entity extraction for graph linking and incident
retrieval. An LLM-backed extractor can later emit the same Entity objects.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from troubleshoot.core.models import EventRecord

_EXE_RE = re.compile(r"\b([a-zA-Z0-9_.-]+\.exe)\b", re.IGNORECASE)

_TERM_GROUPS: dict[str, tuple[str, ...]] = {
    "subsystem": (
        "pagefile",
        "virtual memory",
        "memory",
        "ram",
        "gpu",
        "cpu",
        "driver",
        "bios",
        "uefi",
        "registry",
        "kernel",
        "disk",
        "ssd",
        "nvme",
        "network",
        "wifi",
        "audio",
        "power supply",
        "dual-boot",
        "dual boot",
        "bootloader",
    ),
    "software": (
        "windows 11",
        "windows 10",
        "windows",
        "cachyos",
        "linux",
        "systemd",
        "game",
        "steam",
        "directx",
        "vulkan",
        "nvidia",
        "amd",
        "intel",
    ),
    "symptom": (
        "crash",
        "crashed",
        "crashing",
        "bsod",
        "blue screen",
        "freeze",
        "frozen",
        "out of memory",
        "oom",
        "overheat",
        "overheating",
        "stutter",
        "lag",
        "reboot",
        "shutdown",
        "error",
    ),
}

# Canonical normalization for closely related terms.
_CANONICAL: dict[str, str] = {
    "crashed": "crash",
    "crashing": "crash",
    "blue screen": "bsod",
    "frozen": "freeze",
    "oom": "out of memory",
    "overheating": "overheat",
    "dual boot": "dual-boot",
    "virtual memory": "pagefile",
}


@dataclass(frozen=True)
class Entity:
    name: str
    kind: str

    def key(self) -> tuple[str, str]:
        return (self.kind, self.name)


def _contains_term(text_lower: str, term: str) -> bool:
    if " " in term or "-" in term:
        return term in text_lower
    return bool(re.search(rf"\b{re.escape(term)}\b", text_lower))


def extract_entities(text: str) -> list[Entity]:
    """Extract normalized technical entities from arbitrary text."""
    text_lower = text.lower()
    seen: set[tuple[str, str]] = set()
    entities: list[Entity] = []

    for match in _EXE_RE.findall(text):
        entity = Entity(name=match.lower(), kind="executable")
        if entity.key() not in seen:
            seen.add(entity.key())
            entities.append(entity)

    for kind, terms in _TERM_GROUPS.items():
        for term in terms:
            if _contains_term(text_lower, term):
                canonical = _CANONICAL.get(term, term)
                entity = Entity(name=canonical, kind=kind)
                if entity.key() not in seen:
                    seen.add(entity.key())
                    entities.append(entity)

    return entities


def extract_event_entities(event: EventRecord) -> list[Entity]:
    """Extract entities from an EventRecord's summary and key detail fields."""
    parts = [event.summary]
    for key in ("message", "provider"):
        val = event.details.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val)
    return extract_entities(" ".join(parts))
