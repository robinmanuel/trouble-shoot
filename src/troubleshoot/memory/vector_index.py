"""Lightweight local vector index for semantic incident retrieval.

Uses a pure-Python hashed bag-of-words embedding by default so it runs offline
with zero extra dependencies. Pass a custom embedder (e.g. Gemini embeddings) to
upgrade retrieval quality without changing callers.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from troubleshoot.core.models import EventRecord
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger

Embedder = Callable[[str], list[float]]

_TOKEN_RE = re.compile(r"[a-z0-9_.-]{2,}")


def hash_embed(text: str, *, dims: int = 128) -> list[float]:
    """Deterministic, zero-dependency local embedding using feature hashing."""
    vec = [0.0] * dims
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % dims
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[bucket] += sign
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm > 0 else vec


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


@dataclass(frozen=True)
class VectorHit:
    event_id: str
    summary: str
    score: float


class LocalVectorIndex:
    """In-memory / JSON-backed cosine similarity index for EventRecord summaries."""

    def __init__(self, embedder: Embedder | None = None) -> None:
        self._embedder = embedder or hash_embed
        self._entries: dict[str, tuple[str, list[float]]] = {}

    def __len__(self) -> int:
        return len(self._entries)

    def add_event(self, event: EventRecord) -> None:
        text = f"{event.category} {event.os_type.value} {event.summary}"
        self._entries[event.event_id] = (event.summary, self._embedder(text))

    def index_ledger(self, ledger: SQLiteEventLedger, *, limit: int = 1000) -> int:
        events = ledger.query(limit=limit)
        for event in events:
            self.add_event(event)
        return len(events)

    def search(self, query: str, *, limit: int = 5, min_score: float = 0.05) -> list[VectorHit]:
        q_vec = self._embedder(query)
        hits: list[VectorHit] = []
        for event_id, (summary, vec) in self._entries.items():
            score = _cosine(q_vec, vec)
            if score >= min_score:
                hits.append(VectorHit(event_id=event_id, summary=summary, score=round(score, 4)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:limit]

    def save(self, path: Path | str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            event_id: {"summary": summary, "vector": vec}
            for event_id, (summary, vec) in self._entries.items()
        }
        target.write_text(json.dumps(payload), encoding="utf-8")

    @classmethod
    def load(cls, path: Path | str, *, embedder: Embedder | None = None) -> LocalVectorIndex:
        index = cls(embedder=embedder)
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        for event_id, item in raw.items():
            index._entries[event_id] = (item["summary"], [float(x) for x in item["vector"]])
        return index
