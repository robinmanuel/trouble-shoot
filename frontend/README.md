# Desktop App Frontend

PySide6 desktop interface for `troubleshoot`. Connects directly to the Python backend in `../backend/src/`.

## Setup

```powershell
pip install PySide6
```

## Run

From the repository root:

```powershell
python frontend/app.py
```

## Tabs

- **Chat & Diagnose** — log configuration changes/observations or diagnose problems against stored history.
- **Timeline** — search chronological events and delete individual entries.
- **Collectors** — run Windows inventory and Event Log collection into SQLite.
