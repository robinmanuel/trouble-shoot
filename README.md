# troubleshoot

A local-first AI system engineer that observes computer events, remembers configuration changes and past incidents, connects them in a knowledge graph, and assists with evidence-based troubleshooting and approval-based repairs.

Windows-first for v0.1, with an OS-agnostic event schema designed for future Linux (CachyOS) dual-boot support.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Optional extras can be installed as you need them:

```powershell
pip install -e ".[ai,graph,ui,dev]"
```

## Project Layout

```text
src/troubleshoot/
  core/          # Configuration and OS-agnostic event models
  memory/        # SQLite event ledger, Neo4j graph, semantic memory
  ingestion/     # Windows/Linux collectors, conversation parser, normalizer
  intelligence/  # Entity extraction, graph construction, causal reasoning
  diagnostics/   # Diagnostics and approval-based repair workflows
  ui/            # PySide6 desktop interface
tests/           # Pytest suite
```

## Running Tests

```powershell
pytest
```
