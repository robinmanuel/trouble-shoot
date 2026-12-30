# Architecture Overview

`troubleshoot` is a local-first AI system engineer designed with a Windows-first v0.1 implementation and an OS-agnostic event model ready for future Linux (CachyOS) dual-boot support.

## Data Flow

```mermaid
flowchart LR
    U[User / CLI / UI] --> CP[ConversationEventParser]
    W[WindowsEventCollector] --> L[(SQLiteEventLedger)]
    L_LNX["Linux Collector (future)"] -.-> L
    CP --> L
    L --> RET[IncidentRetriever]
    RET --> CR[CausalReasoner]
    CR --> DE[DiagnosticEngine]
    L --> GB[GraphBuilder]
    CR --> GB
    GB --> NEO[(Neo4jEventGraph)]
    DE --> RE["RepairExecutor (fail-closed approval)"]
    RE -->|audit event| L
```

## Module Layout

| Package | Responsibility |
| --- | --- |
| `troubleshoot.core` | Environment configuration, OS-agnostic `EventRecord` model, privacy/redaction helpers |
| `troubleshoot.memory` | Authoritative `SQLiteEventLedger` (WAL, dedup keys, chronological queries) and `Neo4jEventGraph` |
| `troubleshoot.ingestion` | `EventCollector` interface, `ConversationEventParser` + pipeline, `WindowsEventCollector` |
| `troubleshoot.intelligence` | `extract_entities()`, `IncidentRetriever`, `CausalReasoner`, `GraphBuilder` |
| `troubleshoot.diagnostics` | `DiagnosticEngine` and fail-closed approval-based `RepairExecutor` with audit logging |
| `troubleshoot.ui` | Optional `PySide6` desktop dashboard |

## Key Design Decisions

1. **Authoritative local ledger:** SQLite is the source of truth; the Neo4j graph can be reconstructed from SQLite via `GraphBuilder`.
2. **Deterministic deduplication:** Every `EventRecord` computes a SHA-256 `dedup_key()` enforced by a `UNIQUE` constraint in SQLite.
3. **Unknown timestamps preserved:** `occurred_at` is nullable so incomplete historical reports remain explicit rather than fabricated.
4. **Fail-closed repairs:** `RepairExecutor` denies every action by default unless an explicit approver returns `True`, and logs every outcome back to SQLite.
5. **Offline-first & optional extras:** Core ingestion, retrieval, reasoning, diagnostics, and tests run with zero external services or optional dependencies; `google-genai`, `langgraph`, `neo4j`, and `PySide6` are isolated behind optional extras in `pyproject.toml`.
