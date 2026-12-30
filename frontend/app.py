"""PySide6 desktop application frontend for troubleshoot.

Requires the optional desktop dependency:
    pip install -r frontend/requirements.txt
    # or: pip install -e "./frontend"

Run from the repository root:
    python frontend/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly without installing the backend package into site-packages.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_SRC = _REPO_ROOT / "backend" / "src"
if _BACKEND_SRC.is_dir() and str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

from troubleshoot.core.config import Settings
from troubleshoot.diagnostics import DiagnosticEngine
from troubleshoot.ingestion import ConversationIngestionPipeline, WindowsEventCollector
from troubleshoot.memory import SQLiteEventLedger


def launch_desktop(settings: Settings | None = None) -> int:
    """Launch the PySide6 desktop window. Raises RuntimeError if PySide6 is missing."""
    try:
        from PySide6.QtWidgets import (  # type: ignore[import-not-found]
            QApplication,
            QHBoxLayout,
            QLineEdit,
            QMainWindow,
            QMessageBox,
            QPushButton,
            QTableWidget,
            QTableWidgetItem,
            QTabWidget,
            QTextEdit,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is not installed. Install with: pip install PySide6"
        ) from exc

    cfg = settings or Settings.from_env()
    ledger = SQLiteEventLedger(cfg.sqlite_path)
    pipeline = ConversationIngestionPipeline(ledger)
    engine = DiagnosticEngine(ledger)

    class MainWindow(QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("troubleshoot — Local AI System Engineer")
            self.resize(960, 640)

            tabs = QTabWidget()
            tabs.addTab(self._build_diagnose_tab(), "Chat & Diagnose")
            tabs.addTab(self._build_timeline_tab(), "Timeline")
            tabs.addTab(self._build_collectors_tab(), "Collectors")
            self.setCentralWidget(tabs)
            self._refresh_timeline()

        def _build_diagnose_tab(self) -> QWidget:
            panel = QWidget()
            layout = QVBoxLayout(panel)

            self.output_area = QTextEdit()
            self.output_area.setReadOnly(True)
            self.input_box = QLineEdit()
            self.input_box.setPlaceholderText(
                "Describe a system change or problem (e.g. 'Disabled Windows pagefile')"
            )

            btn_row = QHBoxLayout()
            log_btn = QPushButton("Log Event")
            diag_btn = QPushButton("Diagnose")
            log_btn.clicked.connect(self._on_log)
            diag_btn.clicked.connect(self._on_diagnose)
            btn_row.addWidget(log_btn)
            btn_row.addWidget(diag_btn)

            layout.addWidget(self.output_area)
            layout.addWidget(self.input_box)
            layout.addLayout(btn_row)
            return panel

        def _build_timeline_tab(self) -> QWidget:
            panel = QWidget()
            layout = QVBoxLayout(panel)

            self.search_box = QLineEdit()
            self.search_box.setPlaceholderText("Search events...")
            refresh_btn = QPushButton("Refresh")
            delete_btn = QPushButton("Delete Selected")
            refresh_btn.clicked.connect(self._refresh_timeline)
            delete_btn.clicked.connect(self._on_delete_selected)

            top = QHBoxLayout()
            top.addWidget(self.search_box)
            top.addWidget(refresh_btn)
            top.addWidget(delete_btn)

            self.table = QTableWidget(0, 5)
            self.table.setHorizontalHeaderLabels(
                ["Timestamp", "OS", "Category", "Severity", "Summary"]
            )
            self.table.horizontalHeader().setStretchLastSection(True)
            self._event_ids: list[str] = []

            layout.addLayout(top)
            layout.addWidget(self.table)
            return panel

        def _build_collectors_tab(self) -> QWidget:
            panel = QWidget()
            layout = QVBoxLayout(panel)

            self.collector_status = QTextEdit()
            self.collector_status.setReadOnly(True)
            win_btn = QPushButton("Collect Windows Inventory & Event Logs")
            win_btn.clicked.connect(self._on_collect_windows)

            layout.addWidget(win_btn)
            layout.addWidget(self.collector_status)
            return panel

        def _on_log(self) -> None:
            text = self.input_box.text().strip()
            if not text:
                return
            result = pipeline.ingest(text)
            self.output_area.append(f"Logged: {text} (inserted {result.inserted_count})\n")
            self.input_box.clear()
            self._refresh_timeline()

        def _on_diagnose(self) -> None:
            text = self.input_box.text().strip()
            if not text:
                return
            report = engine.diagnose_text(text)
            self.output_area.append(report.summary_text + "\n")
            self.input_box.clear()
            self._refresh_timeline()

        def _refresh_timeline(self) -> None:
            query = self.search_box.text().strip() or None
            events = ledger.query(search=query, limit=200)
            self._event_ids = [ev.event_id for ev in events]
            self.table.setRowCount(len(events))
            for row, ev in enumerate(events):
                ts = (ev.occurred_at or ev.recorded_at).isoformat()
                self.table.setItem(row, 0, QTableWidgetItem(ts))
                self.table.setItem(row, 1, QTableWidgetItem(ev.os_type.value))
                self.table.setItem(row, 2, QTableWidgetItem(ev.category))
                self.table.setItem(row, 3, QTableWidgetItem(ev.severity.value))
                self.table.setItem(row, 4, QTableWidgetItem(ev.summary))

        def _on_delete_selected(self) -> None:
            row = self.table.currentRow()
            if row < 0 or row >= len(self._event_ids):
                return
            event_id = self._event_ids[row]
            if ledger.delete(event_id):
                self._refresh_timeline()

        def _on_collect_windows(self) -> None:
            try:
                events = list(WindowsEventCollector().collect())
                inserted = ledger.append_many(events)
                self.collector_status.append(
                    f"Collected {len(events)} Windows event(s), inserted {inserted}."
                )
                self._refresh_timeline()
            except Exception as exc:
                QMessageBox.warning(self, "Collection Error", str(exc))

        def closeEvent(self, event: object) -> None:  # type: ignore[override]
            ledger.close()
            super().closeEvent(event)  # type: ignore[arg-type]

    app = QApplication([])
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(launch_desktop())
