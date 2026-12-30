"""Evidence-based causal hypothesis generation over historical system events."""

from __future__ import annotations

from dataclasses import dataclass

from troubleshoot.core.models import EventRecord
from troubleshoot.intelligence.entities import extract_event_entities
from troubleshoot.intelligence.retrieval import IncidentRetriever
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger

_HIGH_SIGNAL_CATEGORIES = frozenset({"config_change", "installation", "windows_event", "error"})

# Suggested diagnostic evidence to collect when a known subsystem is implicated.
_DIAGNOSTIC_CHECKS: dict[str, tuple[str, ...]] = {
    "pagefile": (
        "Check Windows virtual memory / pagefile configuration in System Properties.",
        "Inspect commit charge and out-of-memory events (Event ID 2004) in Resource-Exhaustion-Detector.",
    ),
    "driver": (
        "Check Device Manager and Reliability Monitor for recent driver crashes.",
        "Verify installed GPU/chipset driver version against the last known working version.",
    ),
    "gpu": (
        "Review Event Viewer Application/System logs for display driver resets (nvlddmkm/amdkmdag).",
        "Monitor GPU temperatures and memory usage under load.",
    ),
    "memory": (
        "Check available RAM and pagefile commit limits during workload execution.",
        "Consider running Windows Memory Diagnostic to rule out faulty RAM.",
    ),
    "dual-boot": (
        "Inspect EFI boot entries and shared disk partition health.",
        "Confirm Windows Fast Startup is disabled if sharing NTFS partitions with Linux.",
    ),
}


@dataclass(frozen=True)
class Hypothesis:
    cause_event: EventRecord
    confidence: float
    rationale: str
    shared_evidence: tuple[str, ...]
    recommended_checks: tuple[str, ...]


class CausalReasoner:
    """Generates ranked, evidence-linked hypotheses explaining a target incident."""

    def __init__(self, ledger: SQLiteEventLedger) -> None:
        self.ledger = ledger
        self.retriever = IncidentRetriever(ledger)

    def hypothesize(self, incident: EventRecord, *, limit: int = 5) -> list[Hypothesis]:
        candidates = self.retriever.find_similar_to(
            incident,
            limit=max(limit * 3, 15),
            preceding_only=True,
        )

        # Also include recent config_change/installation events even without exact keyword overlap.
        seen_ids = {item.event.event_id for item in candidates}
        target_ts = incident.occurred_at or incident.recorded_at
        extra_events = [
            ev
            for ev in self.ledger.query(until=target_ts, limit=100)
            if ev.event_id != incident.event_id
            and ev.event_id not in seen_ids
            and ev.category in _HIGH_SIGNAL_CATEGORIES
        ]

        hypotheses: list[Hypothesis] = []
        incident_os = incident.os_type

        for item in candidates:
            ev = item.event
            base = min(item.score / 6.0, 0.75)
            category_boost = 0.15 if ev.category in ("config_change", "installation") else 0.0
            os_boost = 0.1 if ev.os_type == incident_os else 0.0
            confidence = round(min(base + category_boost + os_boost, 0.95), 2)

            evidence = item.shared_entities or item.shared_terms
            rationale = self._build_rationale(ev, evidence)
            checks = self._recommended_checks(ev, incident)
            hypotheses.append(
                Hypothesis(
                    cause_event=ev,
                    confidence=confidence,
                    rationale=rationale,
                    shared_evidence=evidence,
                    recommended_checks=checks,
                )
            )

        for ev in extra_events:
            if ev.category not in ("config_change", "installation"):
                continue
            os_boost = 0.08 if ev.os_type == incident_os else 0.0
            confidence = round(0.25 + os_boost, 2)
            checks = self._recommended_checks(ev, incident)
            hypotheses.append(
                Hypothesis(
                    cause_event=ev,
                    confidence=confidence,
                    rationale=(
                        f"Recent {ev.category.replace('_', ' ')} occurred before the incident "
                        "and warrants verification."
                    ),
                    shared_evidence=(),
                    recommended_checks=checks,
                )
            )

        hypotheses.sort(key=lambda h: h.confidence, reverse=True)
        return hypotheses[:limit]

    @staticmethod
    def _build_rationale(cause: EventRecord, evidence: tuple[str, ...]) -> str:
        ev_label = ", ".join(evidence) if evidence else "temporal proximity"
        return (
            f"Earlier {cause.category.replace('_', ' ')} ('{cause.summary}') "
            f"preceded this incident and shares evidence: {ev_label}."
        )

    @staticmethod
    def _recommended_checks(cause: EventRecord, incident: EventRecord) -> tuple[str, ...]:
        entities = {e.name for e in extract_event_entities(cause)} | {
            e.name for e in extract_event_entities(incident)
        }
        checks: list[str] = []
        for key, suggestions in _DIAGNOSTIC_CHECKS.items():
            if key in entities:
                checks.extend(suggestions)
        if not checks:
            checks.append(
                f"Verify whether reverting or inspecting '{cause.summary}' resolves the issue."
            )
        return tuple(dict.fromkeys(checks))
