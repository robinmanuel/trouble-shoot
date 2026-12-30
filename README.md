# troubleshoot

A local-first AI system engineer split cleanly into a Python **backend** (`backend/`) and a **PySide6 desktop app frontend** (`frontend/`).

Windows-first for v0.1, with an OS-agnostic event schema designed for future Linux (CachyOS) dual-boot support.

See [docs/architecture.md](docs/architecture.md) for system design and data flow.

## Project Layout

```text
backend/
  pyproject.toml
  src/troubleshoot/
    core/          # Configuration, OS-agnostic event models, privacy redaction
    memory/        # SQLite event ledger, Neo4j graph store, local vector index
    ingestion/     # Windows/Linux collectors and conversational event ingestion
    intelligence/  # Entity extraction, retrieval, causal reasoning, Gemini adapter
    diagnostics/   # Diagnostic engine and fail-closed approval-based repair
  tests/           # Pytest suite
frontend/
  app.py           # PySide6 desktop app (Chat & Diagnose, Timeline, Collectors)
  pyproject.toml
  README.md
docs/
  architecture.md
scripts/
  build_exe.ps1
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "./backend[dev]"
```

Optional extras:

```powershell
# Backend AI (Gemini + LangGraph) & Neo4j graph
pip install -e "./backend[ai,graph,dev]"

# Desktop frontend (PySide6)
pip install PySide6
```

## Running the Desktop App

```powershell
python frontend/app.py
```

## Backend CLI Usage

```powershell
# Record a configuration change or observation
python -m troubleshoot log "Disabled Windows pagefile."

# Inspect chronological event history
python -m troubleshoot timeline
python -m troubleshoot timeline --search pagefile

# Diagnose an issue against stored history (add --use-gemini for Gemini explanations)
python -m troubleshoot diagnose "Game crashed due to pagefile exhaustion."

# Collect Windows system inventory and recent Event Log errors/warnings
python -m troubleshoot collect-windows --hours 24 --max-events 25
```

## Running Tests

```powershell
python -m pytest -c backend/pyproject.toml -v
```

## Packaging (Windows)

```powershell
.\scripts\build_exe.ps1
```
