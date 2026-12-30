"""Connects SQLite events and causal hypotheses to the Neo4j knowledge graph."""

from __future__ import annotations

from dataclasses import dataclass

from troubleshoot.intelligence.reasoning import CausalReasoner
from troubleshoot.memory.neo4j_store import Neo4jEventGraph
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger


@dataclass(frozen=True)
class GraphBuildReport:
    synced_events: int
    links_created: int


class GraphBuilder:
    """Projects SQLite ledger events and evidence-linked hypotheses into Neo4j."""

    def __init__(
        self,
        ledger: SQLiteEventLedger,
        graph: Neo4jEventGraph,
        *,
        min_confidence: float = 0.4,
    ) -> None:
        self.ledger = ledger
        self.graph = graph
        self.min_confidence = min_confidence
        self.reasoner = CausalReasoner(ledger)

    def build(self, *, limit: int = 500, links_per_incident: int = 5) -> GraphBuildReport:
        self.graph.ensure_constraints()
        synced = self.graph.sync_from_ledger(self.ledger, limit=limit)

        links_created = 0
        incidents = [
            ev
            for ev in self.ledger.query(limit=limit)
            if ev.category in ("crash", "error", "windows_event")
        ]

        for incident in incidents:
            hypotheses = self.reasoner.hypothesize(incident, limit=links_per_incident)
            for hyp in hypotheses:
                if hyp.confidence < self.min_confidence:
                    continue
                self.graph.link_events(
                    hyp.cause_event.event_id,
                    incident.event_id,
                    "POTENTIALLY_CAUSED",
                    properties={
                        "confidence": hyp.confidence,
                        "shared_evidence": list(hyp.shared_evidence),
                    },
                )
                links_created += 1

        return GraphBuildReport(synced_events=synced, links_created=links_created)
