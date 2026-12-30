"""Diagnostic engine combining event ingestion, causal reasoning, and suggested actions."""

from __future__ import annotations

from dataclasses import dataclass

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.diagnostics.repair import RepairAction
from troubleshoot.ingestion.conversation import ConversationEventParser
from troubleshoot.intelligence.entities import extract_event_entities
from troubleshoot.intelligence.gemini_client import GeminiAdvisor
from troubleshoot.intelligence.reasoning import CausalReasoner, Hypothesis
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger

_READ_ONLY_DIAGNOSTIC_ACTIONS: dict[str, RepairAction] = {
    "pagefile": RepairAction(
        title="Inspect Windows pagefile configuration",
        command=[
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_PageFileUsage | Select-Object Name, AllocatedBaseSize, CurrentUsage",
        ],
        description="Read-only check of current virtual memory / pagefile allocation.",
        risk_level="low",
        reversible=True,
        os_type=OSType.WINDOWS,
    ),
    "driver": RepairAction(
        title="List recent GPU/display driver info",
        command=[
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, DriverDate",
        ],
        description="Read-only snapshot of installed video controller drivers.",
        risk_level="low",
        reversible=True,
        os_type=OSType.WINDOWS,
    ),
    "memory": RepairAction(
        title="Check current RAM usage",
        command=[
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize, FreePhysicalMemory",
        ],
        description="Read-only check of total and free physical memory.",
        risk_level="low",
        reversible=True,
        os_type=OSType.WINDOWS,
    ),
}


@dataclass(frozen=True)
class DiagnosticReport:
    incident: EventRecord
    hypotheses: list[Hypothesis]
    recommended_actions: list[RepairAction]
    summary_text: str
    ai_explanation: str | None = None


class DiagnosticEngine:
    """Produces evidence-based diagnostic reports and read-only action suggestions."""

    def __init__(
        self,
        ledger: SQLiteEventLedger,
        *,
        parser: ConversationEventParser | None = None,
        advisor: GeminiAdvisor | None = None,
    ) -> None:
        self.ledger = ledger
        self.parser = parser or ConversationEventParser()
        self.reasoner = CausalReasoner(ledger)
        self.advisor = advisor

    def diagnose_event(self, incident: EventRecord, *, limit: int = 5) -> DiagnosticReport:
        hypotheses = self.reasoner.hypothesize(incident, limit=limit)
        actions = self._suggest_actions(incident, hypotheses)
        summary = self._format_summary(incident, hypotheses)
        ai_explanation: str | None = None
        if self.advisor is not None:
            ai_explanation = self.advisor.explain_incident(incident, hypotheses)
            summary = f"{summary}\n\nGemini explanation:\n{ai_explanation}"
        return DiagnosticReport(
            incident=incident,
            hypotheses=hypotheses,
            recommended_actions=actions,
            summary_text=summary,
            ai_explanation=ai_explanation,
        )

    def diagnose_text(
        self,
        problem_description: str,
        *,
        persist: bool = True,
        limit: int = 5,
    ) -> DiagnosticReport:
        parsed = self.parser.parse(problem_description)
        if parsed:
            incident = next(
                (e for e in parsed if e.category in ("crash", "error", "warning")),
                parsed[-1],
            )
        else:
            incident = EventRecord(
                summary=problem_description.strip() or "Unspecified issue",
                category="observation",
                source=EventSource.CONVERSATION,
                severity=EventSeverity.INFO,
                provenance="diagnose_cli",
            )

        if persist:
            self.ledger.append_many(parsed if parsed else [incident])

        return self.diagnose_event(incident, limit=limit)

    @staticmethod
    def _suggest_actions(
        incident: EventRecord,
        hypotheses: list[Hypothesis],
    ) -> list[RepairAction]:
        entities = {e.name for e in extract_event_entities(incident)}
        for hyp in hypotheses:
            entities |= {e.name for e in extract_event_entities(hyp.cause_event)}

        actions: list[RepairAction] = []
        for key, action in _READ_ONLY_DIAGNOSTIC_ACTIONS.items():
            if key in entities:
                actions.append(action)
        return actions

    @staticmethod
    def _format_summary(incident: EventRecord, hypotheses: list[Hypothesis]) -> str:
        lines = [f"Incident: {incident.summary} ({incident.category}, {incident.severity.value})"]
        if not hypotheses:
            lines.append("No matching historical events found in the local ledger yet.")
            return "\n".join(lines)

        lines.append("Top hypotheses:")
        for idx, hyp in enumerate(hypotheses, start=1):
            evidence = ", ".join(hyp.shared_evidence) if hyp.shared_evidence else "temporal proximity"
            lines.append(
                f"  {idx}. [{hyp.confidence:.2f}] {hyp.cause_event.summary} (evidence: {evidence})"
            )
            for check in hyp.recommended_checks:
                lines.append(f"     - Check: {check}")
        return "\n".join(lines)
