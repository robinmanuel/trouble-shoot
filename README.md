# troubleshoot

A local-first AI system engineer that observes computer events, remembers configuration changes and past incidents, connects them in a knowledge graph, and assists with evidence-based troubleshooting and approval-based repairs.

Windows-first for v0.1, with an OS-agnostic event schema designed for future Linux (CachyOS) dual-boot support.

See [docs/architecture.md](docs/architecture.md) for system design and data flow.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Optional extras:

```powershell
pip install -e ".[ai,graph,ui,dev]"
```

## CLI Usage

```powershell
# Record a configuration change or observation
python -m troubleshoot log "Disabled Windows pagefile."

# Inspect chronological event history
python -m troubleshoot timeline
python -m troubleshoot timeline --search pagefile

# Diagnose an issue against stored history
python -m troubleshoot diagnose "Game crashed due to pagefile exhaustion."

# Collect Windows system inventory and recent Event Log errors/warnings
python -m troubleshoot collect-windows --hours 24 --max-events 25

# Launch the optional PySide6 desktop dashboard (requires .[ui])
python -m troubleshoot ui
```

## Project Layout

```text
docs/architecture.md
scripts/build_exe.ps1
src/troubleshoot/
  core/          # Configuration, OS-agnostic event models, privacy redaction
  memory/        # SQLite event ledger and Neo4j knowledge graph store
  ingestion/     # Windows/Linux collectors and conversational event ingestion
  intelligence/  # Entity extraction, retrieval, causal reasoning, graph builder
  diagnostics/   # Diagnostic engine and fail-closed approval-based repair
  ui/            # Optional PySide6 desktop dashboard
tests/           # Pytest suite
```

## Running Tests

```powershell
python -m pytest -v
```

## Packaging (Windows)

```powershell
.\scripts\build_exe.ps1
```
