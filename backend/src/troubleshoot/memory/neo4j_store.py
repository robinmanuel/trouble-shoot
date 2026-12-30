"""Neo4j knowledge graph store projecting EventRecord entries from the SQLite ledger.

Uses lazy driver import and an injectable Cypher runner so the module stays importable
and unit-testable without requiring a running Neo4j server or the optional neo4j package.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from troubleshoot.core.models import EventRecord
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger

CypherRunner = Callable[[str, dict[str, Any]], list[dict[str, Any]]]

_REL_TYPE_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")

_CONSTRAINT_QUERIES = (
    "CREATE CONSTRAINT event_id_unique IF NOT EXISTS FOR (e:Event) REQUIRE e.event_id IS UNIQUE",
    "CREATE CONSTRAINT os_name_unique IF NOT EXISTS FOR (o:OS) REQUIRE o.name IS UNIQUE",
    "CREATE CONSTRAINT category_name_unique IF NOT EXISTS FOR (c:Category) REQUIRE c.name IS UNIQUE",
    "CREATE CONSTRAINT source_name_unique IF NOT EXISTS FOR (s:Source) REQUIRE s.name IS UNIQUE",
)

_UPSERT_EVENT_CYPHER = """
MERGE (e:Event {event_id: $event_id})
SET e.dedup_key = $dedup_key,
    e.summary = $summary,
    e.category = $category,
    e.source = $source,
    e.os_type = $os_type,
    e.severity = $severity,
    e.occurred_at = $occurred_at,
    e.recorded_at = $recorded_at,
    e.provenance = $provenance,
    e.details_json = $details_json
MERGE (o:OS {name: $os_type})
MERGE (c:Category {name: $category})
MERGE (s:Source {name: $source})
MERGE (e)-[:ON_OS]->(o)
MERGE (e)-[:IN_CATEGORY]->(c)
MERGE (e)-[:FROM_SOURCE]->(s)
RETURN e.event_id AS event_id
"""

_FIND_RELATED_CYPHER = """
MATCH (origin:Event {event_id: $event_id})
OPTIONAL MATCH (origin)-[r]-(neighbor:Event)
WITH origin, neighbor, type(r) AS relationship
WHERE neighbor IS NOT NULL
RETURN neighbor.event_id AS event_id,
       neighbor.summary AS summary,
       neighbor.category AS category,
       neighbor.os_type AS os_type,
       neighbor.severity AS severity,
       neighbor.occurred_at AS occurred_at,
       relationship
LIMIT $limit
"""


def _event_params(event: EventRecord) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "dedup_key": event.dedup_key(),
        "summary": event.summary,
        "category": event.category,
        "source": event.source.value,
        "os_type": event.os_type.value,
        "severity": event.severity.value,
        "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
        "recorded_at": event.recorded_at.isoformat(),
        "provenance": event.provenance,
        "details_json": json.dumps(event.details, sort_keys=True),
    }


class Neo4jEventGraph:
    """Projects normalized events and relationships into a Neo4j Community graph."""

    def __init__(
        self,
        uri: str = "bolt://localhost:7687",
        user: str = "neo4j",
        password: str | None = None,
        *,
        runner: CypherRunner | None = None,
    ) -> None:
        self.uri = uri
        self.user = user
        self._driver: Any = None
        self._runner: CypherRunner

        if runner is not None:
            self._runner = runner
        else:
            if not password:
                raise ValueError("Neo4j password is required when no custom runner is provided.")
            try:
                from neo4j import GraphDatabase  # type: ignore[import-not-found]
            except ImportError as exc:
                raise RuntimeError(
                    "The 'neo4j' package is not installed. Install with: pip install -e '.[graph]'"
                ) from exc
            self._driver = GraphDatabase.driver(uri, auth=(user, password))
            self._runner = self._run_with_driver

    def _run_with_driver(self, query: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        with self._driver.session() as session:
            result = session.run(query, params)
            return [dict(record) for record in result]

    def close(self) -> None:
        if self._driver is not None:
            self._driver.close()
            self._driver = None

    def __enter__(self) -> Neo4jEventGraph:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def ensure_constraints(self) -> None:
        """Create idempotent uniqueness constraints for graph nodes."""
        for query in _CONSTRAINT_QUERIES:
            self._runner(query, {})

    def upsert_event(self, event: EventRecord) -> None:
        """Insert or update an Event node and its OS/Category/Source links."""
        self._runner(_UPSERT_EVENT_CYPHER, _event_params(event))

    def sync_from_ledger(self, ledger: SQLiteEventLedger, *, limit: int = 500) -> int:
        """Reconstruct/sync graph Event nodes from the authoritative SQLite ledger."""
        events = ledger.query(limit=limit)
        for event in events:
            self.upsert_event(event)
        return len(events)

    def link_events(
        self,
        from_event_id: str,
        to_event_id: str,
        rel_type: str = "POTENTIALLY_RELATED",
        *,
        properties: dict[str, Any] | None = None,
    ) -> None:
        """Create or update a typed relationship between two Event nodes."""
        if not _REL_TYPE_RE.match(rel_type):
            raise ValueError(
                f"Invalid relationship type {rel_type!r}. Use UPPER_SNAKE_CASE identifiers."
            )
        query = (
            f"MATCH (a:Event {{event_id: $from_id}}), (b:Event {{event_id: $to_id}}) "
            f"MERGE (a)-[r:{rel_type}]->(b) "
            f"SET r += $props "
            f"RETURN type(r) AS relationship"
        )
        self._runner(
            query,
            {
                "from_id": from_event_id,
                "to_id": to_event_id,
                "props": properties or {},
            },
        )

    def find_related_events(self, event_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        """Retrieve Event nodes directly connected to the given event_id."""
        return self._runner(_FIND_RELATED_CYPHER, {"event_id": event_id, "limit": limit})
