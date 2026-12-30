# Desktop App Frontend

Dark-themed **PySide6** desktop interface for `troubleshoot`. Connects directly to `../backend/src/`.

## Setup

```powershell
pip install PySide6
```

## Run

From the repository root:

```powershell
python frontend/app.py
```

## Views

- **Diagnose** — split chat & evidence view with confidence badges, shared evidence chips, optional **Use Gemini** toggle, and explicit **Approve & Run** cards for read-only diagnostic commands.
- **Timeline** — filter chips (`All`, `Windows`, `Linux`, `Config Changes`, `Crashes`, `Repairs`), live search, table, redacted JSON detail inspector, and delete button.
- **Causal Graph** — interactive 2D graph showing `cause → incident` links inferred by `CausalReasoner` (no Neo4j required).
- **Collectors** — configurable Windows inventory & Event Log collector with live status output.
