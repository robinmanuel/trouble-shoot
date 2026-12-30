"""Local historical incident retrieval over the SQLite event ledger."""

from __future__ import annotations

import re
from dataclasses import dataclass

from troubleshoot.core.models import EventRecord
from troubleshoot.intelligence.entities import Entity, extract_entities, extract_event_entities
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger

_WORD_RE = re.compile(r"[a-z0-9_.-]{3,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "was",
        "were",
        "after",
        "before",
        "into",
        "over",
        "under",
        "has",
        "have",
        "had",
        "not",
        "but",
        "are",
        "later",
        "user",
        "system",
    }
)


def _tokenize(text: str) -> set[str]:
    return {tok for tok in _WORD_RE.findall(text.lower()) if tok not in _STOPWORDS}


@dataclass(frozen=True)
class RetrievedIncident:
    event: EventRecord
    score: float
    shared_entities: tuple[str, ...]
    shared_terms: tuple[str, ...]


class IncidentRetriever:
    """Retrieves relevant historical events using entity overlap and lexical similarity."""

    def __init__(self, ledger: SQLiteEventLedger) -> None:
        self.ledger = ledger

    def search(
        self,
        query: str,
        *,
        limit: int = 10,
        exclude_event_id: str | None = None,
        pool_limit: int = 500,
    ) -> list[RetrievedIncident]:
        query_entities = {e.name for e in extract_entities(query)}
        query_tokens = _tokenize(query)
        candidates = self.ledger.query(limit=pool_limit)
        return self._rank(
            candidates,
            query_entities=query_entities,
            query_tokens=query_tokens,
            limit=limit,
            exclude_event_id=exclude_event_id,
        )

    def find_similar_to(
        self,
        target: EventRecord,
        *,
        limit: int = 10,
        preceding_only: bool = False,
        pool_limit: int = 500,
    ) -> list[RetrievedIncident]:
        target_entities = {e.name for e in extract_event_entities(target)}
        target_tokens = _tokenize(target.summary)
        target_ts = target.occurred_at or target.recorded_at

        candidates = self.ledger.query(limit=pool_limit)
        if preceding_only:
            filtered: list[EventRecord] = []
            for ev in candidates:
                if ev.event_id == target.event_id:
                    continue
                ev_ts = ev.occurred_at or ev.recorded_at
                if ev_ts <= target_ts:
                    filtered.append(ev)
            candidates = filtered

        return self._rank(
            candidates,
            query_entities=target_entities,
            query_tokens=target_tokens,
            limit=limit,
            exclude_event_id=target.event_id,
        )

    @staticmethod
    def _rank(
        candidates: list[EventRecord],
        *,
        query_entities: set[str],
        query_tokens: set[str],
        limit: int,
        exclude_event_id: str | None,
    ) -> list[RetrievedIncident]:
        ranked: list[RetrievedIncident] = []

        for event in candidates:
            if exclude_event_id and event.event_id == exclude_event_id:
                continue

            event_entities: list[Entity] = extract_event_entities(event)
            event_entity_names = {e.name for e in event_entities}
            shared_entities = sorted(query_entities & event_entity_names)

            event_tokens = _tokenize(event.summary)
            shared_terms = sorted(query_tokens & event_tokens)

            if not shared_entities and not shared_terms:
                continue

            entity_score = len(shared_entities) * 2.0
            token_score = len(shared_terms) / max(len(query_tokens | event_tokens), 1) * 3.0
            total = round(entity_score + token_score, 3)

            ranked.append(
                RetrievedIncident(
                    event=event,
                    score=total,
                    shared_entities=tuple(shared_entities),
                    shared_terms=tuple(shared_terms),
                )
            )

        ranked.sort(key=lambda item: item.score, reverse=True)
        return ranked[:limit]
